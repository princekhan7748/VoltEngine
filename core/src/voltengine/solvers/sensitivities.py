"""Sensitivity analysis (D5).

Two families:

* **PTDF / flow sensitivities** — exact for the linear DC model:
  ``dP_branch / dP_injection`` from the reduced inverse susceptance
  matrix (see :mod:`voltengine.solvers.dc_load_flow`).
* **Voltage sensitivities** — finite-difference around the AC load flow:
  ``dV/dP`` and ``dV/dQ`` (pu voltage per pu injection on the system
  base) by perturbing an injection at each candidate bus and re-solving.
  Forward differences with a 0.01 pu step; candidate buses are capped so
  the number of extra load-flow runs stays sane.
"""

from __future__ import annotations

import copy

import numpy as np

from voltengine.cgm.models import Load, StaticGenerator, VoltGrid
from voltengine.solvers.dc_load_flow import _reduced_inverse, build_dc_network
from voltengine.solvers.studies import run_load_flow

DEFAULT_MAX_INJECTION_BUSES = 20
_STEP_PU = 0.01


def flow_sensitivities(grid: VoltGrid) -> dict:
    """PTDF matrix: branch flow sensitivity to a power injection at each bus."""
    net = build_dc_network(grid)
    X = _reduced_inverse(net)
    index = {bid: i for i, bid in enumerate(net.bus_ids)}
    ptdf: dict[str, dict[str, float]] = {}
    for br in net.branches:
        i, j = index[br.from_bus], index[br.to_bus]
        row = (X[i, :] - X[j, :]) / br.x_pu
        ptdf[br.element_id] = {bid: float(row[index[bid]]) for bid in net.bus_ids}
    return {
        "study": "flow_sensitivities",
        "base_mva": net.base_mva,
        "slack_bus": net.bus_ids[net.slack_index],
        "reference": "slack bus injection is the balancing counterpart (all-zero PTDF column)",
        "ptdf": ptdf,
        "notes": ["Linear DC sensitivities; losses and voltage dependence ignored."],
    }


def _perturbed(grid: VoltGrid, bus_id: str, dp_pu: float, dq_pu: float) -> VoltGrid:
    """Grid copy with an extra injection (generation +, load −) at *bus_id*."""
    clone = VoltGrid.model_validate(copy.deepcopy(grid.model_dump(mode="json")))
    base = clone.sn_mva
    for load in clone.loads:
        if load.in_service and load.bus == bus_id:
            load.p_mw -= dp_pu * base
            load.q_mvar -= dq_pu * base
            return clone
    for sg in clone.static_generators:
        if sg.in_service and sg.bus == bus_id:
            sg.p_mw = max(0.0, sg.p_mw + dp_pu * base)
            sg.q_mvar += dq_pu * base
            return clone
    # No existing element to adjust: add a small static generator/load pair element.
    if dq_pu:
        clone.loads.append(
            Load(id=f"sens-load-{bus_id}", bus=bus_id, p_mw=-dp_pu * base, q_mvar=-dq_pu * base)
        )
    else:
        clone.static_generators.append(
            StaticGenerator(id=f"sens-gen-{bus_id}", bus=bus_id, p_mw=max(0.0, dp_pu * base), q_mvar=0.0)
        )
    return clone


def voltage_sensitivities(
    grid: VoltGrid,
    max_injection_buses: int = DEFAULT_MAX_INJECTION_BUSES,
    bus_ids: list[str] | None = None,
) -> dict:
    """Finite-difference dV/dP and dV/dQ (pu V per pu injection) around the AC solution."""
    base = run_load_flow(grid)
    if not base.converged:
        raise ValueError(f"Base AC load flow did not converge: {'; '.join(base.messages)}")
    candidates = list(bus_ids) if bus_ids else [lg.bus for lg in grid.loads if lg.in_service]
    seen: list[str] = []
    for bid in candidates:
        if bid not in seen:
            seen.append(bid)
    if len(seen) > max_injection_buses:
        raise ValueError(
            f"{len(seen)} injection buses exceed the cap of {max_injection_buses}; "
            "pass bus_ids to select a subset."
        )
    base_v = {bid: r.vm_pu for bid, r in base.buses.items()}

    dv_dp: dict[str, dict[str, float]] = {bid: {} for bid in base_v}
    dv_dq: dict[str, dict[str, float]] = {bid: {} for bid in base_v}
    for inj_bus in seen:
        for kind, dp, dq in (("p", _STEP_PU, 0.0), ("q", 0.0, _STEP_PU)):
            perturbed = run_load_flow(_perturbed(grid, inj_bus, dp, dq))
            if not perturbed.converged:
                raise ValueError(
                    f"Load flow did not converge with {_STEP_PU} pu {kind.upper()} perturbation "
                    f"at bus {inj_bus}."
                )
            for bid, row in perturbed.buses.items():
                target = dv_dp if kind == "p" else dv_dq
                target[bid][inj_bus] = float((row.vm_pu - base_v[bid]) / _STEP_PU)

    return {
        "study": "voltage_sensitivities",
        "method": f"forward finite difference, step {_STEP_PU} pu on the system base ({grid.sn_mva} MVA)",
        "base_voltages_pu": {bid: float(v) for bid, v in base_v.items()},
        "injection_buses": seen,
        "dv_dp_pu_per_pu": dv_dp,
        "dv_dq_pu_per_pu": dv_dq,
        "notes": [
            "Sensitivities are local (linearised at the base operating point).",
            "Slack/external-grid buses are included as rows but voltage-controlled "
            "buses will show near-zero sensitivity to reactive injection.",
        ],
    }
