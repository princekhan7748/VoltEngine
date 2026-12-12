"""DC load flow (D1) and the shared DC network builder used by sensitivities (D5).

Linearised model: flat voltage profile, ``P = B * theta`` with branch
susceptances from series reactance only (resistance, shunts, taps and
phase shifters neglected; losses ignored). Injections: loads/storages
draw (storage ``p_mw > 0`` = charging), static generators and synchronous
generators inject at fixed P. The slack bus (first in-service external
grid, else a ``slack`` generator, else the first in-service bus) holds
angle 0 and absorbs the power balance.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from voltengine.cgm.models import VoltGrid


@dataclass(frozen=True)
class DcBranch:
    element_id: str
    kind: str
    from_bus: str
    to_bus: str
    x_pu: float  # on the system base


@dataclass(frozen=True)
class DcNetwork:
    bus_ids: list[str]
    branches: list[DcBranch]
    susceptance: np.ndarray  # B' (n x n), pu on system base
    injections_pu: np.ndarray  # net injection per bus (generation - load)
    slack_index: int
    base_mva: float


def _slack_bus_id(grid: VoltGrid, live_buses: list[str]) -> str:
    for eg in grid.external_grids:
        if eg.in_service and eg.bus in live_buses:
            return eg.bus
    for gen in grid.generators:
        if gen.in_service and gen.slack and gen.bus in live_buses:
            return gen.bus
    return live_buses[0]


def build_dc_network(grid: VoltGrid) -> DcNetwork:
    base = float(grid.sn_mva)
    bus_by_id = {b.id: b for b in grid.buses if b.in_service}
    bus_ids = [b.id for b in grid.buses if b.in_service]
    if not bus_ids:
        raise ValueError("Grid has no in-service buses.")
    index = {bid: i for i, bid in enumerate(bus_ids)}

    injections = np.zeros(len(bus_ids))
    for load in grid.loads:
        if load.in_service and load.bus in index:
            injections[index[load.bus]] -= load.p_mw * load.scaling / base
    for sg in grid.static_generators:
        if sg.in_service and sg.bus in index:
            injections[index[sg.bus]] += sg.p_mw * sg.scaling / base
    for gen in grid.generators:
        if gen.in_service and gen.bus in index:
            injections[index[gen.bus]] += gen.p_mw / base
    for st in grid.storages:
        if st.in_service and st.bus in index:
            injections[index[st.bus]] -= st.p_mw / base  # p>0 charging = load

    branches: list[DcBranch] = []
    B = np.zeros((len(bus_ids), len(bus_ids)))
    for line in grid.lines:
        if not line.in_service or line.from_bus not in index or line.to_bus not in index:
            continue
        vn = bus_by_id[line.from_bus].vn_kv
        z_base = vn * vn / base
        x_pu = line.x_ohm_per_km * line.length_km / max(line.parallel, 1) / z_base
        if x_pu <= 0:
            continue
        branches.append(DcBranch(line.id, "line", line.from_bus, line.to_bus, float(x_pu)))
    for trafo in grid.transformers:
        if not trafo.in_service or trafo.hv_bus not in index or trafo.lv_bus not in index:
            continue
        # vk% on the transformer base -> system base, per parallel unit.
        x_pu = (trafo.vk_percent / 100.0) * (base / trafo.sn_mva) / max(trafo.parallel, 1)
        if x_pu <= 0:
            continue
        branches.append(DcBranch(trafo.id, "transformer", trafo.hv_bus, trafo.lv_bus, float(x_pu)))
    for br in branches:
        i, j = index[br.from_bus], index[br.to_bus]
        b = 1.0 / br.x_pu
        B[i, i] += b
        B[j, j] += b
        B[i, j] -= b
        B[j, i] -= b

    slack_id = _slack_bus_id(grid, bus_ids)
    return DcNetwork(bus_ids, branches, B, injections, index[slack_id], base)


def _reduced_inverse(network: DcNetwork) -> np.ndarray:
    """Inverse of B with the slack row/col removed, re-embedded full-size (slack row/col = 0)."""
    n = len(network.bus_ids)
    keep = [i for i in range(n) if i != network.slack_index]
    if not keep:
        return np.zeros((0, 0))
    B_red = network.susceptance[np.ix_(keep, keep)]
    try:
        X_red = np.linalg.inv(B_red)
    except np.linalg.LinAlgError as exc:
        raise ValueError(
            "DC susceptance matrix is singular — the network likely has an island "
            "disconnected from the slack bus. Check in-service branches/buses."
        ) from exc
    X = np.zeros((n, n))
    X[np.ix_(keep, keep)] = X_red
    return X


def run_dc_load_flow(grid: VoltGrid) -> dict:
    """Solve the DC load flow. Returns angles, injections and branch flows (MW)."""
    net = build_dc_network(grid)
    X = _reduced_inverse(net)
    theta = X @ net.injections_pu  # slack injection is free; its angle stays 0
    index = {bid: i for i, bid in enumerate(net.bus_ids)}
    flows = []
    for br in net.branches:
        i, j = index[br.from_bus], index[br.to_bus]
        flow_pu = (theta[i] - theta[j]) / br.x_pu
        flows.append(
            {
                "id": br.element_id,
                "kind": br.kind,
                "from_bus": br.from_bus,
                "to_bus": br.to_bus,
                "x_pu": br.x_pu,
                "flow_mw": flow_pu * net.base_mva,
            }
        )
    slack_angle = float(theta[net.slack_index])
    return {
        "study": "dc_load_flow",
        "converged": True,
        "base_mva": net.base_mva,
        "slack_bus": net.bus_ids[net.slack_index],
        "bus_angles_deg": {
            bid: float(np.degrees(theta[index[bid]] - slack_angle)) for bid in net.bus_ids
        },
        "bus_injections_mw": {
            bid: float(net.injections_pu[index[bid]] * net.base_mva) for bid in net.bus_ids
        },
        "branch_flows": flows,
        "notes": [
            "Linear DC approximation: losses, resistance, voltage magnitude and reactive "
            "power are ignored; tap positions and phase shift are not modelled.",
            "Slack bus absorbs the balance and is fixed at 0 degrees.",
        ],
    }
