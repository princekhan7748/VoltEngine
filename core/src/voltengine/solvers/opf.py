"""Optimal Power Flow (OPF) solver backed by pandapower."""

from __future__ import annotations

import time
from typing import Any

import pandapower as pp

from voltengine.cgm.models import BusResult, BranchResult, StudyResults, VoltGrid
from voltengine.solvers.pandapower_bridge import IdMap, to_pandapower
from voltengine.solvers.studies import _isolated_buses


def _apply_costs_and_bounds(net, ids: IdMap, grid: VoltGrid, costs: dict[str, Any] | None) -> None:
    """Attach polynomial costs and set OPF bounds for controllable elements."""
    ext_grid_cost = 50.0
    gen_base_cost = 10.0

    if costs:
        ext_grid_cost = costs.get("ext_grid", ext_grid_cost)
        gen_costs = costs.get("generators", {})
    else:
        gen_costs = {}

    for i, eg in enumerate(grid.external_grids):
        if not eg.in_service:
            continue
        idx = ids.pp_ref(eg.id)
        price = ext_grid_cost
        pp.create_poly_cost(net, idx, "ext_grid", cp1_eur_per_mw=price, cq1_eur_per_mvar=0.0)
        net.ext_grid.at[idx, "min_p_mw"] = 0.0
        net.ext_grid.at[idx, "max_p_mw"] = 1e6
        net.ext_grid.at[idx, "min_q_mvar"] = -1e6
        net.ext_grid.at[idx, "max_q_mvar"] = 1e6
        net.ext_grid.at[idx, "controllable"] = True

    for i, gen in enumerate(grid.generators):
        if not gen.in_service or gen.slack:
            continue
        idx = ids.pp_ref(gen.id)
        price = gen_costs.get(gen.id, gen_base_cost + i * 10.0)
        pp.create_poly_cost(net, idx, "gen", cp1_eur_per_mw=price, cq1_eur_per_mvar=0.0)
        sn = gen.sn_mva
        net.gen.at[idx, "min_p_mw"] = 0.0
        net.gen.at[idx, "max_p_mw"] = float(sn)
        if gen.min_q_mvar is not None:
            net.gen.at[idx, "min_q_mvar"] = float(gen.min_q_mvar)
        else:
            net.gen.at[idx, "min_q_mvar"] = -float(sn)
        if gen.max_q_mvar is not None:
            net.gen.at[idx, "max_q_mvar"] = float(gen.max_q_mvar)
        else:
            net.gen.at[idx, "max_q_mvar"] = float(sn)
        net.gen.at[idx, "min_vm_pu"] = 0.95
        net.gen.at[idx, "max_vm_pu"] = 1.05
        net.gen.at[idx, "controllable"] = True

    for i, sgen in enumerate(grid.static_generators):
        if not sgen.in_service:
            continue
        idx = ids.pp_ref(sgen.id)
        # Static generators are must-take (fixed output) by default
        # Only make controllable if explicitly priced in costs
        sgen_costs = costs.get("static_generators", {}) if costs else {}
        if sgen.id in sgen_costs:
            price = sgen_costs[sgen.id]
            pp.create_poly_cost(net, idx, "sgen", cp1_eur_per_mw=price, cq1_eur_per_mvar=0.0)
            sn = sgen.sn_mva if sgen.sn_mva is not None else sgen.p_mw * 1.2
            net.sgen.at[idx, "min_p_mw"] = 0.0
            net.sgen.at[idx, "max_p_mw"] = float(sn)
            net.sgen.at[idx, "min_q_mvar"] = -float(sn)
            net.sgen.at[idx, "max_q_mvar"] = float(sn)
            net.sgen.at[idx, "controllable"] = True
        else:
            net.sgen.at[idx, "controllable"] = False


def _extract_dispatch(net, ids: IdMap, grid: VoltGrid) -> dict[str, float]:
    """Read post-OPF active power dispatch for controllable elements."""
    dispatch: dict[str, float] = {}

    for eg in grid.external_grids:
        if not eg.in_service:
            continue
        idx = ids.pp_ref(eg.id)
        if idx in net.res_ext_grid.index:
            dispatch[eg.id] = float(net.res_ext_grid.loc[idx, "p_mw"])

    for gen in grid.generators:
        if not gen.in_service or gen.slack:
            continue
        idx = ids.pp_ref(gen.id)
        if idx in net.res_gen.index:
            dispatch[gen.id] = float(net.res_gen.loc[idx, "p_mw"])

    for sgen in grid.static_generators:
        if not sgen.in_service:
            continue
        idx = ids.pp_ref(sgen.id)
        if idx in net.res_sgen.index:
            dispatch[sgen.id] = float(net.res_sgen.loc[idx, "p_mw"])

    return dispatch


def _extract_load_flow_summary(net, ids: IdMap, grid: VoltGrid) -> StudyResults:
    """Extract a StudyResults-like summary from converged OPF network."""
    from voltengine.cgm.models import BusResult, BranchResult
    results = StudyResults(
        study="load_flow",
        converged=True,
        solver="pandapower OPF",
        solver_version=pp.__version__,
    )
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
    return results


def run_opf(
    grid: VoltGrid,
    costs: dict[str, Any] | None = None,
    algorithm: str = "nr",
    enforce_q_lims: bool = False,
) -> dict[str, Any]:
    """Solve Optimal Power Flow using pandapower's runopp.

    Args:
        grid: The VoltGrid to optimize.
        costs: Optional cost specification with keys:
            - "ext_grid": $/MWh for all external grids (default 50.0)
            - "generators": {gen_id: $/MWh} for synchronous generators (default 10, 20, 30... in document order)
            - "static_generators": {sgen_id: $/MWh} for inverter-based generation (default 1.0)
        algorithm: Load flow algorithm for OPF inner loop ("nr", "bfsw", etc.).
        enforce_q_lims: Enforce generator Q limits during OPF.

    Returns:
        Dict with keys:
        - "optimal": bool, True if OPF solved to optimality
        - "converged": bool, inner load flow convergence
        - "total_cost_per_hour": float or None
        - "dispatch_mw": {element_id: p_mw} for controllable elements
        - "load_flow": StudyResults summary (only if converged)
        - "messages": list[str]
    """
    started = time.perf_counter()
    net, ids = to_pandapower(grid)

    # Disable transformer phase shifts and tap changers for OPF convergence
    # Phase shifts (e.g., Dyn11 with shift_degree=330) cause OPF to not converge
    for trafo in grid.transformers:
        if not trafo.in_service:
            continue
        idx = ids.pp_ref(trafo.id)
        net.trafo.at[idx, "shift_degree"] = 0.0
        net.trafo.at[idx, "tap_changer_type"] = None

    _apply_costs_and_bounds(net, ids, grid, costs)

    messages: list[str] = []
    optimal = False
    converged = False
    total_cost = None
    dispatch: dict[str, float] = {}
    load_flow_summary = None

    try:
        pp.runopp(net, algorithm=algorithm, enforce_q_lims=enforce_q_lims)
        opf_converged = bool(getattr(net, "OPF_converged", False))
        if opf_converged:
            optimal = True
            # Update element setpoints from OPF results for final load flow
            for idx in net.res_gen.index:
                net.gen.at[idx, "p_mw"] = net.res_gen.at[idx, "p_mw"]
            for idx in net.res_ext_grid.index:
                net.ext_grid.at[idx, "p_mw"] = net.res_ext_grid.at[idx, "p_mw"]
            for idx in net.res_sgen.index:
                net.sgen.at[idx, "p_mw"] = net.res_sgen.at[idx, "p_mw"]
            # Restore transformer phase shifts for final load flow
            for trafo in grid.transformers:
                if not trafo.in_service:
                    continue
                idx = ids.pp_ref(trafo.id)
                net.trafo.at[idx, "shift_degree"] = float(trafo.shift_degree)
                if trafo.tap_step_percent > 0:
                    net.trafo.at[idx, "tap_changer_type"] = "Ratio"
            # Run final load flow to ensure convergence and get correct voltages/flows
            pp.runpp(net, algorithm=algorithm, enforce_q_lims=enforce_q_lims)
            converged = bool(net.converged)
            try:
                total_cost = float(pp.get_cost(net))
            except Exception:
                total_cost = None
            dispatch = _extract_dispatch(net, ids, grid)
            load_flow_summary = _extract_load_flow_summary(net, ids, grid)
        else:
            messages.append("OPF optimization did not converge")
    except Exception as exc:
        messages.append(f"OPF failed: {exc}")

    return {
        "optimal": optimal,
        "converged": converged,
        "total_cost_per_hour": total_cost,
        "dispatch_mw": dispatch,
        "load_flow": load_flow_summary,
        "messages": messages,
        "elapsed_ms": (time.perf_counter() - started) * 1000,
    }
