"""Evaluate user supplied operating and IEC 60909 limits."""

from __future__ import annotations

from collections import defaultdict, deque

from voltengine.cgm.models import Violation


def _violation(rule: str, element: str, severity: str, value: float, limit: float, message: str):
    return Violation(
        rule=rule,
        element=element,
        severity=severity,
        value=float(value),
        limit=float(limit),
        message=message,
    )


def evaluate_load_flow(grid, results, rules: dict) -> list[Violation]:
    """Check voltage bands, equipment thermal limits and LV voltage drops."""
    violations = []
    config = rules.get("load_flow", {}) if isinstance(rules, dict) else {}
    voltage = config.get("bus_voltage_pu", {})
    normal_min = voltage.get("normal_min")
    normal_max = voltage.get("normal_max")
    warning_min = voltage.get("warning_min", normal_min)
    warning_max = voltage.get("warning_max", normal_max)

    for bus_id, result in results.buses.items():
        if normal_min is not None and result.vm_pu < normal_min:
            severity = "critical" if result.vm_pu < warning_min else "warning"
            violations.append(
                _violation(
                    "load_flow.bus_voltage_pu", bus_id, severity, result.vm_pu,
                    normal_min, "Bus voltage is below its normal band.",
                )
            )
        if normal_max is not None and result.vm_pu > normal_max:
            severity = "critical" if result.vm_pu > warning_max else "warning"
            violations.append(
                _violation(
                    "load_flow.bus_voltage_pu", bus_id, severity, result.vm_pu,
                    normal_max, "Bus voltage is above its normal band.",
                )
            )

    thermal = config.get("thermal_loading_percent", {})
    for collection, warning_key, critical_key in (
        (results.lines, "cable_warning", "cable_critical"),
        (results.transformers, "transformer_warning", "transformer_critical"),
    ):
        warning = thermal.get(warning_key)
        critical = thermal.get(critical_key)
        if warning is None and critical is None:
            continue
        for element_id, result in collection.items():
            if critical is not None and result.loading_percent > critical:
                severity, limit = "critical", critical
            elif warning is not None and result.loading_percent > warning:
                severity, limit = "warning", warning
            else:
                continue
            violations.append(
                _violation(
                    "load_flow.thermal_loading_percent", element_id, severity,
                    result.loading_percent, limit, "Equipment thermal loading exceeds its limit.",
                )
            )

    drop_rules = config.get("voltage_drop_percent", {})
    line_by_id = {line.id: line for line in grid.lines}
    for line_id, result in results.lines.items():
        line = line_by_id.get(line_id)
        if line is None:
            continue
        buses = {bus.id: bus for bus in grid.buses}
        if buses[line.from_bus].vn_kv <= 1.0 and buses[line.to_bus].vn_kv <= 1.0:
            limit = drop_rules.get("lv_power_feeder_max")
            if limit is not None:
                drop = abs(results.buses[line.from_bus].vm_pu - results.buses[line.to_bus].vm_pu) * 100
                if drop > limit:
                    violations.append(
                        _violation(
                            "load_flow.voltage_drop_percent", line_id, "warning", drop,
                            limit, "LV cable voltage drop exceeds its limit.",
                        )
                    )

    total_limit = drop_rules.get("total_from_transformer_max")
    if total_limit is not None:
        _evaluate_total_lv_drop(grid, results, total_limit, violations)
    return violations


def _evaluate_total_lv_drop(grid, results, limit: float, violations: list[Violation]) -> None:
    """Walk the closed in-service LV graph from transformer LV terminals."""
    buses = {bus.id: bus for bus in grid.buses}
    loads_by_bus = defaultdict(list)
    for load in grid.loads:
        if load.in_service:
            loads_by_bus[load.bus].append(load.id)

    # A switch open at either terminal removes its associated branch from traversal.
    blocked_lines = set()
    blocked_trafos = set()
    blocked_bus_links = set()
    for switch in grid.switches:
        if switch.closed:
            continue
        if switch.element_type == "line":
            blocked_lines.add(switch.element)
        elif switch.element_type == "transformer":
            blocked_trafos.add(switch.element)
        else:
            blocked_bus_links.add((switch.bus, switch.element))

    adjacency = defaultdict(list)
    for line in grid.lines:
        if line.in_service and line.id not in blocked_lines:
            adjacency[line.from_bus].append((line.to_bus, line.id))
            adjacency[line.to_bus].append((line.from_bus, line.id))
    for trafo in grid.transformers:
        if trafo.in_service and trafo.id not in blocked_trafos:
            adjacency[trafo.hv_bus].append((trafo.lv_bus, trafo.id))
            adjacency[trafo.lv_bus].append((trafo.hv_bus, trafo.id))
    for first, second in blocked_bus_links:
        adjacency[first] = [edge for edge in adjacency[first] if edge[0] != second]
        adjacency[second] = [edge for edge in adjacency[second] if edge[0] != first]

    roots = [trafo.lv_bus for trafo in grid.transformers if trafo.in_service]
    for root in roots:
        if root not in results.buses:
            continue
        root_vm = results.buses[root].vm_pu
        queue = deque([(root, 0)])
        visited = {root}
        while queue:
            bus_id, depth = queue.popleft()
            if depth and buses[bus_id].vn_kv <= 1.0 and bus_id in loads_by_bus:
                drop = abs(root_vm - results.buses[bus_id].vm_pu) * 100
                if drop > limit:
                    for load_id in loads_by_bus[bus_id]:
                        violations.append(
                            _violation(
                                "load_flow.voltage_drop_percent", load_id, "warning",
                                drop, limit, "Total LV voltage drop from transformer exceeds its limit.",
                            )
                        )
            for neighbor, _ in adjacency[bus_id]:
                if neighbor not in visited and buses[neighbor].vn_kv <= 1.0:
                    visited.add(neighbor)
                    queue.append((neighbor, depth + 1))


def evaluate_short_circuit(grid, results, rules: dict) -> list[Violation]:
    """Compare bus fault duties with circuit-breaker ratings."""
    violations = []
    config = rules.get("short_circuit", {}) if isinstance(rules, dict) else {}
    margin = float(config.get("breaker_duty_safety_margin_percent", 0.0)) / 100.0
    for switch in grid.switches:
        if switch.kind != "CB" or switch.bus not in results.short_circuit:
            continue
        fault = results.short_circuit[switch.bus]
        if switch.rated_breaking_ka is not None:
            rating = switch.rated_breaking_ka
            if fault.ikss_ka > rating:
                violations.append(
                    _violation(
                        "short_circuit.breaker_duty", switch.id, "critical",
                        fault.ikss_ka, rating, "Ik'' exceeds the breaker breaking rating.",
                    )
                )
            elif fault.ikss_ka > (1.0 - margin) * rating:
                violations.append(
                    _violation(
                        "short_circuit.breaker_duty", switch.id, "warning",
                        fault.ikss_ka, rating, "Ik'' is within the breaker duty safety margin.",
                    )
                )
        if (
            config.get("require_peak_making_check")
            and switch.rated_making_ka is not None
            and fault.ip_ka is not None
            and fault.ip_ka > switch.rated_making_ka
        ):
            violations.append(
                _violation(
                    "short_circuit.peak_making", switch.id, "critical",
                    fault.ip_ka, switch.rated_making_ka,
                    "Peak fault current exceeds the breaker making rating.",
                )
            )
    return violations
