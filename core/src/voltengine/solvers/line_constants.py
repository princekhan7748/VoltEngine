"""Line-constants calculator (D7): geometry -> R / X / C per km.

Overhead 3-phase lines use the standard geometric-mean-distance method
(positive-sequence inductance from ``Dm/Ds``; capacitance from the
Maxwell potential-coefficient matrix, transposition-averaged) with a
Carson earth-return correction for the zero sequence. Concentric
single-core cables use the coaxial formulas. Temperature-corrected
resistance uses the conductor temperature coefficient.

This is a screening-grade calculator: bundle conductors, earth wires,
sheath/screen return currents and soil stratification are approximated
or ignored (documented in the returned notes).
"""

from __future__ import annotations

import math
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field

_EPS0 = 8.8541878128e-12
_MU0_OVER_2PI = 2e-7  # H/m


class OverheadRequest(BaseModel):
    kind: Literal["overhead"] = "overhead"
    frequency_hz: float = Field(default=50.0, gt=0)
    # Conductor positions (m), one (x, y) per phase, in order a, b, c.
    positions: list[tuple[float, float]] = Field(..., min_length=3, max_length=3)
    conductor_radius_m: float = Field(..., gt=0, description="Outer radius of one phase conductor")
    gmr_m: float | None = Field(default=None, gt=0, description="Geometric mean radius; defaults to r*exp(-1/4) (solid conductor)")
    resistance_ohm_per_km: float = Field(..., ge=0, description="AC resistance at reference temperature")
    temperature_c: float = 20.0
    reference_temperature_c: float = 20.0
    temp_coefficient_per_c: float = 0.00393
    earth_resistivity_ohm_m: float = Field(default=100.0, gt=0)


class CableRequest(BaseModel):
    kind: Literal["cable"] = "cable"
    frequency_hz: float = Field(default=50.0, gt=0)
    conductor_area_mm2: float = Field(..., gt=0)
    insulation_thickness_m: float = Field(..., gt=0)
    relative_permittivity: float = Field(default=2.3, gt=0, description="XLPE ~2.3, PVC ~3.5-4")
    resistance_ohm_per_km_at_reference: float = Field(..., ge=0)
    temperature_c: float = 20.0
    reference_temperature_c: float = 20.0
    temp_coefficient_per_c: float = 0.00393


def _corrected_resistance(r_ref: float, temp: float, ref_temp: float, alpha: float) -> float:
    return r_ref * (1.0 + alpha * (temp - ref_temp))


def _overhead(req: OverheadRequest) -> dict:
    f = req.frequency_hz
    w = 2 * math.pi * f
    pts = req.positions
    dist = lambda i, j: math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1])  # noqa: E731
    dab, dbc, dca = dist(0, 1), dist(1, 2), dist(2, 0)
    if min(dab, dbc, dca) <= 0:
        raise ValueError("Phase positions must be distinct.")
    dm = (dab * dbc * dca) ** (1.0 / 3.0)
    ds = req.gmr_m if req.gmr_m else req.conductor_radius_m * math.exp(-0.25)
    if ds >= dm:
        raise ValueError("Conductor GMR must be smaller than the geometric mean spacing.")

    x1 = w * _MU0_OVER_2PI * math.log(dm / ds) * 1000.0  # ohm/km
    # Carson earth return: depth of earth return path De (m), rho in ohm-m.
    de = 659.0 * math.sqrt(req.earth_resistivity_ohm_m / f)
    r_earth = (math.pi**2) * f * 1e-4  # ohm/km per conductor (Carson, screening)
    x0 = w * _MU0_OVER_2PI * math.log(de * de / (dm * ds)) * 1000.0
    r_ac = _corrected_resistance(
        req.resistance_ohm_per_km, req.temperature_c, req.reference_temperature_c, req.temp_coefficient_per_c
    )
    r0 = r_ac + 3.0 * r_earth

    # Capacitance via potential coefficients (per metre), inverted 3x3.
    gmr_c = req.conductor_radius_m  # capacitance GMR = physical radius
    pair = {(0, 1): dab, (1, 2): dbc, (2, 0): dca}
    P = np.zeros((3, 3))
    for i in range(3):
        for j in range(3):
            if i == j:
                P[i, j] = (1.0 / (2 * math.pi * _EPS0)) * math.log(1.0 / gmr_c)
            else:
                d = pair[(min(i, j), max(i, j))] if (min(i, j), max(i, j)) in pair else pair[(max(i, j), min(i, j))]
                P[i, j] = (1.0 / (2 * math.pi * _EPS0)) * math.log(1.0 / d)
    C = np.linalg.inv(P)  # F/m
    c_diag = float(np.mean(np.diag(C)))
    c_off = float((C[0, 1] + C[1, 0] + C[1, 2] + C[2, 1] + C[2, 0] + C[0, 2]) / 6.0)
    c1_nf = (c_diag - c_off) * 1e9 * 1000.0  # F/m -> nF/km
    c0_nf = (c_diag + 2.0 * c_off) * 1e9 * 1000.0

    return {
        "kind": "overhead",
        "frequency_hz": f,
        "r_ohm_per_km": r_ac,
        "x1_ohm_per_km": x1,
        "c1_nf_per_km": c1_nf,
        "r0_ohm_per_km": r0,
        "x0_ohm_per_km": x0,
        "c0_nf_per_km": c0_nf,
        "intermediates": {
            "geometric_mean_spacing_m": dm,
            "conductor_gmr_m": ds,
            "earth_return_depth_m": de,
            "earth_resistance_ohm_per_km_per_conductor": r_earth,
        },
        "notes": [
            "Positive-sequence values assume a transposed 3-phase line (GMD method); "
            "capacitance uses the transposition-averaged potential-coefficient matrix.",
            "Zero sequence uses a simplified Carson earth return (uniform soil, no earth wire).",
            "Bundle conductors and earth wires are not modelled.",
        ],
    }


def _cable(req: CableRequest) -> dict:
    f = req.frequency_hz
    w = 2 * math.pi * f
    r_c = math.sqrt(req.conductor_area_mm2 * 1e-6 / math.pi)
    r_ins = r_c + req.insulation_thickness_m
    if r_ins <= r_c:
        raise ValueError("Insulation outer radius must exceed conductor radius.")
    c_per_m = 2 * math.pi * _EPS0 * req.relative_permittivity / math.log(r_ins / r_c)
    # External inductance (conductor surface to insulation screen) + solid-conductor internal term.
    l_per_m = _MU0_OVER_2PI * math.log(r_ins / r_c) + 5e-8
    x = w * l_per_m * 1000.0
    r_ac = _corrected_resistance(
        req.resistance_ohm_per_km_at_reference,
        req.temperature_c,
        req.reference_temperature_c,
        req.temp_coefficient_per_c,
    )
    return {
        "kind": "cable",
        "frequency_hz": f,
        "r_ohm_per_km": r_ac,
        "x1_ohm_per_km": x,
        "c1_nf_per_km": c_per_m * 1e9 * 1000.0,
        "r0_ohm_per_km": None,
        "x0_ohm_per_km": None,
        "c0_nf_per_km": None,
        "intermediates": {
            "conductor_radius_m": r_c,
            "insulation_outer_radius_m": r_ins,
        },
        "notes": [
            "Coaxial single-core approximation; screen/sheath return-path effects on zero "
            "sequence are not modelled (r0/x0/c0 returned as null).",
            "Inductance includes the solid-conductor internal term (mu0/8pi).",
        ],
    }


def line_constants(request: OverheadRequest | CableRequest) -> dict:
    """Geometry -> per-km R/X/C (positive sequence, plus overhead zero sequence)."""
    if isinstance(request, OverheadRequest):
        return _overhead(request)
    return _cable(request)
