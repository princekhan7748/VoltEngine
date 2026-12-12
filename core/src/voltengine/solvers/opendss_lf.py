"""Optional OpenDSS-backed 3-phase unbalanced load flow (D2).

Conventions and limitations (verified empirically against pandapower on a
Dyn11 test case, LV vm within 0.02%):

- Per-unit voltages are computed from each bus's own ``vn_kv``
  (LN base = vn/sqrt(3)); OpenDSS's ``calcVoltageBases`` propagation is
  not relied upon (it silently kept a 12.47 kV default base in tests).
- The slack is a ``Vsource`` at the first in-service external-grid bus
  (else a slack generator's bus, else the first bus), with the external
  grid's ``vm_pu``/``va_degree``. Synchronous generators are constant-PQ
  (model 1); their voltage setpoints are not regulated in this
  unbalanced LF.
- Transformer phase shift comes from the winding connections implied by
  ``vector_group`` (first letter = HV side, following ``d``/``y`` = LV
  side); this OpenDSS backend has no per-winding angle property, so
  shifts other than the connection-implied ones (0 / ±30°) are not
  represented, and delta-wye angles follow OpenDSS sign convention
  (LV lags 30° for Dyn) which is opposite to the pandapower reporting
  convention. Voltage magnitudes are directly comparable.
- Zero-sequence line data falls back to R0=3·R1, X0=3·X1, C0=C1 when the
  grid line has no zero-sequence fields.
- Line capacitance uses OpenDSS microfarads (converted from nF/km);
  transformer reactance ``X1`` is percent (this backend: ``%Rs`` + ``X1``).
"""

from __future__ import annotations

import math

_PHASE_NODE = {"A": 1, "B": 2, "C": 3}


def _dss():
    try:
        import opendssdirect as dss  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "opendssdirect is not installed. Install with: pip install 'voltengine[opendss]'"
        ) from exc
    return dss


def _conn_pair(vector_group: str) -> tuple[str, str]:
    vg = (vector_group or "Dyn11").strip()
    hv = "delta" if vg[:1].upper() == "D" else "wye"
    rest = vg[1:].lower()
    lv = "delta" if rest.startswith("d") else "wye"
    return hv, lv


def run_opendss_load_flow(grid, *, phases: str = "ABC") -> dict:
    dss = _dss()
    phases = "".join(c for c in phases.upper() if c in _PHASE_NODE) or "ABC"
    suffix = "." + ".".join(str(_PHASE_NODE[c]) for c in phases)

    bus_by_id = {b.id: b for b in grid.buses}
    ext_by_bus = {e.bus: e for e in grid.external_grids if e.in_service}
    slack_bus_id = next(iter(ext_by_bus), None)
    if slack_bus_id is None:
        slack_gen = next((g for g in grid.generators if g.slack and g.in_service), None)
        slack_bus_id = slack_gen.bus if slack_gen else grid.buses[0].id
    slack_bus = bus_by_id[slack_bus_id]
    ext = ext_by_bus.get(slack_bus_id)
    slack_pu = float(ext.vm_pu) if ext else 1.0
    slack_ang = float(ext.va_degree) if ext else 0.0

    dss.Text.Command("clear")
    dss.Text.Command(
        f"new circuit.voltengine bus1={slack_bus_id} basekv={slack_bus.vn_kv}"
    )
    dss.Text.Command(
        f"new Vsource.ve_src bus1={slack_bus_id}{suffix} pu={slack_pu} "
        f"basekv={slack_bus.vn_kv} angle={slack_ang}"
    )

    for ln in grid.lines:
        par = max(int(ln.parallel or 1), 1)
        r0 = ln.r0_ohm_per_km if ln.r0_ohm_per_km is not None else 3 * ln.r_ohm_per_km
        x0 = ln.x0_ohm_per_km if ln.x0_ohm_per_km is not None else 3 * ln.x_ohm_per_km
        c0 = ln.c0_nf_per_km if ln.c0_nf_per_km is not None else ln.c_nf_per_km
        dss.Text.Command(
            f"new line.{ln.id} bus1={ln.from_bus}{suffix} bus2={ln.to_bus}{suffix} "
            f"r1={ln.r_ohm_per_km / par} x1={ln.x_ohm_per_km / par} "
            f"c1={ln.c_nf_per_km * par / 1000.0} "
            f"r0={r0 / par} x0={x0 / par} c0={c0 * par / 1000.0} "
            f"length={ln.length_km} units=km"
        )

    for tr in grid.transformers:
        par = max(int(tr.parallel or 1), 1)
        hv_conn, lv_conn = _conn_pair(tr.vector_group)
        x1 = math.sqrt(max(float(tr.vk_percent) ** 2 - float(tr.vkr_percent) ** 2, 0.0))
        tap_hv, tap_lv = 1.0, 1.0
        step = int(tr.tap_pos or 0) * float(tr.tap_step_percent or 0.0) / 100.0
        if (tr.tap_side or "hv") == "lv":
            tap_lv = 1.0 + step
        else:
            tap_hv = 1.0 + step
        dss.Text.Command(
            f"new transformer.{tr.id} buses=[{tr.hv_bus}{suffix},{tr.lv_bus}{suffix}] "
            f"conns=[{hv_conn},{lv_conn}] kvs=[{tr.vn_hv_kv},{tr.vn_lv_kv}] "
            f"kvas=[{tr.sn_mva * 1000 * par},{tr.sn_mva * 1000 * par}] "
            f"%Rs={tr.vkr_percent / par} X1={x1 / par} taps=[{tap_hv},{tap_lv}]"
        )

    for ld in grid.loads:
        if not ld.in_service:
            continue
        scaling = float(ld.scaling or 1.0)
        dss.Text.Command(
            f"new load.{ld.id} bus1={ld.bus}{suffix} phases={len(phases)} "
            f"kv={bus_by_id[ld.bus].vn_kv} kw={ld.p_mw * scaling * 1000.0} "
            f"kvar={ld.q_mvar * scaling * 1000.0} model=1"
        )

    for gen in grid.generators:
        if not gen.in_service or gen.bus == slack_bus_id:
            continue
        kv = gen.vn_kv or bus_by_id[gen.bus].vn_kv
        dss.Text.Command(
            f"new generator.{gen.id} bus1={gen.bus}{suffix} phases={len(phases)} "
            f"kv={kv} kw={gen.p_mw * 1000.0} kvar=0 model=1"
        )
    for sg in grid.static_generators:
        if not sg.in_service:
            continue
        scaling = float(sg.scaling or 1.0)
        dss.Text.Command(
            f"new generator.{sg.id} bus1={sg.bus}{suffix} phases={len(phases)} "
            f"kv={bus_by_id[sg.bus].vn_kv} kw={sg.p_mw * scaling * 1000.0} "
            f"kvar={sg.q_mvar * scaling * 1000.0} model=1"
        )
    for st in grid.storages:
        if not st.in_service:
            continue
        # OpenDSS Generator with negative kw acts as a load (charging).
        dss.Text.Command(
            f"new generator.{st.id} bus1={st.bus}{suffix} phases={len(phases)} "
            f"kv={bus_by_id[st.bus].vn_kv} kw={-st.p_mw * 1000.0} kvar=0 model=1"
        )

    for sh in grid.shunts:
        if not sh.in_service:
            continue
        q = sh.q_mvar * 1000.0  # >0 absorbs (reactor), <0 supplies (capacitor)
        if q > 0:
            dss.Text.Command(
                f"new reactor.{sh.id} bus1={sh.bus}{suffix} phases={len(phases)} kvar={abs(q)}"
            )
        elif q < 0:
            dss.Text.Command(
                f"new capacitor.{sh.id} bus1={sh.bus}{suffix} phases={len(phases)} kvar={abs(q)}"
            )

    dss.Text.Command("calcVoltageBases")
    dss.Text.Command("solve")
    converged = bool(dss.Solution.Converged())

    bus_voltages: dict[str, dict] = {}
    for bus in grid.buses:
        dss.Circuit.SetActiveBus(bus.id)
        vals = dss.Bus.VMagAngle()
        vm: dict[str, float] = {}
        va: dict[str, float] = {}
        vln: dict[str, float] = {}
        ln_base_v = float(bus.vn_kv) * 1000.0 / math.sqrt(3.0)
        for i, ph in enumerate(phases):
            mag = float(vals[2 * i]) if 2 * i < len(vals) else 0.0
            ang = float(vals[2 * i + 1]) if 2 * i + 1 < len(vals) else 0.0
            vln[ph] = mag
            vm[ph] = mag / ln_base_v if ln_base_v > 0 else 0.0
            va[ph] = ang
        bus_voltages[bus.id] = {"vm_pu": vm, "va_degree": va, "vln_mag": vln}

    element_powers: dict[str, dict[str, float]] = {}
    for kind, elements in (("Line", grid.lines), ("Transformer", grid.transformers)):
        for element in elements:
            if not element.in_service:
                continue
            try:
                dss.Circuit.SetActiveElement(f"{kind}.{element.id}")
                powers = dss.CktElement.Powers()
                kw = sum(float(powers[i]) for i in range(0, min(6, len(powers)), 2))
                kvar = sum(float(powers[i]) for i in range(1, min(6, len(powers)), 2))
                element_powers[element.id] = {"p_kw": kw, "q_kvar": kvar}
            except Exception:
                continue

    try:
        losses = dss.Circuit.Losses()
        losses_kw = float(losses[0]) / 1000.0 if losses else 0.0
    except Exception:
        losses_kw = 0.0
    try:
        iterations = int(dss.Solution.Iterations())
    except Exception:
        iterations = 0

    return {
        "converged": converged,
        "bus_voltages": bus_voltages,
        "element_powers": element_powers,
        "losses_kw": losses_kw,
        "iterations": iterations,
        "messages": [],
        "slack_bus": slack_bus_id,
        "solver": "OpenDSS (opendssdirect)",
    }
