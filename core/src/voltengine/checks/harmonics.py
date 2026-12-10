"""Simplified harmonic frequency scan (voltage distortion at buses).

This module provides a conservative, phase-agnostic harmonic voltage scan.
All harmonic current injections are treated as magnitude-only (phase = 0
reference) and voltages are summed as absolute magnitudes, which yields
conservative (high-side) THD estimates compared to a phasor-accurate scan.

Approximations (documented explicitly):
- No load harmonic damping (loads are open-circuit at harmonic frequencies).
- No resonance modelling beyond network impedance (no frequency sweep).
- Transformer magnetising impedance neglected.
- Shunt capacitors: susceptance scaled by harmonic order h (B_h = h * B_1);
  reactors and resistive shunts are kept at fundamental values.
  (Grid shunt elements from the model are skipped to avoid sign ambiguity
  between capacitive/inductive; only branch charging capacitance is scaled.)
- Skin effect on branch resistance: R(h) = R_1 * sqrt(h).
- Inductive reactance scales linearly: X(h) = X_1 * h.
- Transformer leakage: same scaling (R*sqrt(h), X*h).
- External grid / generator source impedance: R_s + j*h*X_s.
- Prefault voltage is nominal (1.0 p.u. phase-to-ground); no load-flow voltage.
- Phase angles of all injections are aligned (worst-case magnitude summation).
- Three-phase balanced system only; zero/negative sequence not modelled.

Use for screening and order-of-magnitude estimates only.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from voltengine.cgm.models import VoltGrid

_BASE_MVA = 100.0


def _open_branches(grid: "VoltGrid") -> set[tuple[str, str]]:
    opened = set()
    for switch in grid.switches:
        if switch.closed or switch.element_type == "bus":
            continue
        opened.add((switch.element_type, switch.element))
    return opened


def _build_ybus_harmonic(
    grid: "VoltGrid",
    h: int,
    case: str = "max",
) -> tuple[list[str], dict[str, float], np.ndarray, set[str], list[str]]:
    """Build per-unit Ybus for harmonic order h on 100 MVA base.

    Returns (bus_ids, vn_kv_map, Ybus, source_buses, errors).
    """
    buses = [bus for bus in grid.buses if bus.in_service]
    index = {bus.id: i for i, bus in enumerate(buses)}
    vn = {bus.id: bus.vn_kv for bus in buses}
    n = len(buses)
    ybus = np.zeros((n, n), dtype=complex)
    errors: list[str] = []

    def add_branch(a: str, b: str, z_pu: complex) -> None:
        if a not in index or b not in index or abs(z_pu) == 0:
            return
        y = 1.0 / z_pu
        ia, ib = index[a], index[b]
        ybus[ia, ia] += y
        ybus[ib, ib] += y
        ybus[ia, ib] -= y
        ybus[ib, ia] -= y

    def add_shunt(bus_id: str, z_pu: complex) -> None:
        if bus_id in index and abs(z_pu) != 0:
            ybus[index[bus_id], index[bus_id]] += 1.0 / z_pu

    def z_pu_from_ohm(z_ohm: complex, vn_kv: float) -> complex:
        return z_ohm * _BASE_MVA / (vn_kv * vn_kv)

    opened = _open_branches(grid)
    sqrt_h = math.sqrt(h)

    for line in grid.lines:
        if not line.in_service or ("line", line.id) in opened:
            continue
        r1 = line.r_ohm_per_km * line.length_km / max(line.parallel, 1)
        x1 = line.x_ohm_per_km * line.length_km / max(line.parallel, 1)
        z_ohm = complex(r1 * sqrt_h, x1 * h)
        add_branch(line.from_bus, line.to_bus, z_pu_from_ohm(z_ohm, vn.get(line.from_bus, 1.0)))

    for trafo in grid.transformers:
        if not trafo.in_service or ("transformer", trafo.id) in opened:
            continue
        r_pu_own = trafo.vkr_percent / 100.0
        x_pu_own = float(math.sqrt(max(trafo.vk_percent**2 - trafo.vkr_percent**2, 0.0))) / 100.0
        r_pu_h = r_pu_own * sqrt_h * _BASE_MVA / trafo.sn_mva
        x_pu_h = x_pu_own * h * _BASE_MVA / trafo.sn_mva
        z_pu = complex(r_pu_h, x_pu_h) / max(trafo.parallel, 1)
        add_branch(trafo.hv_bus, trafo.lv_bus, z_pu)

    source_buses: set[str] = set()
    for ext in grid.external_grids:
        if not ext.in_service or ext.bus not in index:
            continue
        s_sc = ext.s_sc_max_mva if case == "max" else ext.s_sc_min_mva
        if s_sc is None:
            errors.append(
                f"External grid {ext.id} has no {'s_sc_max_mva' if case == 'max' else 's_sc_min_mva'}."
            )
            continue
        rx = (ext.rx_max if case == "max" else ext.rx_min) or 0.0
        z_mag = _BASE_MVA / s_sc
        x_pu_1 = z_mag / float(math.sqrt(1.0 + rx * rx))
        r_pu_1 = rx * x_pu_1
        r_pu_h = r_pu_1
        x_pu_h = x_pu_1 * h
        add_shunt(ext.bus, complex(r_pu_h, x_pu_h))
        source_buses.add(ext.bus)

    for gen in grid.generators:
        if not gen.in_service or gen.bus not in index or gen.xdss_pu is None:
            continue
        x_pu_1 = gen.xdss_pu * _BASE_MVA / gen.sn_mva
        if gen.rdss_ohm:
            r_pu_1 = z_pu_from_ohm(complex(gen.rdss_ohm, 0.0), gen.vn_kv or vn[gen.bus]).real
        else:
            r_pu_1 = abs(complex(0.0, x_pu_1)) / 10.0
        r_pu_h = r_pu_1 * sqrt_h
        x_pu_h = x_pu_1 * h
        add_shunt(gen.bus, complex(r_pu_h, x_pu_h))
        source_buses.add(gen.bus)

    for sgen in grid.static_generators:
        if not sgen.in_service or sgen.bus not in index or not sgen.sn_mva:
            continue
        x_pu_1 = _BASE_MVA / (sgen.k_sc * sgen.sn_mva)
        r_pu_1 = x_pu_1 * 0.05
        r_pu_h = r_pu_1 * sqrt_h
        x_pu_h = x_pu_1 * h
        add_shunt(sgen.bus, complex(r_pu_h, x_pu_h))
        source_buses.add(sgen.bus)

    for storage in grid.storages:
        if not storage.in_service or storage.bus not in index or not storage.sn_mva:
            continue
        x_pu_1 = _BASE_MVA / (1.2 * storage.sn_mva)
        r_pu_1 = x_pu_1 * 0.05
        r_pu_h = r_pu_1 * sqrt_h
        x_pu_h = x_pu_1 * h
        add_shunt(storage.bus, complex(r_pu_h, x_pu_h))
        source_buses.add(storage.bus)

    for line in grid.lines:
        if not line.in_service or ("line", line.id) in opened or line.c_nf_per_km == 0:
            continue
        vn_from = vn.get(line.from_bus, 1.0)
        b_1 = (line.c_nf_per_km * 1e-9 * 2 * math.pi * 50.0 * line.length_km) / max(line.parallel, 1)
        b_h = b_1 * h
        y_shunt = 1j * b_h * (vn_from * vn_from) / _BASE_MVA
        if line.from_bus in index:
            ybus[index[line.from_bus], index[line.from_bus]] += y_shunt / 2.0
        if line.to_bus in index:
            ybus[index[line.to_bus], index[line.to_bus]] += y_shunt / 2.0

    return [bus.id for bus in buses], vn, ybus, source_buses, errors


def _reachable(bus_ids: list[str], grid: "VoltGrid", source_buses: set[str]) -> set[str]:
    adjacency: dict[str, set[str]] = {bus_id: set() for bus_id in bus_ids}
    opened = _open_branches(grid)
    for line in grid.lines:
        if line.in_service and ("line", line.id) not in opened:
            adjacency.get(line.from_bus, set()).add(line.to_bus)
            adjacency.get(line.to_bus, set()).add(line.from_bus)
    for trafo in grid.transformers:
        if trafo.in_service and ("transformer", trafo.id) not in opened:
            adjacency.get(trafo.hv_bus, set()).add(trafo.lv_bus)
            adjacency.get(trafo.lv_bus, set()).add(trafo.hv_bus)
    seen = set(source_buses)
    frontier = list(source_buses)
    while frontier:
        node = frontier.pop()
        for neighbor in adjacency.get(node, ()):
            if neighbor not in seen:
                seen.add(neighbor)
                frontier.append(neighbor)
    return seen


def harmonic_scan(
    grid: "VoltGrid",
    injections: dict[str, dict[int, float]],
    case: str = "max",
) -> dict:
    """Harmonic voltage scan at all buses.

    Parameters
    ----------
    grid:
        VoltGrid with buses, branches, sources, and shunt charging.
    injections:
        Mapping ``bus_id -> {harmonic_order (int >= 2): current_A_rms}``.
        Current magnitudes are phase-neutral rms values. All phases are
        referenced to 0 degrees; the scan sums absolute voltage magnitudes
        (conservative, phase-agnostic).
    case:
        ``"max"`` or ``"min"`` for external grid source impedance selection.

    Returns
    -------
    dict with keys:
        - "orders": sorted list of harmonic orders found in injections
        - "buses": {bus_id: {"thd_voltage_percent": float,
                              "v_harmonics": {h: volts_phase_neutral},
                              "worst_order": int or None}}
        - "messages": list of info/warning strings
    """
    all_orders = set()
    for bus_inj in injections.values():
        for h in bus_inj:
            if not isinstance(h, int) or h < 2:
                raise ValueError(f"Harmonic order must be int >= 2, got {h!r}")
            all_orders.add(h)
    orders = sorted(all_orders)
    if not orders:
        return {"orders": [], "buses": {}, "messages": ["No harmonic orders provided."]}

    bus_ids_all = {bus.id for bus in grid.buses if bus.in_service}
    for bus_id in injections:
        if bus_id not in bus_ids_all:
            raise ValueError(f"Injection bus {bus_id!r} not found in grid")

    results: dict[str, dict] = {}
    messages: list[str] = []

    for h in orders:
        bus_ids, vn, ybus, source_buses, errors = _build_ybus_harmonic(grid, h, case)
        if errors:
            messages.extend(f"Order {h}: {e}" for e in errors)
        if not source_buses:
            messages.append(f"Order {h}: no source impedance found; skipping.")
            continue

        reachable = _reachable(bus_ids, grid, source_buses)
        keep = [i for i, bid in enumerate(bus_ids) if bid in reachable]
        isolated = sorted(set(bus_ids) - reachable)
        if isolated:
            messages.append(f"Order {h}: buses without source path (skipped): {isolated}")
        if not keep:
            continue

        reduced = ybus[np.ix_(keep, keep)]
        try:
            zbus = np.linalg.inv(reduced)
        except np.linalg.LinAlgError:
            zbus = np.linalg.pinv(reduced)

        i_pu = np.zeros(len(keep), dtype=complex)
        for pos, bus_id in enumerate([bus_ids[i] for i in keep]):
            if bus_id in injections and h in injections[bus_id]:
                i_a = injections[bus_id][h]
                vn_kv = vn[bus_id]
                i_base_a = _BASE_MVA * 1e6 / (math.sqrt(3.0) * vn_kv * 1e3)
                i_pu[pos] = i_a / i_base_a

        v_pu = zbus @ i_pu

        for pos, bus_id in enumerate([bus_ids[i] for i in keep]):
            v_h_pu = abs(v_pu[pos])
            vn_kv = vn[bus_id]
            v_h_v = v_h_pu * (vn_kv * 1e3 / math.sqrt(3.0))
            if bus_id not in results:
                results[bus_id] = {"v_harmonics": {}, "thd_sq_sum": 0.0}
            results[bus_id]["v_harmonics"][h] = float(v_h_v)
            results[bus_id]["thd_sq_sum"] += v_h_v * v_h_v

    for bus_id in list(results.keys()):
        vn_kv = vn.get(bus_id, 0.0)
        if vn_kv == 0.0:
            del results[bus_id]
            continue
        v_fund_v = vn_kv * 1e3 / math.sqrt(3.0)
        thd = math.sqrt(results[bus_id]["thd_sq_sum"]) / v_fund_v * 100.0
        results[bus_id]["thd_voltage_percent"] = float(thd)
        v_harm = results[bus_id]["v_harmonics"]
        worst = max(v_harm, key=v_harm.get) if v_harm else None
        results[bus_id]["worst_order"] = worst
        del results[bus_id]["thd_sq_sum"]

    for bus_id in bus_ids_all:
        if bus_id not in results:
            results[bus_id] = {
                "thd_voltage_percent": 0.0,
                "v_harmonics": {},
                "worst_order": None,
            }

    messages.append(
        "Simplified frequency scan: no load damping, no resonance sweep, "
        "phases aligned worst-case, nominal prefault voltage, shunt capacitors "
        "scaled by h (grid shunt elements skipped). Conservative THD estimate."
    )

    return {
        "orders": orders,
        "buses": results,
        "messages": messages,
    }
