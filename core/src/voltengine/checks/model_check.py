"""PSS/E-style "check data" diagnostics for a VoltGrid, before any study runs.

``check_model`` validates the *data* of a grid (as opposed to
``checks.rules``, which evaluates solved study results) and returns rule
violations with the ``model_check.*`` prefix. Severities: critical for
islands, missing sources, dangling references, out-of-range taps and
physically impossible transformer impedance; warning for the rest.

Scope decisions:
- Line checks (length, reactance, R/X) apply to in-service lines only.
- Transformer checks (vk, tap range, bus voltage mismatch) and the
  generator voltage check apply regardless of ``in_service``: wrong data
  stays wrong data when the element is switched back in.
- External-grid short-circuit data is required only on in-service
  external grids, mirroring ``solvers.studies.run_short_circuit``.
- ``missing_catalog_ref`` emits one summary warning per equipment
  collection (lines, transformers, static generators, generators,
  storages, shunts, switches). Buses, loads and external grids are
  excluded: they normally carry no catalog ref, and per-element warnings
  for them would be noise. The BOM relies on refs for equipment.
- Some checks (dangling switch references, zero line length) catch data
  that the ``VoltGrid`` model validator would normally reject at load
  time; they exist for grids built programmatically (``model_construct``,
  direct attribute assignment, in-memory mutation), which is exactly the
  state an editor/API session is in before saving.
"""

from __future__ import annotations

from voltengine.cgm.models import Violation, VoltGrid

_VOLTAGE_MISMATCH_PERCENT = 20.0
_RX_RATIO_LIMIT = 50.0

# Collections whose elements are expected to carry a catalog_ref (see module
# docstring). Derived from ELEMENT_LISTS so new collections are picked up.
_CATALOG_COLLECTIONS = tuple(
    name
    for name in VoltGrid.ELEMENT_LISTS
    if name not in ("buses", "external_grids", "loads")
)


def _violation(rule: str, element: str, severity: str, value: float, limit: float, message: str):
    return Violation(
        rule=rule,
        element=element,
        severity=severity,
        value=float(value),
        limit=float(limit),
        message=message,
    )


def _isolated_buses(grid: VoltGrid) -> list[str]:
    """Find buses unreachable from any in-service source through active branches.

    Duplicates ``solvers.studies._isolated_buses`` (importing it would pull
    pandapower into this pure-data check), with one correction: a closed
    bus-coupler switch connects its two buses, as ``pandapower_bridge``
    creates it, whereas the studies version ignores bus couplers.
    """
    adjacency = {bus.id: set() for bus in grid.buses if bus.in_service}

    def link(first: str, second: str) -> None:
        if first in adjacency and second in adjacency:
            adjacency[first].add(second)
            adjacency[second].add(first)

    blocked_lines = {
        s.element for s in grid.switches if not s.closed and s.element_type == "line"
    }
    blocked_trafos = {
        s.element
        for s in grid.switches
        if not s.closed and s.element_type == "transformer"
    }
    for line in grid.lines:
        if line.in_service and line.id not in blocked_lines:
            link(line.from_bus, line.to_bus)
    for trafo in grid.transformers:
        if trafo.in_service and trafo.id not in blocked_trafos:
            link(trafo.hv_bus, trafo.lv_bus)
    for switch in grid.switches:
        if switch.closed and switch.element_type == "bus":
            link(switch.bus, switch.element)

    sources = [e.bus for e in grid.external_grids if e.in_service] + [
        g.bus for g in grid.generators if g.in_service and g.slack
    ]
    reachable = set(sources)
    frontier = list(sources)
    while frontier:
        bus = frontier.pop()
        for neighbor in adjacency.get(bus, ()):
            if neighbor not in reachable:
                reachable.add(neighbor)
                frontier.append(neighbor)
    return sorted(set(adjacency) - reachable)


def _voltage_deviation_percent(actual_kv: float, rated_kv: float) -> float:
    if rated_kv <= 0:
        return 0.0
    return abs(actual_kv - rated_kv) / rated_kv * 100.0


def check_model(grid: VoltGrid) -> list[Violation]:
    """Run all PSS/E-style data checks on ``grid`` and return violations."""
    violations: list[Violation] = []
    buses_by_id = {bus.id: bus for bus in grid.buses}

    has_source = any(e.in_service for e in grid.external_grids) or any(
        g.in_service and g.slack for g in grid.generators
    )
    if not has_source:
        violations.append(
            _violation(
                "model_check.no_source", grid.id, "critical", 0.0, 1.0,
                "Grid has no in-service source: no external grid and no slack "
                "generator in service.",
            )
        )

    for bus_id in _isolated_buses(grid):
        violations.append(
            _violation(
                "model_check.isolated_bus", bus_id, "critical", 0.0, 1.0,
                f"Bus {bus_id!r} has no path to any in-service source "
                "(external grid or slack generator).",
            )
        )

    for line in grid.lines:
        if not line.in_service:
            continue
        if line.length_km <= 0:
            violations.append(
                _violation(
                    "model_check.line_length", line.id, "warning",
                    line.length_km, 0.0,
                    "In-service line length_km is zero or negative.",
                )
            )
        if line.x_ohm_per_km == 0 and line.r_ohm_per_km > 0:
            violations.append(
                _violation(
                    "model_check.line_zero_reactance", line.id, "warning",
                    line.r_ohm_per_km, 0.0,
                    "In-service line has x_ohm_per_km == 0 with "
                    "r_ohm_per_km > 0 (infinite R/X).",
                )
            )
        elif line.x_ohm_per_km > 0 and line.r_ohm_per_km / line.x_ohm_per_km > _RX_RATIO_LIMIT:
            violations.append(
                _violation(
                    "model_check.line_rx_ratio", line.id, "warning",
                    line.r_ohm_per_km / line.x_ohm_per_km, _RX_RATIO_LIMIT,
                    "In-service line R/X ratio exceeds 50 (suspicious "
                    "impedance data).",
                )
            )

    for trafo in grid.transformers:
        if trafo.vk_percent < abs(trafo.vkr_percent):
            violations.append(
                _violation(
                    "model_check.transformer_vk", trafo.id, "critical",
                    trafo.vk_percent, abs(trafo.vkr_percent),
                    "Transformer vk_percent is below abs(vkr_percent) "
                    "(physically impossible).",
                )
            )
        if trafo.tap_pos < trafo.tap_min:
            violations.append(
                _violation(
                    "model_check.transformer_tap_range", trafo.id, "critical",
                    trafo.tap_pos, trafo.tap_min,
                    "Transformer tap_pos is below tap_min.",
                )
            )
        elif trafo.tap_pos > trafo.tap_max:
            violations.append(
                _violation(
                    "model_check.transformer_tap_range", trafo.id, "critical",
                    trafo.tap_pos, trafo.tap_max,
                    "Transformer tap_pos is above tap_max.",
                )
            )
        for side, bus_id, rated_kv in (
            ("hv", trafo.hv_bus, trafo.vn_hv_kv),
            ("lv", trafo.lv_bus, trafo.vn_lv_kv),
        ):
            bus = buses_by_id.get(bus_id)
            if bus is None:
                continue
            deviation = _voltage_deviation_percent(bus.vn_kv, rated_kv)
            if deviation > _VOLTAGE_MISMATCH_PERCENT:
                violations.append(
                    _violation(
                        "model_check.transformer_voltage_mismatch", trafo.id,
                        "warning", deviation, _VOLTAGE_MISMATCH_PERCENT,
                        f"Transformer {side} bus vn_kv deviates from its rated "
                        f"voltage by more than {_VOLTAGE_MISMATCH_PERCENT:.0f}%.",
                    )
                )

    for gen in grid.generators:
        if gen.vn_kv is None:
            continue
        bus = buses_by_id.get(gen.bus)
        if bus is None:
            continue
        deviation = _voltage_deviation_percent(bus.vn_kv, gen.vn_kv)
        if deviation > _VOLTAGE_MISMATCH_PERCENT:
            violations.append(
                _violation(
                    "model_check.generator_voltage_mismatch", gen.id,
                    "warning", deviation, _VOLTAGE_MISMATCH_PERCENT,
                    f"Generator vn_kv deviates from its bus vn_kv by more "
                    f"than {_VOLTAGE_MISMATCH_PERCENT:.0f}%.",
                )
            )

    targets_by_type = {
        "line": {line.id for line in grid.lines},
        "transformer": {trafo.id for trafo in grid.transformers},
        "bus": set(buses_by_id),
    }
    for switch in grid.switches:
        problems = []
        if switch.bus not in buses_by_id:
            problems.append(f"bus {switch.bus!r}")
        if switch.element not in targets_by_type[switch.element_type]:
            problems.append(
                f"{switch.element_type} element {switch.element!r}"
            )
        if problems:
            violations.append(
                _violation(
                    "model_check.dangling_switch_ref", switch.id, "critical",
                    len(problems), 0.0,
                    "Switch references missing " + ", ".join(problems) + ".",
                )
            )

    for ext in grid.external_grids:
        if not ext.in_service:
            continue
        missing = [
            field
            for field in ("s_sc_max_mva", "s_sc_min_mva")
            if getattr(ext, field) is None
        ]
        if missing:
            violations.append(
                _violation(
                    "model_check.external_grid_sc_data", ext.id, "warning",
                    len(missing), 0.0,
                    "External grid is missing short-circuit power data ("
                    + ", ".join(missing)
                    + "); the IEC 60909 study will fail.",
                )
            )

    for collection in _CATALOG_COLLECTIONS:
        missing_ids = [
            el.id for el in getattr(grid, collection) if not el.catalog_ref
        ]
        if missing_ids:
            violations.append(
                _violation(
                    "model_check.missing_catalog_ref", grid.id, "warning",
                    len(missing_ids), 0.0,
                    f"{len(missing_ids)} element(s) in {collection} carry no "
                    "catalog_ref; the BOM relies on catalog refs.",
                )
            )

    # --- Topology checks (C3): dangling buses, open switches, islanded generation.
    blocked_lines = {
        s.element for s in grid.switches if not s.closed and s.element_type == "line"
    }
    blocked_trafos = {
        s.element for s in grid.switches if not s.closed and s.element_type == "transformer"
    }
    active_branch_degree: dict[str, int] = {bus.id: 0 for bus in grid.buses if bus.in_service}
    for line in grid.lines:
        if line.in_service and line.id not in blocked_lines:
            for bid in (line.from_bus, line.to_bus):
                if bid in active_branch_degree:
                    active_branch_degree[bid] += 1
    for trafo in grid.transformers:
        if trafo.in_service and trafo.id not in blocked_trafos:
            for bid in (trafo.hv_bus, trafo.lv_bus):
                if bid in active_branch_degree:
                    active_branch_degree[bid] += 1
    attached: dict[str, int] = {bid: 0 for bid in active_branch_degree}
    for collection in ("loads", "static_generators", "generators", "storages", "shunts"):
        for el in getattr(grid, collection):
            if el.in_service and el.bus in attached:
                attached[el.bus] += 1
    for bus in grid.buses:
        if not bus.in_service:
            continue
        if active_branch_degree.get(bus.id, 0) == 0 and attached.get(bus.id, 0) == 0:
            violations.append(
                _violation(
                    "model_check.dangling_bus", bus.id, "warning", 0.0, 1.0,
                    f"Bus {bus.id!r} is dangling: no in-service branch and no "
                    "attached element connects to it.",
                )
            )

    element_by_id = {
        **{el.id: el for el in grid.lines},
        **{el.id: el for el in grid.transformers},
    }
    for switch in grid.switches:
        if switch.closed:
            continue
        target = element_by_id.get(switch.element)
        if switch.element_type in ("line", "transformer") and target is not None and target.in_service:
            violations.append(
                _violation(
                    "model_check.open_switch", switch.id, "warning", 0.0, 1.0,
                    f"Switch {switch.id!r} is open: in-service "
                    f"{switch.element_type} {switch.element!r} is disconnected "
                    "by an open breaker/disconnector.",
                )
            )

    # Islanded generation: in-service PQ generation whose bus cannot reach a
    # voltage-regulating source (external grid / slack), so it floats.
    isolated = set(_isolated_buses(grid))
    gen_buses = {
        gen.bus
        for gen in (*grid.static_generators, *grid.generators)
        if gen.in_service and not getattr(gen, "slack", False)
    }
    for bus_id in sorted(gen_buses & isolated):
        violations.append(
            _violation(
                "model_check.islanded_generation", bus_id, "warning", 0.0, 1.0,
                f"Bus {bus_id!r} has in-service generation but no path to an "
                "external grid or slack source; the island cannot regulate "
                "voltage/frequency in a load-flow solve.",
            )
        )

    return violations
