"""Motor starting voltage dip estimate (simplified voltage divider).

This module provides a conservative estimate of the voltage dip at a bus
when a motor starts direct-on-line (DOL). The method uses a Thevenin
equivalent of the upstream network and a locked-rotor motor impedance.

Approximations (documented explicitly):
- Prefault source voltage is nominal (1.0 p.u. phase-to-ground).
- Upstream network reduced to a single Thevenin impedance Zth = Rth + jXth
  derived from the bus three-phase short-circuit level and an assumed X/R.
- Motor starting current = start_multiple * rated current (locked-rotor).
- Motor power factor during start = start_pf (locked-rotor pf, typically 0.2-0.3).
- No load-flow prefault voltage, no load contribution, no transformer tap
  adjustment, no motor acceleration/deceleration dynamics, no voltage
  recovery. Three-phase balanced only.
- Result is the steady-state voltage during locked-rotor (worst-case dip).

Use for screening and order-of-magnitude estimates only.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from voltengine.cgm.models import StudyResults, VoltGrid


def motor_starting_dip(
    grid_or_none: "VoltGrid | None",
    ik_ka_at_bus: float,
    vn_kv: float,
    motor_kva: float,
    start_multiple: float = 6.0,
    start_pf: float = 0.3,
    source_xr: float = 7.0,
    running_kva_pf: tuple[float, float] | None = None,
) -> dict:
    """Voltage dip during motor DOL start at a single bus.

    Parameters
    ----------
    grid_or_none:
        Optional VoltGrid (unused in calculation, kept for API symmetry with
        ``motor_starting_at_bus``). Pass ``None`` if only the Thevenin data
        is available.
    ik_ka_at_bus:
        Three-phase symmetrical short-circuit current at the bus in kA rms.
    vn_kv:
        Bus nominal voltage in kV (line-to-line).
    motor_kva:
        Motor rated apparent power in kVA.
    start_multiple:
        Locked-rotor current multiple (I_start / I_rated). Default 6.0.
    start_pf:
        Locked-rotor power factor (cos phi). Default 0.3.
    source_xr:
        Assumed X/R ratio of the upstream Thevenin equivalent. Default 7.0.
    running_kva_pf:
        Optional (kVA, pf) of the motor running load. If provided, the
        pre-start load current is subtracted from the source current for a
        slightly more realistic dip (not implemented in this version;
        reserved for future extension).

    Returns
    -------
    dict with keys:
        - "voltage_during_start_pu": phase-to-ground voltage during start (p.u.)
        - "dip_percent": voltage dip as percent of nominal (0-100)
        - "motor_start_current_a": locked-rotor current in A rms
        - "source_sk_mva": three-phase short-circuit MVA at bus
        - "assumptions": list of assumption strings
    """
    if ik_ka_at_bus <= 0.0:
        raise ValueError("ik_ka_at_bus must be positive")
    if vn_kv <= 0.0:
        raise ValueError("vn_kv must be positive")
    if motor_kva <= 0.0:
        raise ValueError("motor_kva must be positive")
    if start_multiple <= 1.0:
        raise ValueError("start_multiple must be > 1")
    if not (0.0 < start_pf <= 1.0):
        raise ValueError("start_pf must be in (0, 1]")
    if source_xr <= 0.0:
        raise ValueError("source_xr must be positive")

    sk_mva = math.sqrt(3.0) * vn_kv * ik_ka_at_bus

    zth_mag_ohm = (vn_kv * 1e3) ** 2 / (sk_mva * 1e6)
    theta = math.atan(source_xr)
    rth = zth_mag_ohm * math.cos(theta)
    xth = zth_mag_ohm * math.sin(theta)
    zth = complex(rth, xth)

    i_rated_a = motor_kva * 1e3 / (math.sqrt(3.0) * vn_kv * 1e3)
    i_start_a = start_multiple * i_rated_a

    zm_mag_ohm = (vn_kv * 1e3) / (math.sqrt(3.0) * i_start_a)
    phi = math.acos(start_pf)
    zm = complex(zm_mag_ohm * math.cos(phi), zm_mag_ohm * math.sin(phi))

    v_motor_pu = abs(zm / (zth + zm))

    dip_percent = (1.0 - v_motor_pu) * 100.0

    assumptions = [
        f"Prefault source voltage = 1.0 p.u. (nominal phase-to-ground)",
        f"Upstream Thevenin Z from Ik''={ik_ka_at_bus:.3f} kA, X/R={source_xr}",
        f"Motor locked-rotor: I_start = {start_multiple} x I_rated, pf = {start_pf}",
        f"Voltage divider: V = |Zm / (Zth + Zm)| (no load, no dynamics)",
        "Three-phase balanced, steady-state locked-rotor only",
    ]

    return {
        "voltage_during_start_pu": float(v_motor_pu),
        "dip_percent": float(dip_percent),
        "motor_start_current_a": float(i_start_a),
        "source_sk_mva": float(sk_mva),
        "assumptions": assumptions,
    }


def motor_starting_at_bus(
    grid: "VoltGrid",
    sc_result: "StudyResults",
    bus_id: str,
    motor_kva: float,
    **kw,
) -> dict:
    """Motor starting dip using short-circuit result for Thevenin data.

    Parameters
    ----------
    grid:
        VoltGrid (used to look up bus nominal voltage).
    sc_result:
        StudyResults from a short-circuit calculation (ANSI or IEC) containing
        ``short_circuit[bus_id].ikss_ka``.
    bus_id:
        Bus where the motor is connected.
    motor_kva:
        Motor rated apparent power in kVA.
    **kw:
        Forwarded to :func:`motor_starting_dip` (start_multiple, start_pf,
        source_xr, running_kva_pf).

    Returns
    -------
    Same dict as :func:`motor_starting_dip`.

    Raises
    ------
    ValueError
        If bus_id not found in grid or short-circuit result.
    """
    buses = {bus.id: bus for bus in grid.buses}
    if bus_id not in buses:
        raise ValueError(f"Bus {bus_id!r} not found in grid")
    bus = buses[bus_id]

    sc_map = getattr(sc_result, "short_circuit", None)
    if sc_map is None:
        sc_map = sc_result
    if bus_id not in sc_map:
        raise ValueError(f"Bus {bus_id!r} not found in short-circuit result")
    fault = sc_map[bus_id]
    ik_ka = getattr(fault, "ikss_ka", None)
    if ik_ka is None or not (ik_ka > 0.0):
        raise ValueError(f"Bus {bus_id!r} has no valid ikss_ka in short-circuit result")

    return motor_starting_dip(grid, float(ik_ka), float(bus.vn_kv), motor_kva, **kw)
