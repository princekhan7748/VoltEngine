"""ANDES RMS transient stability (GENCLS classical model).

GPL ISOLATION: ANDES (https://github.com/CURENT/andes) is GPL-licensed and is
an *optional* dependency of VoltEngine (extra ``dynamics`` in pyproject.toml).
It is imported lazily inside :func:`run_andes` only; importing this module,
the rest of ``voltengine``, and the classical solver in
``voltengine.solvers.dynamics`` never require ANDES.

Model mapping (VoltGrid -> ANDES 2.0, verified empirically against
andes 2.0.0 in the repo venv):

- Buses -> ANDES ``Bus`` (integer idx 1..N, ``Vn`` = ``vn_kv``).
- Lines -> ANDES ``Line`` with ``Sn`` = system base, so r/x/b are given in
  pu on the system base: ``z_pu = z_ohm * base_mva / Vn_kv**2`` per circuit
  (``r_ohm_per_km * length_km / parallel``), ``b_pu`` from
  ``c_nf_per_km * length_km * parallel`` converted F -> S (``B = 2*pi*f*C``)
  -> pu (``B * Vn_kv**2 / base_mva``).
- Transformers -> ANDES ``Line`` with ``trans=1`` (ANDES 2.0 has no separate
  Trxf2 device; ``Line`` is its transformer branch). Impedance from
  ``vkr_percent`` / ``vk_percent`` on the transformer ``sn_mva`` base,
  converted to the system base and divided by ``parallel``. Tap is the
  nominal ratio relative to the bus voltage bases,
  ``(vn_hv/vn_lv) / (Vn_bus_hv/Vn_bus_lv)`` (1.0 when the transformer
  ratings match the bus voltages); vector-group phase shift is ignored,
  as in ``solvers/dynamics.py``.
- Synchronous generators -> ANDES ``PV`` (static setpoint: ``p0``/``q0`` in
  system-base pu, ``v0`` = ``vm_pu``; ``q0`` from ``cos_phi`` when set,
  else 0) linked by a classical ``GENCLS``. GENCLS ``M = 2*H`` with
  ``H`` default 5.0 s, ``D`` default 1.0 (both on the machine base; ANDES
  scales power-like parameters to the system base), ``xd1`` from
  ``xdss_pu`` when set else 0.25 pu (machine base). Per-generator
  ``H``/``D``/``xd1`` overrides via ``machine_params``.
- External grid -> ANDES ``Slack`` (``v0``/``a0`` from ``vm_pu``/``va_degree``).
  If no in-service external grid exists, the first generator's bus becomes
  the Slack (its ``p``/``q`` setpoints from schedule) and that machine's
  GENCLS links to the Slack device. The same linking is used for a
  generator sitting on the external-grid slack bus: experiments with
  ANDES 2.0.0 show a separate PV + Slack pair on one bus freezes the
  linked GENCLS, while linking GENCLS to the Slack device works.
  Additional external grids become static ``PV`` voltage supports.
- Loads -> ANDES ``PQ`` (``p0``/``q0`` in system-base pu, ``scaling``
  applied). Static generators -> ``PQ`` with negative load (constant-power
  injection, no inverter dynamics). Storage -> ``PQ`` (charging = load).
  VoltGrid ``Shunt`` -> ANDES ``Shunt`` (``g`` = p_pu, ``b`` = -q_pu).
  Open (``closed=False``) line/transformer switches take the element out
  of service, as in ``solvers/dynamics.py``.

Events (list of dicts):

- ``{"type": "fault", "bus": <bus id>, "t_on": 1.0, "t_off": 1.15, "z": 0.05}``
  applied with ANDES ``Fault`` (shunt reactance ``z`` pu on the system
  base at the bus between ``t_on`` and ``t_off``; ``t_off`` omitted = fault
  stays on). ``time_s``/``clear_time_s``/``impedance_pu`` are accepted as
  aliases.
- ``{"type": "trip", "element": "line"|"transformer", "id": <id>, "t": 2.0}``
  applied with ANDES ``Toggle`` on the corresponding ``Line`` device.

TDS is run with ANDES's own stability ``criteria`` disabled
(``TDS.config.criteria = 0``) and fixed step ``dt``: the separation and the
``stable`` verdict are computed here from the full series (experiments on
ANDES 2.0.0: unstable cases integrate to ``tf`` with rotor-angle separation
growing far past 180 deg, rather than stopping at the criteria limit).
If ANDES nevertheless busts (step reduced to zero, e.g. a near-bolted
fault), the partial series stored up to the bust is returned with
``converged=False`` and ``stable=False``.

Returns a plain dict (same spirit as ``solvers/dynamics.py``):
``{"converged", "pflow_converged", "tds_converged", "t", "gen_angle_deg",
"gen_speed_pu", "bus_vm_pu", "max_angle_separation_deg", "stable",
"loss_of_synchronism", "messages", "solver"}``.
``gen_speed_pu`` is the ANDES GENCLS ``omega`` state (absolute pu of rated
frequency, ~1.0 at synchronism). Series are downsampled to at most 2000
points. ``max_angle_separation_deg`` is, for >= 2 machines, the maximum over
time of (max delta - min delta); for a single machine, the maximum absolute
deviation of delta from its initial value. ``stable`` is
``tds completed and separation < 180 deg``.
"""

from __future__ import annotations

import math

import numpy as np

from voltengine.cgm.models import VoltGrid

_DEFAULT_H = 5.0
_DEFAULT_D = 1.0
_DEFAULT_XD1 = 0.25
_MAX_POINTS = 2000


def _empty_result(messages: list[str], *, pflow_converged: bool = False) -> dict:
    return {
        "converged": False,
        "pflow_converged": bool(pflow_converged),
        "tds_converged": False,
        "t": [],
        "gen_angle_deg": {},
        "gen_speed_pu": {},
        "bus_vm_pu": {},
        "max_angle_separation_deg": 0.0,
        "stable": False,
        "loss_of_synchronism": [],
        "messages": list(messages),
        "solver": "andes",
    }


def _gen_q_mvar(p_mw: float, cos_phi: float | None) -> float:
    if cos_phi:
        return float(p_mw) * float(math.tan(math.acos(float(cos_phi))))
    return 0.0


def _downsample_indices(n: int, limit: int = _MAX_POINTS) -> np.ndarray:
    if n <= limit:
        return np.arange(n)
    stride = int(math.ceil(n / limit))
    idx = np.arange(0, n, stride)
    if idx[-1] != n - 1:
        idx = np.append(idx, n - 1)
    return idx


def run_andes(
    grid: VoltGrid,
    events: list[dict] | None = None,
    *,
    tf: float = 10.0,
    dt: float = 0.01,
    base_mva: float = 100.0,
    machine_params: dict | None = None,
) -> dict:
    """ANDES RMS transient stability for a VoltGrid.

    See the module docstring for the model mapping, event format and the
    returned dict shape. Raises RuntimeError (with an install hint) when
    ANDES is not installed, and ValueError for malformed events.
    """
    try:
        import andes
    except ImportError as exc:
        raise RuntimeError(
            "ANDES is required for run_andes but is not installed. "
            "Install it with: pip install 'voltengine[dynamics]' "
            "(or: pip install 'andes>=2.0,<3.0'). The classical solver in "
            "voltengine.solvers.dynamics needs no ANDES."
        ) from exc

    if tf <= 0 or dt <= 0 or base_mva <= 0:
        raise ValueError("tf, dt and base_mva must be positive")
    events = list(events or [])
    machine_params = machine_params or {}
    freq = float(grid.frequency_hz)

    buses = [b for b in grid.buses if b.in_service]
    if not buses:
        return _empty_result(["No in-service buses."])
    bus_by_id = {b.id: b for b in buses}
    bus_idx = {b.id: k + 1 for k, b in enumerate(buses)}

    gens = [g for g in grid.generators if g.in_service and g.bus in bus_idx]
    if not gens:
        return _empty_result(["No in-service synchronous generators."])

    opened = {
        (sw.element_type, sw.element)
        for sw in grid.switches
        if not sw.closed and sw.element_type != "bus"
    }

    ext_grid = next(
        (eg for eg in grid.external_grids if eg.in_service and eg.bus in bus_idx), None
    )
    slack_linked_gen_id: str | None = None
    if ext_grid is not None:
        slack_bus_id = ext_grid.bus
        slack_v0 = float(ext_grid.vm_pu)
        slack_a0 = math.radians(float(ext_grid.va_degree))
        slack_p0_pu = 0.0
        slack_q0_pu = 0.0
        on_slack = next((g for g in gens if g.bus == slack_bus_id), None)
        if on_slack is not None:
            slack_linked_gen_id = on_slack.id
            slack_p0_pu = float(on_slack.p_mw) / base_mva
            slack_q0_pu = _gen_q_mvar(on_slack.p_mw, on_slack.cos_phi) / base_mva
    else:
        first = gens[0]
        slack_bus_id = first.bus
        slack_v0 = float(first.vm_pu)
        slack_a0 = 0.0
        slack_p0_pu = float(first.p_mw) / base_mva
        slack_q0_pu = _gen_q_mvar(first.p_mw, first.cos_phi) / base_mva
        slack_linked_gen_id = first.id

    ss = andes.System(
        config={"mva": float(base_mva), "freq": freq}, no_output=True
    )

    for bus in buses:
        is_slack_bus = bus.id == slack_bus_id
        ss.add(
            "Bus",
            idx=bus_idx[bus.id],
            name=bus.name or bus.id,
            Vn=float(bus.vn_kv),
            v0=slack_v0 if is_slack_bus else 1.0,
            a0=slack_a0 if is_slack_bus else 0.0,
            vmax=1.5,
            vmin=0.5,
        )

    ss.add(
        "Slack",
        idx="Slack_1",
        bus=bus_idx[slack_bus_id],
        Sn=float(base_mva),
        Vn=float(bus_by_id[slack_bus_id].vn_kv),
        v0=slack_v0,
        a0=slack_a0,
        p0=slack_p0_pu,
        q0=slack_q0_pu,
    )
    for eg in grid.external_grids:
        if not eg.in_service or eg.bus not in bus_idx or eg is ext_grid:
            continue
        ss.add(
            "PV",
            idx=f"{eg.id}__pv",
            bus=bus_idx[eg.bus],
            Sn=float(base_mva),
            Vn=float(bus_by_id[eg.bus].vn_kv),
            p0=0.0,
            q0=0.0,
            v0=float(eg.vm_pu),
            vmax=1.5,
            vmin=0.5,
        )

    gencls_idx_by_gen: dict[str, str] = {}
    for g in gens:
        bus = bus_by_id[g.bus]
        mp = machine_params.get(g.id, {}) or {}
        h_s = float(mp.get("H", _DEFAULT_H))
        d_coeff = float(mp.get("D", _DEFAULT_D))
        xd_default = float(g.xdss_pu) if g.xdss_pu is not None else _DEFAULT_XD1
        xd1 = float(mp.get("xd1", mp.get("xd_pu", xd_default)))
        if g.id == slack_linked_gen_id:
            gen_ref = "Slack_1"
        else:
            gen_ref = f"{g.id}__pv"
            ss.add(
                "PV",
                idx=gen_ref,
                bus=bus_idx[g.bus],
                Sn=float(g.sn_mva),
                Vn=float(bus.vn_kv),
                p0=float(g.p_mw) / base_mva,
                q0=_gen_q_mvar(g.p_mw, g.cos_phi) / base_mva,
                v0=float(g.vm_pu),
                vmax=1.5,
                vmin=0.5,
            )
        gencls_idx = f"{g.id}__gencls"
        ss.add(
            "GENCLS",
            idx=gencls_idx,
            bus=bus_idx[g.bus],
            gen=gen_ref,
            Sn=float(g.sn_mva),
            Vn=float(bus.vn_kv),
            fn=freq,
            D=d_coeff,
            M=2.0 * h_s,
            xd1=xd1,
        )
        gencls_idx_by_gen[g.id] = gencls_idx

    for ld in grid.loads:
        if not ld.in_service or ld.bus not in bus_idx:
            continue
        scale = float(ld.scaling or 1.0)
        ss.add(
            "PQ",
            idx=ld.id,
            bus=bus_idx[ld.bus],
            Vn=float(bus_by_id[ld.bus].vn_kv),
            p0=float(ld.p_mw) * scale / base_mva,
            q0=float(ld.q_mvar) * scale / base_mva,
            vmax=1.5,
            vmin=0.5,
        )

    for sg in grid.static_generators:
        if not sg.in_service or sg.bus not in bus_idx:
            continue
        scale = float(sg.scaling or 1.0)
        ss.add(
            "PQ",
            idx=f"{sg.id}__pq",
            bus=bus_idx[sg.bus],
            Vn=float(bus_by_id[sg.bus].vn_kv),
            p0=-float(sg.p_mw) * scale / base_mva,
            q0=-float(sg.q_mvar) * scale / base_mva,
            vmax=1.5,
            vmin=0.5,
        )

    for st in grid.storages:
        if not st.in_service or st.bus not in bus_idx:
            continue
        ss.add(
            "PQ",
            idx=f"{st.id}__pq",
            bus=bus_idx[st.bus],
            Vn=float(bus_by_id[st.bus].vn_kv),
            p0=float(st.p_mw) / base_mva,
            q0=0.0,
            vmax=1.5,
            vmin=0.5,
        )

    for sh in grid.shunts:
        if not sh.in_service or sh.bus not in bus_idx:
            continue
        ss.add(
            "Shunt",
            idx=sh.id,
            bus=bus_idx[sh.bus],
            Sn=float(base_mva),
            Vn=float(bus_by_id[sh.bus].vn_kv),
            g=float(sh.p_mw) / base_mva,
            b=-float(sh.q_mvar) / base_mva,
        )

    branch_idx_by_grid_id: dict[str, str] = {}
    for ln in grid.lines:
        if (
            not ln.in_service
            or ("line", ln.id) in opened
            or ln.from_bus not in bus_idx
            or ln.to_bus not in bus_idx
        ):
            continue
        vn_from = float(bus_by_id[ln.from_bus].vn_kv)
        z_base = vn_from**2 / base_mva
        parallel = max(int(ln.parallel), 1)
        r_pu = float(ln.r_ohm_per_km) * float(ln.length_km) / parallel / z_base
        x_pu = float(ln.x_ohm_per_km) * float(ln.length_km) / parallel / z_base
        c_farad = (
            float(ln.c_nf_per_km) * 1e-9 * float(ln.length_km) * parallel
        )
        b_pu = 2.0 * math.pi * freq * c_farad * z_base
        ss.add(
            "Line",
            idx=ln.id,
            bus1=bus_idx[ln.from_bus],
            bus2=bus_idx[ln.to_bus],
            Sn=float(base_mva),
            Vn1=vn_from,
            Vn2=float(bus_by_id[ln.to_bus].vn_kv),
            fn=freq,
            r=r_pu,
            x=max(x_pu, 1e-8),
            b=b_pu,
            g=0.0,
            trans=0,
            tap=1.0,
        )
        branch_idx_by_grid_id[ln.id] = ln.id

    for tr in grid.transformers:
        if (
            not tr.in_service
            or ("transformer", tr.id) in opened
            or tr.hv_bus not in bus_idx
            or tr.lv_bus not in bus_idx
        ):
            continue
        parallel = max(int(tr.parallel), 1)
        r_own = float(tr.vkr_percent) / 100.0
        x_own = (
            math.sqrt(max(float(tr.vk_percent) ** 2 - float(tr.vkr_percent) ** 2, 0.0))
            / 100.0
        )
        scale = (base_mva / float(tr.sn_mva)) / parallel
        hv_bus = bus_by_id[tr.hv_bus]
        lv_bus = bus_by_id[tr.lv_bus]
        tap = (float(tr.vn_hv_kv) / float(tr.vn_lv_kv)) / (
            float(hv_bus.vn_kv) / float(lv_bus.vn_kv)
        )
        ss.add(
            "Line",
            idx=tr.id,
            bus1=bus_idx[tr.hv_bus],
            bus2=bus_idx[tr.lv_bus],
            Sn=float(base_mva),
            Vn1=float(hv_bus.vn_kv),
            Vn2=float(lv_bus.vn_kv),
            fn=freq,
            r=r_own * scale,
            x=max(x_own * scale, 1e-8),
            b=0.0,
            g=0.0,
            trans=1,
            tap=tap,
            phi=0.0,
        )
        branch_idx_by_grid_id[tr.id] = tr.id

    n_fault = 0
    n_toggle = 0
    for ev in events:
        if not isinstance(ev, dict):
            raise ValueError(f"event must be a dict, got {type(ev).__name__}")
        etype = str(ev.get("type", "")).lower()
        if etype == "fault":
            bus_id = ev.get("bus")
            if bus_id not in bus_idx:
                raise ValueError(f"fault event references unknown bus {bus_id!r}")
            t_on = ev.get("t_on", ev.get("time_s", ev.get("t")))
            if t_on is None:
                raise ValueError("fault event requires t_on")
            t_on = float(t_on)
            t_off = ev.get("t_off", ev.get("clear_time_s", ev.get("tc")))
            z_fault = float(ev.get("z", ev.get("impedance_pu", ev.get("xf", 0.05))))
            if z_fault <= 0:
                raise ValueError("fault impedance z must be positive")
            kwargs: dict = {}
            if t_off is not None:
                t_off = float(t_off)
                if t_off <= t_on:
                    raise ValueError("fault t_off must be after t_on")
                kwargs["tc"] = t_off
            ss.add(
                "Fault",
                idx=f"Fault_{n_fault}",
                bus=bus_idx[bus_id],
                tf=t_on,
                xf=z_fault,
                rf=0.0,
                **kwargs,
            )
            n_fault += 1
        elif etype == "trip":
            element = str(ev.get("element", "")).lower()
            if element not in ("line", "transformer"):
                raise ValueError(
                    f"trip event element must be 'line' or 'transformer', got {element!r}"
                )
            eid = ev.get("id", ev.get("element_id"))
            if eid not in branch_idx_by_grid_id:
                raise ValueError(f"trip event references unknown {element} id {eid!r}")
            t_trip = ev.get("t", ev.get("time_s"))
            if t_trip is None:
                raise ValueError("trip event requires t")
            ss.add(
                "Toggle",
                idx=f"Toggle_{n_toggle}",
                model="Line",
                dev=branch_idx_by_grid_id[eid],
                t=float(t_trip),
            )
            n_toggle += 1
        else:
            raise ValueError(
                f"unsupported event type {etype!r}; use 'fault' or 'trip'"
            )

    if not ss.setup():
        return _empty_result(["ANDES system setup failed."])

    pflow_ok = bool(ss.PFlow.run())
    if not pflow_ok:
        return _empty_result(["ANDES power flow did not converge."])

    ss.TDS.config.tf = float(tf)
    ss.TDS.config.tstep = float(dt)
    ss.TDS.config.fixt = 1
    ss.TDS.config.shrinkt = 1
    ss.TDS.config.criteria = 0
    ss.TDS.config.no_tqdm = 1

    messages: list[str] = []
    tds_ok = False
    try:
        tds_ok = bool(ss.TDS.run())
    except Exception as exc:
        messages.append(f"ANDES TDS raised {type(exc).__name__}: {exc}")
        tds_ok = False
    if not tds_ok:
        err = str(getattr(ss.TDS, "err_msg", "") or "").strip()
        msg = "ANDES TDS did not complete."
        if err:
            msg = f"{msg} {err}"
        messages.append(msg)

    t_arr, gen_angle, gen_speed, bus_vm = _extract_series(ss, gencls_idx_by_gen, bus_idx)
    separation = _separation_deg(gen_angle)
    loss: list[str] = []
    if len(gen_angle) == 1:
        for gid, series in gen_angle.items():
            arr = np.asarray(series, dtype=float)
            if arr.size and float(np.max(np.abs(arr - arr[0]))) > 180.0:
                loss.append(gid)
    elif len(gen_angle) >= 2:
        stacked = np.vstack(
            [np.asarray(s, dtype=float) for s in gen_angle.values()]
        )
        mean_delta = stacked.mean(axis=0)
        for k, gid in enumerate(gen_angle):
            if float(np.max(np.abs(stacked[k] - mean_delta))) > 180.0:
                loss.append(gid)

    keep = _downsample_indices(len(t_arr))
    result = {
        "converged": bool(pflow_ok and tds_ok),
        "pflow_converged": True,
        "tds_converged": bool(tds_ok),
        "t": [float(x) for x in t_arr[keep]],
        "gen_angle_deg": {
            gid: [float(x) for x in np.asarray(series)[keep]]
            for gid, series in gen_angle.items()
        },
        "gen_speed_pu": {
            gid: [float(x) for x in np.asarray(series)[keep]]
            for gid, series in gen_speed.items()
        },
        "bus_vm_pu": {
            bid: [float(x) for x in np.asarray(series)[keep]]
            for bid, series in bus_vm.items()
        },
        "max_angle_separation_deg": float(separation),
        "stable": bool(tds_ok and separation < 180.0),
        "loss_of_synchronism": loss,
        "messages": messages,
        "solver": f"andes-{getattr(andes, '__version__', 'unknown')}",
    }
    return result


def _extract_series(ss, gencls_idx_by_gen: dict[str, str], bus_idx: dict[str, int]):
    t_arr = np.asarray(ss.dae.ts.t, dtype=float).ravel()
    n = len(t_arr)
    gen_angle: dict[str, np.ndarray] = {gid: np.zeros(n) for gid in gencls_idx_by_gen}
    gen_speed: dict[str, np.ndarray] = {gid: np.zeros(n) for gid in gencls_idx_by_gen}
    bus_vm: dict[str, np.ndarray] = {bid: np.zeros(n) for bid in bus_idx}
    if n == 0:
        return t_arr, gen_angle, gen_speed, bus_vm

    xs = np.asarray(ss.dae.ts.x, dtype=float)
    ys = np.asarray(ss.dae.ts.y, dtype=float)
    inv_gencls = {v: k for k, v in gencls_idx_by_gen.items()}
    try:
        gencls_ids = [str(x) for x in ss.GENCLS.idx.v]
        delta_addr = np.asarray(ss.GENCLS.delta.a).ravel()
        omega_addr = np.asarray(ss.GENCLS.omega.a).ravel()
    except Exception:
        gencls_ids, delta_addr, omega_addr = [], np.array([]), np.array([])
    if xs.ndim == 2 and xs.shape[0] == n:
        for k, andes_idx in enumerate(gencls_ids):
            gid = inv_gencls.get(andes_idx)
            if gid is None or k >= len(delta_addr):
                continue
            a_delta = int(delta_addr[k])
            a_omega = int(omega_addr[k]) if k < len(omega_addr) else -1
            if 0 <= a_delta < xs.shape[1]:
                gen_angle[gid] = xs[:, a_delta]
            if 0 <= a_omega < xs.shape[1]:
                gen_speed[gid] = xs[:, a_omega]

    inv_bus = {v: k for k, v in bus_idx.items()}
    try:
        bus_ids_andes = [int(x) for x in ss.Bus.idx.v]
        bus_v_addr = np.asarray(ss.Bus.v.a).ravel()
    except Exception:
        bus_ids_andes, bus_v_addr = [], np.array([])
    if ys.ndim == 2 and ys.shape[0] == n:
        for k, andes_bus_idx in enumerate(bus_ids_andes):
            bid = inv_bus.get(andes_bus_idx)
            if bid is None or k >= len(bus_v_addr):
                continue
            addr = int(bus_v_addr[k])
            if 0 <= addr < ys.shape[1]:
                bus_vm[bid] = ys[:, addr]

    gen_angle_deg = {gid: np.rad2deg(values) for gid, values in gen_angle.items()}
    return t_arr, gen_angle_deg, gen_speed, bus_vm


def _separation_deg(gen_angle_deg: dict[str, np.ndarray]) -> float:
    if not gen_angle_deg:
        return 0.0
    series = [np.asarray(s, dtype=float) for s in gen_angle_deg.values() if len(s)]
    if not series:
        return 0.0
    if len(series) == 1:
        return float(np.max(np.abs(series[0] - series[0][0]))) if len(series[0]) else 0.0
    stacked = np.vstack(series)
    return float(np.max(stacked.max(axis=0) - stacked.min(axis=0)))
