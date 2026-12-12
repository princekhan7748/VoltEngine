"""Security-constrained OPF (D6) — preventive iterative screening method.

Method (screening-grade, not a full simultaneous SCOPF):
1. Solve base-case OPF (:func:`voltengine.solvers.opf.run_opf`).
2. Apply the dispatch and screen all N-1 contingencies with AC load flow.
3. For the worst violated contingency, compute a corrective redispatch:
   shift active power between controllable generators from the bus with
   the highest PTDF for the overloaded branch to the bus with the lowest
   (counterflow), respecting nameplate limits. Repeat (re-screening)
   until secure or the iteration/edge budget is exhausted.
4. Optionally screen N-1-1 pairs (worst single contingencies × second
   outages, capped) on the corrected dispatch — screening only.

Infeasible contingencies caused by topology (islanding) cannot be fixed
by redispatch and are reported as such.
"""

from __future__ import annotations

import copy
from typing import Any

from voltengine.cgm.models import VoltGrid
from voltengine.solvers.contingency import outage_grid, _get_element, run_contingencies
from voltengine.solvers.opf import run_opf
from voltengine.solvers.sensitivities import flow_sensitivities
from voltengine.solvers.studies import run_load_flow


def _apply_dispatch(grid: VoltGrid, dispatch_mw: dict[str, float]) -> VoltGrid:
    clone = VoltGrid.model_validate(copy.deepcopy(grid.model_dump(mode="json")))
    for gen in clone.generators:
        if gen.id in dispatch_mw and not gen.slack:
            gen.p_mw = float(dispatch_mw[gen.id])
    for sg in clone.static_generators:
        if sg.id in dispatch_mw:
            sg.p_mw = float(dispatch_mw[sg.id])
            sg.scaling = 1.0
    return clone


def _limits(grid: VoltGrid) -> dict[str, tuple[float, float]]:
    """(min_p_mw, max_p_mw) per controllable generator element id."""
    out: dict[str, tuple[float, float]] = {}
    for gen in grid.generators:
        if gen.in_service and not gen.slack:
            out[gen.id] = (0.0, float(gen.sn_mva))
    for sg in grid.static_generators:
        if sg.in_service and sg.sn_mva:
            out[sg.id] = (0.0, float(sg.sn_mva))
    return out


def _bus_of(grid: VoltGrid, element_id: str) -> str | None:
    for gen in (*grid.generators, *grid.static_generators):
        if gen.id == element_id:
            return gen.bus
    return None


def _worst_violation(screen: dict) -> dict | None:
    worst = None
    for case in screen.get("contingencies", []):
        if not case.get("converged") or case.get("isolated_buses"):
            continue  # topology-infeasible: redispatch cannot fix
        score = case.get("max_loading_percent", 0.0)
        if score > 100.0 and (worst is None or score > worst[0]):
            worst = (score, case)
    return worst[1] if worst else None


def _overloaded_branch(grid: VoltGrid, case: dict) -> tuple[str, float, float, float] | None:
    """(branch_id, flow_mva, limit_mva, flow_sign) for the most overloaded branch."""
    outage = outage_grid(grid, case["kind"], case["element_id"])
    results = run_load_flow(outage)
    if not results.converged:
        return None
    best: tuple[float, str, float, float, float] | None = None
    rows = {**results.lines, **results.transformers}
    for branch_id, row in rows.items():
        if row.loading_percent is None or row.loading_percent <= 100.0:
            continue
        flow = (row.p_from_mw**2 + row.q_from_mvar**2) ** 0.5
        limit = flow * 100.0 / row.loading_percent if row.loading_percent > 0 else flow
        sign = 1.0 if row.p_from_mw >= 0 else -1.0
        if best is None or row.loading_percent > best[0]:
            best = (row.loading_percent, branch_id, flow, limit, sign)
    if best is None:
        return None
    return best[1], best[2], best[3], best[4]


def _corrective_shift(
    contingency_grid: VoltGrid, branch_id: str, flow_sign: float, excess_mva: float,
    full_step: bool = False,
) -> dict[str, float]:
    """PTDF counterflow shift (MW) relieving *branch_id* by ~*excess_mva*.

    Sensitivities are computed on the contingency network itself (outaged
    element removed). Effect on flow magnitude per MW at a bus is
    ``flow_sign * PTDF[bus]``: increase generation where it is negative,
    decrease where positive. Single-generator moves are allowed (the
    slack picks up the balance in the re-solve).
    """
    ptdf = flow_sensitivities(contingency_grid)["ptdf"].get(branch_id)
    if not ptdf:
        return {}
    gen_ids = {g.id for g in contingency_grid.generators}
    ups: list[tuple[float, str, float]] = []
    downs: list[tuple[float, str, float]] = []
    for gen_id, (p_min, p_max) in _limits(contingency_grid).items():
        bus = _bus_of(contingency_grid, gen_id)
        if bus is None or bus not in ptdf:
            continue
        el = _get_element(
            contingency_grid,
            "generator" if gen_id in gen_ids else "static_generator",
            gen_id,
        )
        p_now = float(el.p_mw) * float(getattr(el, "scaling", 1.0) or 1.0)
        eff = flow_sign * ptdf[bus]
        if eff < -1e-9:
            ups.append((eff, gen_id, p_max - p_now))
        elif eff > 1e-9:
            downs.append((eff, gen_id, p_now - p_min))
    ups = [u for u in ups if u[2] > 1e-9]
    downs = [d for d in downs if d[2] > 1e-9]
    if not ups and not downs:
        return {}
    # Damped move normally: full-excess shifts overshoot when several
    # contingencies interact (relieving one outage can overload another),
    # letting the screening loop converge to a balanced preventive dispatch.
    # Near the limit (small excess) take the full step to avoid asymptotic
    # creep around 100% loading.
    damp = 1.0 if full_step else 0.7
    shift: dict[str, float] = {}
    if ups and downs:
        eff_d, gid_d, avail_d = max(downs)
        eff_u, gid_u, avail_u = min(ups)
        spread = eff_d - eff_u
        if spread <= 1e-9:
            return {}
        move = damp * min(excess_mva / spread, avail_d, avail_u)
        if move > 1e-9:
            shift[gid_d] = -move
            shift[gid_u] = move
    elif ups:
        eff_u, gid_u, avail_u = min(ups)
        move = damp * min(excess_mva / abs(eff_u), avail_u)
        if move > 1e-9:
            shift[gid_u] = move
    else:
        eff_d, gid_d, avail_d = max(downs)
        move = damp * min(excess_mva / eff_d, avail_d)
        if move > 1e-9:
            shift[gid_d] = -move
    return shift


def _compensating_gen(grid: VoltGrid, exclude: set[str], imbalance: float) -> tuple[str, float] | None:
    """(generator id, max offset MW) to counteract *imbalance* (largest headroom)."""
    gen_ids = {g.id for g in grid.generators}
    best: tuple[float, str] | None = None
    for gen_id, (p_min, p_max) in _limits(grid).items():
        if gen_id in exclude:
            continue
        el = _get_element(
            grid, "generator" if gen_id in gen_ids else "static_generator", gen_id
        )
        p_now = float(el.p_mw) * float(getattr(el, "scaling", 1.0) or 1.0)
        headroom = (p_now - p_min) if imbalance > 0 else (p_max - p_now)
        if headroom > 1e-9 and (best is None or headroom > best[0]):
            best = (headroom, gen_id)
    return (best[1], best[0]) if best else None


def run_scopf(
    grid: VoltGrid,
    costs: dict[str, Any] | None = None,
    rules: dict | None = None,
    max_iterations: int = 10,
    check_n_minus_1_1: bool = False,
    max_pairs: int = 50,
    max_cases: int = 100,
) -> dict:
    """Preventive SCOPF by iterative OPF + N-1 screening + PTDF redispatch (D6)."""
    messages: list[str] = []
    base_opf = run_opf(grid, costs=costs)
    if not base_opf.get("optimal"):
        return {
            "study": "scopf",
            "secure": False,
            "base_opf": base_opf,
            "dispatch_mw": {},
            "iterations": [],
            "messages": ["Base-case OPF did not reach optimality; SCOPF aborted.", *base_opf.get("messages", [])],
        }

    dispatch = dict(base_opf.get("dispatch_mw") or {})
    dispatched = _apply_dispatch(grid, dispatch)
    screen = run_contingencies(dispatched, rules=rules, max_cases=max_cases)
    iterations: list[dict[str, Any]] = []

    for it in range(1, max_iterations + 1):
        worst = _worst_violation(screen)
        if worst is None:
            break
        branch = _overloaded_branch(dispatched, worst)
        if branch is None:
            messages.append(f"Iteration {it}: could not locate overloaded branch for {worst['element_id']}.")
            break
        branch_id, flow_mva, limit_mva, flow_sign = branch
        contingency_grid = outage_grid(dispatched, worst["kind"], worst["element_id"])
        shift = _corrective_shift(
            contingency_grid,
            branch_id,
            flow_sign,
            flow_mva - limit_mva,
            full_step=(flow_mva - limit_mva) < 0.05 * limit_mva,
        )
        if shift:
            # Rebalance single-sided shifts on the preventive (base) dispatch
            # so total generation stays matched to load; otherwise the slack
            # absorbs the surplus and new violations appear in other cases.
            imbalance = sum(shift.values())
            if abs(imbalance) > 1e-9:
                comp = _compensating_gen(dispatched, set(shift), imbalance)
                if comp is not None:
                    gid, max_offset = comp
                    offset = min(abs(imbalance), max_offset)
                    shift[gid] = shift.get(gid, 0.0) - (offset if imbalance > 0 else -offset)
        if not shift:
            messages.append(
                f"Iteration {it}: no corrective redispatch available for branch {branch_id} "
                f"({worst['kind']} outage {worst['element_id']}); remains insecure."
            )
            iterations.append({"iteration": it, "branch_id": branch_id, "shift_mw": {}, "applied": False})
            break
        for gen_id, delta in shift.items():
            dispatch[gen_id] = dispatch.get(gen_id, 0.0) + delta
        dispatched = _apply_dispatch(grid, dispatch)
        screen = run_contingencies(dispatched, rules=rules, max_cases=max_cases)
        iterations.append(
            {
                "iteration": it,
                "contingency": {"kind": worst["kind"], "element_id": worst["element_id"]},
                "branch_id": branch_id,
                "shift_mw": shift,
                "applied": True,
            }
        )

    secure = _worst_violation(screen) is None
    topo_infeasible = [
        {"kind": c["kind"], "element_id": c["element_id"]}
        for c in screen.get("contingencies", [])
        if not c.get("converged") or c.get("isolated_buses")
    ]

    result: dict[str, Any] = {
        "study": "scopf",
        "secure": secure,
        "base_opf": {k: v for k, v in base_opf.items() if k != "load_flow"},
        "dispatch_mw": dispatch,
        "screening_after": screen,
        "topology_infeasible_contingencies": topo_infeasible,
        "iterations": iterations,
        "messages": messages
        + [
            "Preventive SCOPF (iterative screening + PTDF redispatch); "
            "not a simultaneous optimisation."
        ],
    }

    if check_n_minus_1_1:
        result["n_minus_1_1"] = _screen_pairs(dispatched, rules, max_cases, max_pairs)
    return result


def _screen_pairs(grid: VoltGrid, rules: dict | None, max_cases: int, max_pairs: int) -> dict:
    """Screen N-1-1 pairs among the worst single contingencies (capped)."""
    singles = run_contingencies(grid, rules=rules, max_cases=max_cases)
    ranked = sorted(
        singles.get("contingencies", []),
        key=lambda c: c.get("max_loading_percent", 0.0),
        reverse=True,
    )
    firsts = [c for c in ranked if c.get("converged")][:5] or ranked[:1]
    elements = [
        (c["kind"], c["element_id"])
        for c in singles.get("contingencies", [])
        if c.get("converged")
    ]
    pairs: list[dict[str, Any]] = []
    worst_pair: dict[str, Any] | None = None
    checked = 0
    for first in firsts:
        g1 = outage_grid(grid, first["kind"], first["element_id"])
        for kind, element_id in elements:
            if (kind, element_id) == (first["kind"], first["element_id"]) or checked >= max_pairs:
                continue
            try:
                g2 = outage_grid(g1, kind, element_id)
            except ValueError:
                continue
            checked += 1
            res = run_load_flow(g2, rules=rules)
            summary = {
                "first": {"kind": first["kind"], "element_id": first["element_id"]},
                "second": {"kind": kind, "element_id": element_id},
                "converged": bool(res.converged),
                "max_loading_percent": max(
                    [r.loading_percent or 0.0 for r in (*res.lines.values(), *res.transformers.values())],
                    default=0.0,
                ),
            }
            pairs.append(summary)
            if worst_pair is None or summary["max_loading_percent"] > worst_pair["max_loading_percent"]:
                worst_pair = summary
        if checked >= max_pairs:
            break
    return {
        "pairs_checked": checked,
        "worst_pair": worst_pair,
        "violating_pairs": [p for p in pairs if p["max_loading_percent"] > 100.0],
        "notes": ["N-1-1 screening only (no corrective redispatch for pairs)."],
    }
