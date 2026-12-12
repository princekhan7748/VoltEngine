"""Earthing / ground-grid screening check (A7, BNBC context).

Screening-level estimates (IEEE 80 style formulas, no mesh-voltage
touch/step-potential rating — that needs a full grid-conductor model):

* Grid resistance (Sverak, IEEE 80 Eq. 55 form) for a buried grid of
  total conductor length ``L`` over area ``A`` at burial depth ``h``.
* Single vertical rod resistance (Dwight): ``R = rho/(2*pi*L) * (ln(4L/a) - 1)``.
* Parallel combination of grid + rods (mutual coupling ignored),
  and the number of rods needed to reach a target resistance
  (default 1 ohm, the BNBC 2020 Sec. 1.3.32.7 context value).

Results are flagged ``SCREENING ONLY`` — final designs need a proper
earthing study (soil model, touch/step criteria, conductor sizing).
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field


class EarthingRequest(BaseModel):
    soil_resistivity_ohm_m: float = Field(..., gt=0)
    grid_length_m: float = Field(default=0.0, ge=0, description="Total buried grid conductor length")
    grid_area_m2: float = Field(default=0.0, ge=0)
    burial_depth_m: float = Field(default=0.5, ge=0)
    rod_length_m: float = Field(default=0.0, ge=0)
    rod_radius_m: float = Field(default=0.008, gt=0)
    rod_count: int = Field(default=0, ge=0)
    # Additional area credited to the rods when combined with the grid (m2 per rod).
    rod_area_credit_m2: float = 0.0
    target_resistance_ohm: float = Field(default=1.0, gt=0, description="BNBC context default: 1 ohm")


def grid_resistance_ohm(rho: float, total_length_m: float, area_m2: float, depth_m: float) -> float:
    """Sverak grid resistance (IEEE 80): R = rho*[1/L + 1/sqrt(20A)*(1 + 1/(1+h*sqrt(20/A)))]."""
    if total_length_m <= 0 or area_m2 <= 0:
        raise ValueError("Grid resistance needs total conductor length and grid area > 0.")
    term_area = 1.0 / math.sqrt(20.0 * area_m2)
    depth_factor = 1.0 + 1.0 / (1.0 + depth_m * math.sqrt(20.0 / area_m2))
    return rho * (1.0 / total_length_m + term_area * depth_factor)


def rod_resistance_ohm(rho: float, length_m: float, radius_m: float) -> float:
    """Dwight single-rod resistance: R = rho/(2*pi*L) * (ln(4L/a) - 1)."""
    if length_m <= 0:
        raise ValueError("Rod length must be > 0.")
    if 4.0 * length_m <= radius_m * math.e:
        raise ValueError("Rod too short/fat for the Dwight formula (requires ln(4L/a) > 1).")
    return rho / (2.0 * math.pi * length_m) * (math.log(4.0 * length_m / radius_m) - 1.0)


def earthing_screening(req: EarthingRequest) -> dict:
    """Screening estimate of combined earth resistance vs target."""
    notes = [
        "SCREENING ONLY: resistance estimate, not a touch/step-potential or conductor-sizing study.",
        "Rods and grid are combined in parallel; mutual coupling ignored (optimistic).",
    ]
    if req.grid_length_m <= 0 and (req.rod_length_m <= 0 or req.rod_count <= 0):
        raise ValueError("Provide a grid (length + area) and/or rods (length + count).")

    result: dict = {
        "study": "earthing_screening",
        "soil_resistivity_ohm_m": req.soil_resistivity_ohm_m,
        "target_resistance_ohm": req.target_resistance_ohm,
        "notes": notes,
    }

    candidates: list[float] = []
    if req.grid_length_m > 0:
        r_grid = grid_resistance_ohm(
            req.soil_resistivity_ohm_m, req.grid_length_m, req.grid_area_m2, req.burial_depth_m
        )
        result["grid_resistance_ohm"] = r_grid
        candidates.append(r_grid)
    else:
        result["grid_resistance_ohm"] = None

    if req.rod_length_m > 0 and req.rod_count > 0:
        r_rod = rod_resistance_ohm(req.soil_resistivity_ohm_m, req.rod_length_m, req.rod_radius_m)
        result["single_rod_resistance_ohm"] = r_rod
        result["rods_total_resistance_ohm"] = r_rod / req.rod_count
        candidates.append(r_rod / req.rod_count)
    else:
        result["single_rod_resistance_ohm"] = None
        result["rods_total_resistance_ohm"] = None

    combined = 1.0 / sum(1.0 / r for r in candidates)
    result["combined_resistance_ohm"] = combined
    result["meets_target"] = combined <= req.target_resistance_ohm

    # Rods needed (alone) to reach target, if rod data was supplied.
    if req.rod_length_m > 0:
        r_single = result["single_rod_resistance_ohm"]
        needed = math.ceil(r_single / req.target_resistance_ohm)
        result["rods_needed_for_target_alone"] = needed
        result["verdict"] = (
            f"Combined {combined:.3f} ohm "
            f"{'meets' if result['meets_target'] else 'exceeds'} the {req.target_resistance_ohm:g} ohm "
            f"target; {needed} rod(s) of {req.rod_length_m:g} m would be needed alone."
        )
    else:
        result["rods_needed_for_target_alone"] = None
        result["verdict"] = (
            f"Combined {combined:.3f} ohm "
            f"{'meets' if result['meets_target'] else 'exceeds'} the {req.target_resistance_ohm:g} ohm target."
        )
    return result
