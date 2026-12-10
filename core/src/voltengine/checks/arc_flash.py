"""IEEE 1584 incident-energy estimates at buses.

IMPORTANT: this module implements the **IEEE 1584-2002** empirical model
(closed-form equations from the 2002 edition). The active standards pack
(pack-ansi-us / pack-iec-global) declares ``arc_flash_standard: IEEE_1584_2018``
in ``pack.volt.json``; this code is **not** the 2018 revision. The 2018 model
requires electrode-configuration interrogation (VCB/VRC/HCB ...), arcing-current
variance terms and table-driven coefficients that are not implemented here.
These results are order-of-magnitude screening estimates only -- never for PPE
selection or compliance work.

Formulas (IEEE 1584-2002), incident energy E in J/cm^2:

    En = 10 ** (k1 + k2 + 1.081 * log10(I_kA) + 0.0011 * G_mm)    [J/cm^2]
    E  = En * Cf * (t / 0.2) * (610 / d) ** nF                      [J/cm^2]

En is normalized to t = 0.2 s and d = 610 mm. E is converted to cal/cm^2 with
1 cal/cm^2 = 4.184 J/cm^2.

Constants (documented from memory of the 2002 edition; the Cf factor is the
least certain -- stated explicitly so it can be removed or revised):

* k1: -0.792 open air, -0.555 box/cubicles
* k2: -0.113 grounded, 0.0 ungrounded
* Cf: 1.5 for systems <= 1 kV, 1.0 above 1 kV
* nF (distance exponent): <= 1 kV: open air 2.0 / box 1.641;
  1-5 kV: box 1.973 (open air assumed 2.0, not tabulated in 2002);
  > 5 kV: box 1.641 (open air assumed 2.0)
* Default electrode gaps G (uncertain source -- explicit parameter, table is a
  common-hearsay LV/medium-voltage starter table): 208 V -> 13 mm, 240 V -> 25
  mm, 480 V -> 25 mm, 600 V -> 32 mm, 2700 V -> 38 mm; any other voltage -> 25 mm
* Default working distances d (NFPA 70E-style, stated): <= 1 kV -> 455 mm;
  1-5 kV -> 610 mm; > 5 kV -> 910 mm

Arc duration equals the caller-supplied clearing/device operating time: there is
no TCC solver, no arcing-time calculation and no 2 s cut-off. The arc-flash
boundary is the distance where E = 1.2 cal/cm^2, solved analytically.
"""

from __future__ import annotations

import math

from voltengine.cgm.models import Bus, ShortCircuitBusResult, StudyResults, VoltGrid

_K1_OPEN_AIR = -0.792
_K1_BOX = -0.555
_K2_GROUNDED = -0.113
_K2_UNGROUNDED = 0.0

_NORMALIZED_TIME_S = 0.2
_NORMALIZED_DISTANCE_MM = 610.0
J_PER_CAL = 4.184
BOUNDARY_TARGET_CAL_CM2 = 1.2
BOUNDARY_TARGET_J_CM2 = BOUNDARY_TARGET_CAL_CM2 * J_PER_CAL

_DEFAULT_GAP_MM = {
    0.208: 13.0,
    0.240: 25.0,
    0.480: 25.0,
    0.600: 32.0,
    2.700: 38.0,
}
_FALLBACK_GAP_MM = 25.0


def _default_working_distance_mm(v_kv: float) -> float:
    """NFPA 70E-style default working distances (stated, not from 1584-2002)."""
    if v_kv <= 1.0:
        return 455.0
    if v_kv <= 5.0:
        return 610.0
    return 910.0


def _default_gap_mm(v_kv: float) -> float:
    return _DEFAULT_GAP_MM.get(round(v_kv, 3), _FALLBACK_GAP_MM)


def _calculation_factor(v_kv: float) -> float:
    """Cf: 1.5 for systems <= 1 kV, 1.0 above (2002 edition; stated)."""
    return 1.5 if v_kv <= 1.0 else 1.0


def _distance_exponent(v_kv: float, electrode_config: str) -> float:
    if v_kv <= 1.0:
        return 1.641 if electrode_config == "box" else 2.0
    if v_kv <= 5.0:
        return 1.973 if electrode_config == "box" else 2.0
    return 1.641 if electrode_config == "box" else 2.0


def arc_flash_estimate(
    v_kv: float,
    ik_ka: float,
    clearing_time_s: float,
    working_distance_mm: float | None = None,
    electrode_config: str = "box",
    grounded: bool = True,
    gap_mm: float | None = None,
) -> dict:
    """IEEE 1584-2002 incident-energy estimate at a bus.

    Parameters
    ----------
    v_kv:
        Bus nominal voltage in kV (drives Cf, nF and default gap/distance).
    ik_ka:
        Bolted 3-phase short-circuit duty in kA rms symmetrical (e.g.
        ``ShortCircuitBusResult.ikss_ka``).
    clearing_time_s:
        Device operating / clearing time in seconds (caller-supplied; no TCC
        solver is available yet). This is returned as ``arc_duration_s``.
    working_distance_mm:
        Distance from arc to worker in mm. Defaults by voltage class
        (<=1 kV: 455 mm; 1-5 kV: 610 mm; >5 kV: 910 mm).
    electrode_config:
        ``"box"`` (cubicle) or ``"open"`` (open air). Defaults ``"box"``.
    grounded:
        System grounding. Defaults True (k2 = -0.113).
    gap_mm:
        Electrode gap in mm. Defaults from a voltage-class table (source
        uncertain; see module docstring).

    Returns
    -------
    dict with ``incident_energy_cal_cm2``, ``arc_duration_s``,
    ``boundary_distance_m`` (distance where E = 1.2 cal/cm^2), ``ik_ka``,
    ``v_kv``, ``model`` (``"IEEE 1584-2002"``), ``standard`` note, and
    ``assumptions`` (list of strings).
    """
    v_kv = float(v_kv)
    ik_ka = float(ik_ka)
    clearing_time_s = float(clearing_time_s)
    if v_kv <= 0.0:
        raise ValueError("v_kv must be positive")
    if ik_ka <= 0.0:
        raise ValueError("ik_ka must be positive")
    if clearing_time_s <= 0.0:
        raise ValueError("clearing_time_s must be positive")

    electrode_config = electrode_config.strip().lower()
    if electrode_config not in ("box", "open"):
        raise ValueError("electrode_config must be 'box' or 'open'")

    k1 = _K1_BOX if electrode_config == "box" else _K1_OPEN_AIR
    k2 = _K2_GROUNDED if grounded else _K2_UNGROUNDED
    gap = _default_gap_mm(v_kv) if gap_mm is None else float(gap_mm)
    if gap <= 0.0:
        raise ValueError("gap_mm must be positive")
    d_mm = _default_working_distance_mm(v_kv) if working_distance_mm is None else float(working_distance_mm)
    if d_mm <= 0.0:
        raise ValueError("working_distance_mm must be positive")
    nf = _distance_exponent(v_kv, electrode_config)
    cf = _calculation_factor(v_kv)

    en_j_cm2 = 10.0 ** (k1 + k2 + 1.081 * math.log10(ik_ka) + 0.0011 * gap)
    e_j_cm2 = en_j_cm2 * cf * (clearing_time_s / _NORMALIZED_TIME_S) * (_NORMALIZED_DISTANCE_MM / d_mm) ** nf
    e_cal_cm2 = e_j_cm2 / J_PER_CAL

    e_at_610_j_cm2 = en_j_cm2 * cf * (clearing_time_s / _NORMALIZED_TIME_S)
    ratio = e_at_610_j_cm2 / BOUNDARY_TARGET_J_CM2
    boundary_mm = max(_NORMALIZED_DISTANCE_MM * ratio ** (1.0 / nf), 1.0)

    assumptions = [
        "IEEE 1584-2002 empirical closed-form estimate -- NOT the IEEE 1584-2018 revision",
        f"k1={k1} ({'box/cubicle' if electrode_config == 'box' else 'open air'}), k2={k2} ({'grounded' if grounded else 'ungrounded'})",
        f"Cf={cf} (1.5 <= 1 kV, 1.0 above 1 kV)",
        f"nF={nf}",
        f"electrode gap G={gap:g} mm (voltage-table default; source uncertain)",
        f"working distance d={d_mm:g} mm (NFPA 70E-style default for {'<=' if v_kv <= 1 else ''}1 kV / 1-5 kV / >5 kV classes)",
        "1 cal/cm^2 = 4.184 J/cm^2",
        "arc_duration_s equals the caller-supplied clearing time; no TCC/arcing-time calculation or 2 s cut-off",
    ]

    return {
        "incident_energy_cal_cm2": e_cal_cm2,
        "arc_duration_s": clearing_time_s,
        "boundary_distance_m": boundary_mm / 1000.0,
        "ik_ka": ik_ka,
        "v_kv": v_kv,
        "model": "IEEE 1584-2002",
        "standard": "IEEE_1584_2018 pack-declared; estimate uses the 2002 closed-form model, not the 2018 revision",
        "electrode_config": electrode_config,
        "grounded": grounded,
        "gap_mm": gap,
        "working_distance_mm": d_mm,
        "assumptions": assumptions,
    }


def arc_flash_at_buses(
    grid: VoltGrid,
    sc_result,
    clearing_times: dict[str, float] | None = None,
    default_time_s: float = 0.2,
    **kw,
) -> list[dict]:
    """IEEE 1584-2002 incident-energy estimate per bus with short-circuit duty.

    ``sc_result`` is a ``StudyResults`` object (uses ``.short_circuit``) or any
    mapping of bus id -> object with ``ikss_ka``. Rows are returned only for
    buses that have a duty entry; buses without duty are skipped entirely.
    ``clearing_times`` maps bus id -> device operating time in seconds
    (caller-supplied; no TCC solver yet); ``default_time_s`` applies elsewhere.
    Additional keyword arguments are forwarded to :func:`arc_flash_estimate`.
    """
    sc_map = getattr(sc_result, "short_circuit", None)
    if sc_map is None:
        sc_map = sc_result
    buses = {bus.id: bus for bus in grid.buses}
    rows: list[dict] = []
    for bus_id, fault in sc_map.items():
        bus = buses.get(bus_id)
        if bus is None:
            continue
        ik_ka = getattr(fault, "ikss_ka", None)
        if ik_ka is None or ik_ka <= 0.0:
            continue
        time_s = float(default_time_s)
        if clearing_times and bus_id in clearing_times:
            time_s = float(clearing_times[bus_id])
        row = arc_flash_estimate(float(bus.vn_kv), float(ik_ka), time_s, **kw)
        rows.append({"bus_id": bus_id, "bus_name": bus.name, **row})
    return rows
