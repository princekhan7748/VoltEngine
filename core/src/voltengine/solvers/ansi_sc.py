"""ANSI/IEEE C37-style symmetrical short-circuit calculation.

Pandapower's ``calc_sc`` implements IEC 60909 only, so the ANSI path is
computed here from a per-unit bus admittance matrix built directly from
the VoltGrid:

- Branch impedances: lines (r/x per km, length, parallel) and
  two-winding transformers (vk/vkr percent on their own rating).
- Sources as shunt impedances to ground: external grids from their
  short-circuit power (Z = Vn^2/S''k, split R/X by the rx ratio),
  synchronous machines from subtransient reactance x''d, and inverter
  sources (PV/wind/BESS) as a current-limited impedance
  (fault current = k_sc x rated current, cf. StaticGenerator.k_sc).
- Fault current at a bus = prefault (nominal) voltage divided by the
  Thevenin impedance Zbus[i,i]; the result is the symmetrical rms
  current comparable to ANSI C37.010 *total* fault current before
  decrement factors. The peak (making) current uses the exact
  fully-offset first-peak relation with the bus X/R ratio,
  ip = sqrt(2) * Ik * (1 + exp(-pi/(X/R))).

Documented approximations (this is an engineering estimate, NOT a full
ANSI C37.010 network reduction): load currents and induction-motor
contribution are neglected; transformer taps and phase shift are
ignored; prefault voltage is nominal (1.0 p.u.), not load-flow
voltage. Three-phase faults only.

Interrupting duty (A6): the fault current is split by Zbus
superposition into a local synchronous-machine share and a remote
share (external grid + inverters). The machine share is decremented
with a C37.010 Fig. 6-style average curve fit
``D(t) = 0.62 + 0.38*exp(-t/0.30s)`` and the total is multiplied by the
asymmetry factor ``sqrt(1 + 2*exp(-2t/Ta))`` at contact parting
(default 3 cycles, grid frequency). ``ith`` uses the thermal-equivalent
DC-decay factor ``m = (Ta/tk)(1 - exp(-2tk/Ta))`` (default tk = 1 s).
These are screening fits — a compliance-grade C37.010 study needs the
full network reduction with individual machine decrement curves.

Verified against the hand calculation: a single 11 kV bus fed by a
250 MVA source gives Ik = 250/(sqrt(3)*11) = 13.122 kA.
"""

from __future__ import annotations

import time

import numpy as np

from voltengine.cgm.models import ShortCircuitBusResult, StudyResults, VoltGrid

_BASE_MVA = 100.0


def _open_branches(grid: VoltGrid) -> set[tuple[str, str]]:
    """(kind, element_id) pairs taken out of service by an open switch."""
    opened = set()
    for switch in grid.switches:
        if switch.closed or switch.element_type == "bus":
            continue
        opened.add((switch.element_type, switch.element))
    return opened


def _build_ybus_pu(grid: VoltGrid, case: str):
    """Per-unit Ybus on a 100 MVA base plus bus index/voltage maps.

    Returns (bus_ids, vn_kv, Ybus, source_buses, source_shunts, errors).
    """
    buses = [bus for bus in grid.buses if bus.in_service]
    index = {bus.id: i for i, bus in enumerate(buses)}
    vn = {bus.id: bus.vn_kv for bus in buses}
    ybus = np.zeros((len(buses), len(buses)), dtype=complex)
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
    for line in grid.lines:
        if not line.in_service or ("line", line.id) in opened:
            continue
        z_ohm = complex(line.r_ohm_per_km, line.x_ohm_per_km) * line.length_km
        z_ohm /= max(line.parallel, 1)
        add_branch(line.from_bus, line.to_bus, z_pu_from_ohm(z_ohm, vn.get(line.from_bus, 1.0)))

    for trafo in grid.transformers:
        if not trafo.in_service or ("transformer", trafo.id) in opened:
            continue
        r_pu_own = trafo.vkr_percent / 100.0
        x_pu_own = float(np.sqrt(max(trafo.vk_percent**2 - trafo.vkr_percent**2, 0.0))) / 100.0
        z_pu = complex(r_pu_own, x_pu_own) * _BASE_MVA / trafo.sn_mva
        add_branch(trafo.hv_bus, trafo.lv_bus, z_pu * max(trafo.parallel, 1) ** -1)

    source_buses: set[str] = set()
    source_shunts: dict[str, list[tuple[str, complex]]] = {}

    def add_source(bus_id: str, kind: str, z_pu: complex) -> None:
        add_shunt(bus_id, z_pu)
        if bus_id in index and abs(z_pu) != 0:
            source_buses.add(bus_id)
            source_shunts.setdefault(bus_id, []).append((kind, 1.0 / z_pu))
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
        x_pu = z_mag / float(np.sqrt(1.0 + rx * rx))
        add_source(ext.bus, "remote", complex(rx * x_pu, x_pu))

    for gen in grid.generators:
        if not gen.in_service or gen.bus not in index or gen.xdss_pu is None:
            continue
        z_pu = complex(0.0, gen.xdss_pu * _BASE_MVA / gen.sn_mva)
        if gen.rdss_ohm:
            z_pu += z_pu_from_ohm(complex(gen.rdss_ohm, 0.0), gen.vn_kv or vn[gen.bus])
        else:
            z_pu += complex(abs(z_pu) / 10.0, 0.0)  # documented default X/R = 10
        add_source(gen.bus, "machine", z_pu)

    for sgen in grid.static_generators:
        if not sgen.in_service or sgen.bus not in index or not sgen.sn_mva:
            continue
        z_pu = complex(0.0, _BASE_MVA / (sgen.k_sc * sgen.sn_mva))
        add_source(sgen.bus, "inverter", z_pu + complex(abs(z_pu) * 0.05, 0.0))

    for storage in grid.storages:
        if not storage.in_service or storage.bus not in index or not storage.sn_mva:
            continue
        z_pu = complex(0.0, _BASE_MVA / (1.2 * storage.sn_mva))
        add_source(storage.bus, "inverter", z_pu + complex(abs(z_pu) * 0.05, 0.0))

    for shunt in grid.shunts:
        if not shunt.in_service or shunt.bus not in index or shunt.q_mvar == 0:
            continue
        # q_mvar > 0 = reactor (absorbs vars -> inductive, -j), < 0 = capacitor.
        ybus[index[shunt.bus], index[shunt.bus]] += -1j * shunt.q_mvar / _BASE_MVA

    return [bus.id for bus in buses], vn, ybus, source_buses, source_shunts, errors


def _reachable(bus_ids, grid: VoltGrid, source_buses: set[str]) -> set[str]:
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


def _machine_decrement(t_s: float) -> float:
    """C37.010 Fig. 6-style average local-machine AC decrement fit (screening)."""
    return 0.62 + 0.38 * float(np.exp(-t_s / 0.30))


def run_ansi_short_circuit(
    grid: VoltGrid,
    rules: dict | None = None,
    fault: str = "3ph",
    case: str = "max",
    write_back: bool = False,
    started: float | None = None,
    contact_parting_cycles: float = 3.0,
    thermal_time_s: float = 1.0,
) -> StudyResults:
    """ANSI C37 symmetrical duties + decrement interrupting duty (A6; see docstring)."""
    started = started if started is not None else time.perf_counter()
    results = StudyResults(
        study="short_circuit",
        converged=False,
        solver="ANSI C37.010 decrement (approx.)",
        solver_version="ansi-c37-decrement-1.0",
        fault=fault,
        case=case,
    )
    if fault != "3ph":
        results.messages.append(
            "ANSI C37 path currently supports three-phase faults only "
            f"(requested fault={fault!r}). Use IEC 60909 for 1ph/2ph."
        )
        results.elapsed_ms = (time.perf_counter() - started) * 1000
        return results

    bus_ids, vn, ybus, source_buses, source_shunts, errors = _build_ybus_pu(grid, case)
    if errors:
        results.messages.extend(errors)
    if not source_buses:
        results.messages.append(
            "ANSI short-circuit calculation requires an in-service source "
            "(external grid with short-circuit power, synchronous generator "
            "with x''d, or inverter with sn_mva)."
        )
        results.elapsed_ms = (time.perf_counter() - started) * 1000
        return results

    reachable = _reachable(bus_ids, grid, source_buses)
    keep = [i for i, bus_id in enumerate(bus_ids) if bus_id in reachable]
    isolated = sorted(set(bus_ids) - reachable)
    if isolated:
        results.messages.append(f"Buses without a source path (no ANSI fault duty): {isolated}")
    if not keep:
        results.elapsed_ms = (time.perf_counter() - started) * 1000
        return results

    reduced = ybus[np.ix_(keep, keep)]
    try:
        zbus = np.linalg.inv(reduced)
    except np.linalg.LinAlgError:
        zbus = np.linalg.pinv(reduced)

    pos_of_bus = {bus_ids[row]: pos for pos, row in enumerate(keep)}
    freq = float(grid.frequency_hz)
    t_sep = contact_parting_cycles / freq
    decrement = _machine_decrement(t_sep)
    for pos, row in enumerate(keep):
        bus_id = bus_ids[row]
        z_th = zbus[pos, pos]
        if abs(z_th) == 0:
            continue
        ik_ka = _BASE_MVA / (np.sqrt(3.0) * vn[bus_id] * abs(z_th))
        xr = (z_th.imag / z_th.real) if z_th.real > 1e-12 else float("inf")
        peak_factor = 1.0 + float(np.exp(-np.pi / xr)) if np.isfinite(xr) else 1.0
        # A6: local synchronous-machine share of the fault current by Zbus
        # superposition (shares sum to 1 at uniform prefault voltage).
        local_frac = 0.0
        for src_bus, shunts in source_shunts.items():
            src_pos = pos_of_bus.get(src_bus)
            if src_pos is None:
                continue
            for kind, y_adm in shunts:
                if kind == "machine":
                    local_frac += float(np.real(zbus[pos, src_pos] * y_adm))
        local_frac = min(1.0, max(0.0, local_frac))
        ta = xr / (2.0 * np.pi * freq) if np.isfinite(xr) else float("inf")
        asym_factor = float(np.sqrt(1.0 + 2.0 * np.exp(-2.0 * t_sep / ta))) if ta > 0 else 1.0
        interrupting = float(ik_ka) * asym_factor * ((1.0 - local_frac) + local_frac * decrement)
        if not np.isfinite(ta):
            m_factor = 2.0  # low-loss limit: DC offset never decays
        elif ta > 0 and thermal_time_s > 0:
            m_factor = (ta / thermal_time_s) * (1.0 - float(np.exp(-2.0 * thermal_time_s / ta)))
        else:
            m_factor = 0.0
        ith = float(ik_ka) * float(np.sqrt(1.0 + max(m_factor, 0.0)))
        results.short_circuit[bus_id] = ShortCircuitBusResult(
            ikss_ka=float(ik_ka),
            ip_ka=float(np.sqrt(2.0) * ik_ka * peak_factor),
            ith_ka=ith,
            skss_mw=float(np.sqrt(3.0) * vn[bus_id] * ik_ka),
            interrupting_ka=interrupting,
            local_generation_fraction=local_frac,
        )
    results.converged = bool(results.short_circuit)
    results.messages.append(
        "ANSI C37.010 duty: prefault voltage = nominal; loads/motor "
        "contribution, taps and phase shift neglected. Interrupting duty uses "
        "a Zbus source split + C37.010-style machine decrement fit at contact "
        f"parting ({contact_parting_cycles:g} cycles) — screening accuracy, "
        "not a full network-reduction study (see solvers/ansi_sc.py)."
    )
    results.elapsed_ms = (time.perf_counter() - started) * 1000
    if rules is not None and results.converged:
        from voltengine.checks.rules import evaluate_short_circuit

        results.violations = evaluate_short_circuit(grid, results, rules)
    if write_back:
        grid.results["short_circuit"] = results
    return results
