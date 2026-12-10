"""Classical-model transient stability (multi-machine swing equations).

Honoured as an *RMS classical model*, NOT EMT: every in-service synchronous
machine is a constant-magnitude voltage behind its transient reactance (E'
behind x'd) swinging against a Kron-reduced network. External grids are
infinite buses (fixed V angle 0 at vm_pu); loads are constant shunt
admittances from the initial load-flow operating point. The swing equations
are integrated with fixed-step RK4, rebuilding the reduced network for every
fault segment.

Documented approximations (RMS classical model, engineering study grade):
- Generator q is taken from gen.cos_phi (q = p * tan(acos(cos_phi))); when
  cos_phi is not set, q = 0. Generator current at the terminal is
  I = conj(S_conj / V) with S = p + jq on the 100 MVA base, consistent with
  the spec; internal voltage E = V + j * xd_100 * I.
- Pe at the internal node equals the LF-injected real power at t = 0, so the
  no-fault case starts at an equilibrium and delta stays flat.
- Loads are not dynamic: Yload = conj(S / 100) / |V|^2 at the LF voltage,
  folded into Ybus as fixed shunts (constant impedance approximation).
- Network is branch-only: lines (r/x per km * length / parallel) and
  two-winding transformers (vk/vkr on own rating, converted to 100 MVA),
  exactly as in solvers/ansi_sc.py, but WITHOUT source shunts. Line
  impedances use the from_bus voltage base. Transformer taps/phase shift
  ignored, line charging ignored.
- Fault windows add a shunt 1 / (j * z_pu) at the faulted bus (z_pu on the
  100 MVA base); the reduced matrix is rebuilt per segment.
- Swing: M_i = 2 * H_i * Sn_i / 100 (100 MVA base),
  omega_dot = (omega0 / M_i) * (Pm - Pe - D * omega_i), delta_dot = omega_i,
  omega0 = 2 * pi * frequency_hz, Pm_i = p_mw / 100, all integrated with RK4.
- Angles are never wrapped; loss of synchronism is |delta - weighted mean
  delta| > 180 deg (single machine swings against the infinite-bus angle 0).
"""

from __future__ import annotations

import numpy as np

from voltengine.cgm.models import VoltGrid
from voltengine.solvers.studies import run_load_flow

_BASE_MVA = 100.0
_DEFAULT_H = 5.0
_DEFAULT_D = 0.01
_DEFAULT_XD_PU = 0.25


def _failure(message: str) -> dict:
    return {
        "t": [],
        "machines": {},
        "stable": False,
        "max_delta_separation_deg": 0.0,
        "loss_of_synchronism": [],
        "messages": [message],
    }


def simulate_transient_stability(
    grid: VoltGrid,
    machine_params: dict | None = None,
    events: list[dict] | None = None,
    t_end_s: float = 3.0,
    dt_s: float = 0.005,
    fault_impedance_pu: float = 0.05,
) -> dict:
    """Classical-model transient stability simulation.

    Returns {"t", "machines": {id: {"delta_deg", "speed_deviation_pu"}},
    "stable", "max_delta_separation_deg", "loss_of_synchronism", "messages"}.
    """
    machine_params = machine_params or {}
    events = events or []

    gens = [g for g in grid.generators if g.in_service]
    if not gens:
        return _failure("No in-service synchronous generators to swing.")

    lf = run_load_flow(grid)
    if not lf.converged:
        return _failure("Load flow did not converge: " + "; ".join(lf.messages))

    # ------------------------------------------------------------------ network
    # Branch-only Ybus on the 100 MVA base (pattern of ansi_sc._build_ybus_pu,
    # without source shunts). Loads enter as constant shunts from the LF point.
    buses = [b for b in grid.buses if b.in_service]
    index = {b.id: k for k, b in enumerate(buses)}
    vn = {b.id: b.vn_kv for b in buses}
    ybus = np.zeros((len(buses), len(buses)), dtype=complex)

    def z_pu(z_ohm: complex, bus_id: str) -> complex:
        return z_ohm * _BASE_MVA / (vn.get(bus_id, 1.0) ** 2)

    opened = {
        (sw.element_type, sw.element)
        for sw in grid.switches
        if not sw.closed and sw.element_type != "bus"
    }

    def add_branch(a: str, b: str, z_pu_: complex) -> None:
        if a not in index or b not in index or abs(z_pu_) == 0:
            return
        ya = 1.0 / z_pu_
        ia, ib = index[a], index[b]
        ybus[ia, ia] += ya
        ybus[ib, ib] += ya
        ybus[ia, ib] -= ya
        ybus[ib, ia] -= ya

    for ln in grid.lines:
        if not ln.in_service or ("line", ln.id) in opened:
            continue
        z = complex(ln.r_ohm_per_km, ln.x_ohm_per_km) * ln.length_km / max(ln.parallel, 1)
        add_branch(ln.from_bus, ln.to_bus, z_pu(z, ln.from_bus))

    for tr in grid.transformers:
        if not tr.in_service or ("transformer", tr.id) in opened:
            continue
        r = tr.vkr_percent / 100.0
        x = float(np.sqrt(max(tr.vk_percent**2 - tr.vkr_percent**2, 0.0))) / 100.0
        z = complex(r, x) * _BASE_MVA / tr.sn_mva / max(tr.parallel, 1)
        add_branch(tr.hv_bus, tr.lv_bus, z)

    for ld in grid.loads:
        if not ld.in_service or ld.bus not in index:
            continue
        res = lf.buses.get(ld.bus)
        if res is None or res.vm_pu == 0:
            continue
        va_rad = np.deg2rad(res.va_degree)
        v = complex(res.vm_pu * np.cos(va_rad), res.vm_pu * np.sin(va_rad))
        s_pu = complex(ld.p_mw, ld.q_mvar) / _BASE_MVA
        # Load absorbs S = p + jq -> shunt Y = conj(S) / |V|^2 (pu, 100 MVA).
        ybus[index[ld.bus], index[ld.bus]] += np.conj(s_pu) / (abs(v) ** 2)

    # --------------------------------------------------------------- machine data
    machine_ids = [g.id for g in gens if g.bus in index]
    gens = [g for g in gens if g.bus in index]
    if not gens:
        return _failure("No in-service synchronous generators on known buses.")

    n_gen = len(gens)
    n_bus = len(buses)
    internal_index = {g.id: n_bus + k for k, g in enumerate(gens)}
    n_total = n_bus + n_gen

    Sn = {g.id: float(g.sn_mva) for g in gens}
    H = {g.id: float(machine_params.get(g.id, {}).get("H", _DEFAULT_H)) for g in gens}
    D = {g.id: float(machine_params.get(g.id, {}).get("D", _DEFAULT_D)) for g in gens}
    xd_pu = {
        g.id: float(
            machine_params.get(g.id, {}).get(
                "xd_pu", g.xdss_pu if g.xdss_pu is not None else _DEFAULT_XD_PU
            )
        )
        for g in gens
    }
    xd_100 = {g.id: xd_pu[g.id] * _BASE_MVA / Sn[g.id] for g in gens}
    Pm = {g.id: float(g.p_mw) / _BASE_MVA for g in gens}
    M = {g.id: 2.0 * H[g.id] * Sn[g.id] / _BASE_MVA for g in gens}
    omega0 = 2.0 * np.pi * float(grid.frequency_hz)

    inf_buses = [
        eg.bus
        for eg in grid.external_grids
        if eg.in_service and eg.bus in index
    ]
    inf_e = {
        eg.bus: complex(
            eg.vm_pu * np.cos(np.deg2rad(eg.va_degree)),
            eg.vm_pu * np.sin(np.deg2rad(eg.va_degree)),
        )
        for eg in grid.external_grids
        if eg.in_service and eg.bus in index
    }
    retained = [internal_index[g.id] for g in gens] + [index[bid] for bid in inf_buses]
    retained_set = set(retained)

    def build_yfull(extra_shunts: dict[str, complex]) -> np.ndarray:
        Y = np.zeros((n_total, n_total), dtype=complex)
        Y[:n_bus, :n_bus] = ybus
        for bus_id, yval in extra_shunts.items():
            if bus_id in index:
                Y[index[bus_id], index[bus_id]] += yval
        for g in gens:
            gi = internal_index[g.id]
            bi = index[g.bus]
            ya = 1.0 / (1j * xd_100[g.id])
            Y[gi, gi] += ya
            Y[bi, bi] += ya
            Y[gi, bi] -= ya
            Y[bi, gi] -= ya
        return Y

    def kron_reduce(Y: np.ndarray) -> np.ndarray:
        elim = [k for k in range(n_total) if k not in retained_set]
        if not elim:
            return Y[np.ix_(retained, retained)]
        Yrr = Y[np.ix_(retained, retained)]
        Yrk = Y[np.ix_(retained, elim)]
        Ykr = Y[np.ix_(elim, retained)]
        Ykk = Y[np.ix_(elim, elim)]
        try:
            Ykk_inv = np.linalg.inv(Ykk)
        except np.linalg.LinAlgError:
            Ykk_inv = np.linalg.pinv(Ykk)
        return Yrr - Yrk @ Ykk_inv @ Ykr

    # ------------------------------------------------------------- initial state
    # E = V + j*xd_100*I, I = conj(S_conj / V) = S / conj(V), S = p + jq on 100 MVA.
    E0_mag: dict[str, float] = {}
    E0_ang: dict[str, float] = {}
    for g in gens:
        bi = index[g.bus]
        va_rad = np.deg2rad(float(lf.buses[g.bus].va_degree))
        V = complex(
            float(lf.buses[g.bus].vm_pu) * np.cos(va_rad),
            float(lf.buses[g.bus].vm_pu) * np.sin(va_rad),
        )
        cosphi = g.cos_phi
        q = float(g.p_mw) * float(np.tan(np.arccos(cosphi))) if cosphi else 0.0
        s_pu = complex(float(g.p_mw), q) / _BASE_MVA
        I = s_pu / np.conj(V)
        E = V + 1j * xd_100[g.id] * I
        E0_mag[g.id] = float(abs(E))
        E0_ang[g.id] = float(np.angle(E))

    # ------------------------------------------------------------------- events
    def segment_shunts(mid: float) -> dict[str, complex]:
        shunts: dict[str, float] = {}  # bus -> z_pu (last writer wins)
        for ev in events:
            ct = ev.get("clear_time_s")
            if ct is None:
                continue
            if float(ev["time_s"]) <= mid <= float(ct):
                shunts[ev["bus"]] = float(ev.get("impedance_pu", fault_impedance_pu))
        state: dict[str, tuple[bool, float]] = {}
        for ev in sorted(
            (e for e in events if e.get("clear_time_s") is None and e.get("type") == "fault"),
            key=lambda e: float(e["time_s"]),
        ):
            if float(ev["time_s"]) > mid:
                break
            state[ev["bus"]] = (bool(ev.get("on", True)), float(ev.get("impedance_pu", fault_impedance_pu)))
        for bus_id, (on, z) in state.items():
            if on:
                shunts[bus_id] = z
        return {bid: 1.0 / (1j * z) for bid, z in shunts.items() if abs(z) > 0}

    times = sorted(
        {float(ev.get("time_s", 0.0)) for ev in events}
        | {float(ev.get("clear_time_s")) for ev in events if ev.get("clear_time_s") is not None}
    )
    times = [t for t in times if 0.0 < t < t_end_s]
    bounds = [0.0] + times + [float(t_end_s)]

    segments: list[tuple[float, float, np.ndarray]] = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        if b <= a:
            continue
        mid = 0.5 * (a + b)
        Yred = kron_reduce(build_yfull(segment_shunts(mid)))
        segments.append((float(a), float(b), Yred))

    # ------------------------------------------------------------------- integrate
    delta = np.array([E0_ang[g.id] for g in gens], dtype=float)
    omega = np.zeros(n_gen, dtype=float)

    def rhs(d: np.ndarray, w: np.ndarray, Yred: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        E = np.zeros(len(retained), dtype=complex)
        for k, g in enumerate(gens):
            E[k] = E0_mag[g.id] * np.exp(1j * d[k])
        for j, bid in enumerate(inf_buses):
            E[n_gen + j] = inf_e[bid]
        I = Yred @ E
        Pe = np.array([float(np.real(E[k] * np.conj(I[k]))) for k in range(n_gen)])
        d_dot = w.copy()
        w_dot = np.array(
            [(omega0 / M[g.id]) * (Pm[g.id] - Pe[k] - D[g.id] * w[k]) for k, g in enumerate(gens)]
        )
        return d_dot, w_dot

    def rk4(d: np.ndarray, w: np.ndarray, Yred: np.ndarray, h: float) -> tuple[np.ndarray, np.ndarray]:
        k1d, k1w = rhs(d, w, Yred)
        k2d, k2w = rhs(d + 0.5 * h * k1d, w + 0.5 * h * k1w, Yred)
        k3d, k3w = rhs(d + 0.5 * h * k2d, w + 0.5 * h * k2w, Yred)
        k4d, k4w = rhs(d + h * k3d, w + h * k3w, Yred)
        return d + h * (k1d + 2.0 * k2d + 2.0 * k3d + k4d) / 6.0, w + h * (
            k1w + 2.0 * k2w + 2.0 * k3w + k4w
        ) / 6.0

    t_values = [0.0]
    delta_hist = [delta.copy()]
    omega_hist = [omega.copy()]

    t = 0.0
    for a, b, Yred in segments:
        t = a
        while t < b - 1e-12:
            h = min(dt_s, b - t)
            delta, omega = rk4(delta, omega, Yred, h)
            t += h
            t_values.append(t)
            delta_hist.append(delta.copy())
            omega_hist.append(omega.copy())

    # ------------------------------------------------------------------ outcomes
    delta_arr = np.asarray(delta_hist)
    omega_arr = np.asarray(omega_hist)
    weights = np.array([Sn[g.id] for g in gens], dtype=float)
    mean_delta = (delta_arr @ weights) / weights.sum() if weights.sum() > 0 else delta_arr.mean(axis=1)
    max_sep_deg = float(np.max(np.rad2deg(delta_arr.max(axis=1) - delta_arr.min(axis=1))))

    loss: list[str] = []
    for k, g in enumerate(gens):
        ref = 0.0 if (n_gen == 1 and inf_buses) else mean_delta
        if np.any(np.abs(delta_arr[:, k] - ref) > np.pi):
            loss.append(g.id)

    return {
        "t": [float(x) for x in t_values],
        "machines": {
            g.id: {
                "delta_deg": [float(x) for x in np.rad2deg(delta_arr[:, k])],
                "speed_deviation_pu": [float(x) for x in (omega_arr[:, k] / omega0)],
            }
            for k, g in enumerate(gens)
        },
        "stable": bool(len(loss) == 0),
        "max_delta_separation_deg": max_sep_deg,
        "loss_of_synchronism": loss,
        "messages": [],
    }
