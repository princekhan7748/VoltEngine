"""Pandapower-backed load-flow and IEC 60909 study entry points."""

from __future__ import annotations

import time

import pandapower as pp
import pandapower.shortcircuit as sc

from voltengine.cgm.models import (
    BranchResult,
    BusResult,
    ShortCircuitBusResult,
    StudyResults,
    VoltGrid,
)
from voltengine.solvers.pandapower_bridge import to_pandapower


def _isolated_buses(grid: VoltGrid) -> list[str]:
    """Find buses unreachable from any in-service source through active branches."""
    adjacency = {bus.id: set() for bus in grid.buses if bus.in_service}
    for line in grid.lines:
        if line.in_service and line.from_bus in adjacency and line.to_bus in adjacency:
            adjacency[line.from_bus].add(line.to_bus)
            adjacency[line.to_bus].add(line.from_bus)
    for trafo in grid.transformers:
        if trafo.in_service and trafo.hv_bus in adjacency and trafo.lv_bus in adjacency:
            adjacency[trafo.hv_bus].add(trafo.lv_bus)
            adjacency[trafo.lv_bus].add(trafo.hv_bus)
    for switch in grid.switches:
        if not switch.closed:
            if switch.element_type == "line":
                line = next((item for item in grid.lines if item.id == switch.element), None)
                if line:
                    adjacency.get(line.from_bus, set()).discard(line.to_bus)
                    adjacency.get(line.to_bus, set()).discard(line.from_bus)
            elif switch.element_type == "transformer":
                trafo = next((item for item in grid.transformers if item.id == switch.element), None)
                if trafo:
                    adjacency.get(trafo.hv_bus, set()).discard(trafo.lv_bus)
                    adjacency.get(trafo.lv_bus, set()).discard(trafo.hv_bus)
    sources = [
        item.bus for item in grid.external_grids if item.in_service
    ] + [item.bus for item in grid.generators if item.in_service and item.slack]
    reachable = set(sources)
    frontier = list(sources)
    while frontier:
        bus = frontier.pop()
        for neighbor in adjacency.get(bus, ()):
            if neighbor not in reachable:
                reachable.add(neighbor)
                frontier.append(neighbor)
    return sorted(set(adjacency) - reachable)


def _missing_zero_sequence(grid: VoltGrid) -> list[str]:
    """Name grid elements and fields missing zero-sequence data for 1ph faults.

    IEC 60909 single-phase-to-earth faults need zero-sequence data for every
    in-service source (x0x_max, r0x0_max), line (r0_ohm_per_km, x0_ohm_per_km,
    c0_nf_per_km) and transformer (vk0_percent, vkr0_percent). Returns one
    message fragment per incomplete element, empty when nothing is missing.
    """
    missing: list[str] = []
    for source in grid.external_grids:
        if not source.in_service:
            continue
        fields = [name for name in ("x0x_max", "r0x0_max") if getattr(source, name) is None]
        if fields:
            missing.append(f"external grid {source.id}: {', '.join(fields)}")
    for line in grid.lines:
        if not line.in_service:
            continue
        fields = [
            name
            for name in ("r0_ohm_per_km", "x0_ohm_per_km", "c0_nf_per_km")
            if getattr(line, name) is None
        ]
        if fields:
            missing.append(f"line {line.id}: {', '.join(fields)}")
    for trafo in grid.transformers:
        if not trafo.in_service:
            continue
        fields = [name for name in ("vk0_percent", "vkr0_percent") if getattr(trafo, name) is None]
        if fields:
            missing.append(f"transformer {trafo.id}: {', '.join(fields)}")
    return missing


def run_load_flow(
    grid: VoltGrid,
    rules: dict | None = None,
    algorithm: str = "nr",
    enforce_q_lims: bool = False,
    write_back: bool = False,
) -> StudyResults:
    """Solve balanced AC load flow and key results by canonical element IDs."""
    started = time.perf_counter()
    net, ids = to_pandapower(grid)
    results = StudyResults(
        study="load_flow",
        converged=False,
        solver="pandapower",
        solver_version=pp.__version__,
    )
    try:
        pp.runpp(net, algorithm=algorithm, enforce_q_lims=enforce_q_lims)
        results.converged = bool(net.converged)
        if not results.converged:
            results.messages.append(
                "Load flow did not converge: check slack/ext grid, isolated buses: "
                f"{_isolated_buses(grid)}"
            )
        else:
            for bus in grid.buses:
                index = ids.pp_ref(bus.id)
                row = net.res_bus.loc[index]
                results.buses[bus.id] = BusResult(
                    vm_pu=row.vm_pu,
                    va_degree=row.va_degree,
                    p_mw=row.p_mw,
                    q_mvar=row.q_mvar,
                )
            for element, table, target in (
                *((line, "line", results.lines) for line in grid.lines),
                *((trafo, "trafo", results.transformers) for trafo in grid.transformers),
            ):
                index = ids.pp_ref(element.id)
                row = net[f"res_{table}"].loc[index]
                if table == "line":
                    current = max(row.i_from_ka, row.i_to_ka)
                    p_from, q_from = row.p_from_mw, row.q_from_mvar
                    p_to, q_to = row.p_to_mw, row.q_to_mvar
                else:
                    current = row.i_hv_ka
                    p_from, q_from = row.p_hv_mw, row.q_hv_mvar
                    p_to, q_to = row.p_lv_mw, row.q_lv_mvar
                target[element.id] = BranchResult(
                    loading_percent=row.loading_percent,
                    i_ka=current,
                    p_from_mw=p_from,
                    q_from_mvar=q_from,
                    p_to_mw=p_to,
                    q_to_mvar=q_to,
                    pl_mw=row.get("pl_mw", p_from + p_to),
                    ql_mvar=row.get("ql_mvar", q_from + q_to),
                )
    except Exception as exc:  # Solver exceptions are data returned to API clients.
        results.messages.append(f"Load flow failed: {exc}")
    results.elapsed_ms = (time.perf_counter() - started) * 1000
    if rules is not None and results.converged:
        from voltengine.checks.rules import evaluate_load_flow

        results.violations = evaluate_load_flow(grid, results, rules)
    if write_back:
        grid.results["load_flow"] = results
    return results


def run_short_circuit(
    grid: VoltGrid,
    rules: dict | None = None,
    fault: str = "3ph",
    case: str = "max",
    write_back: bool = False,
    standard: str | None = None,
    contact_parting_cycles: float = 3.0,
    thermal_time_s: float = 1.0,
) -> StudyResults:
    """Calculate fault duties at in-service buses.

    Standard selection: explicit ``standard`` wins, else
    ``rules["short_circuit"]["standard"]`` (e.g. ANSI_C37 from
    pack-ansi-us), else IEC 60909 via pandapower.
    """
    started = time.perf_counter()
    resolved = standard
    if resolved is None and isinstance(rules, dict):
        resolved = (rules.get("short_circuit") or {}).get("standard")
    if resolved == "ANSI_C37":
        from voltengine.solvers.ansi_sc import run_ansi_short_circuit

        return run_ansi_short_circuit(
            grid, rules=rules, fault=fault, case=case,
            write_back=write_back, started=started,
            contact_parting_cycles=contact_parting_cycles,
            thermal_time_s=thermal_time_s,
        )
    net, ids = to_pandapower(grid)
    results = StudyResults(
        study="short_circuit",
        converged=False,
        solver="pandapower IEC 60909",
        solver_version=pp.__version__,
        fault=fault,
        case=case,
    )
    missing = [
        source.id
        for source in grid.external_grids
        if source.in_service
        and (source.s_sc_max_mva is None if case == "max" else source.s_sc_min_mva is None)
    ]
    if not any(source.in_service for source in grid.external_grids):
        results.messages.append(
            "Short-circuit calculation requires an in-service external grid with "
            "short-circuit power data."
        )
    elif missing:
        results.messages.append(
            f"Short-circuit calculation missing {'s_sc_max_mva' if case == 'max' else 's_sc_min_mva'} "
            f"for external grid(s): {', '.join(missing)}."
        )
    else:
        missing_z0 = _missing_zero_sequence(grid) if fault == "1ph" else []
        if missing_z0:
            results.messages.append(
                "1ph short-circuit calculation requires zero-sequence data that is not specified: "
                + "; ".join(missing_z0)
            )
        else:
            try:
                sc.calc_sc(net, fault=fault, case=case, ip=True, ith=True)
                results.converged = True
                for bus in grid.buses:
                    index = ids.pp_ref(bus.id)
                    if index not in net.res_bus_sc.index:
                        continue
                    row = net.res_bus_sc.loc[index]
                    results.short_circuit[bus.id] = ShortCircuitBusResult(
                        ikss_ka=row.ikss_ka,
                        ip_ka=row.ip_ka,
                        ith_ka=row.ith_ka,
                        skss_mw=row.get("skss_mw"),
                    )
            except Exception as exc:
                results.messages.append(f"Short-circuit calculation failed: {exc}")
    results.elapsed_ms = (time.perf_counter() - started) * 1000
    if rules is not None and results.converged:
        from voltengine.checks.rules import evaluate_short_circuit

        results.violations = evaluate_short_circuit(grid, results, rules)
    if write_back:
        grid.results["short_circuit"] = results
    return results
