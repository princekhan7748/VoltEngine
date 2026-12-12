"""Automatic cable sizing (A5): ampacity + voltage drop + short-circuit withstand.

For each line the smallest catalogue cable that satisfies all three criteria is
proposed ("next size"). Criteria, per circuit (``parallel`` circuits share the
load current and the fault current):

- **Ampacity**: cable rating ``max_i_ka`` (times parallel) >= load current.
  No derating factors are applied beyond those already in the pack rating.
- **Voltage drop**: ``sqrt(3) * I * L * (R cos(phi) + X sin(phi)) / Vn`` with the
  candidate's R/X, checked against ``max_drop_percent`` (default 2.5 %).
- **SC withstand** (adiabatic): ``S >= Ik * sqrt(t) / k`` with IEC 60949-style
  ``k`` factors (Cu/XLPE 143, Cu/PVC 115, Al/XLPE 94, Al/PVC 76 A*s^0.5/mm^2);
  ``Ik`` is the 3-phase fault current at the from-bus and ``t`` the fault
  clearing time (default 1.0 s).

Candidates come from the standards-pack cable catalogue, restricted to the
same conductor/insulation/voltage class as the line's current ``catalog_ref``
when resolvable, otherwise the Cu/XLPE class at the next rating above the bus
voltage. If no fault current is known for a bus the SC criterion is skipped
and flagged in the row notes.
"""

from __future__ import annotations

import math
from typing import Any

DEFAULT_MAX_DROP_PERCENT = 2.5
DEFAULT_CLEARING_S = 1.0


def _k_factor(conductor: str | None, insulation: str | None) -> float:
    cond = (conductor or "CU").upper()
    ins = (insulation or "XLPE").upper()
    if cond.startswith("AL"):
        return 94.0 if "XLPE" in ins or "EPR" in ins else 76.0
    return 143.0 if "XLPE" in ins or "EPR" in ins else 115.0


def _candidate(entry: dict[str, Any]) -> dict[str, Any] | None:
    size = entry.get("size_mm2")
    if not size:
        return None
    return {
        "catalog_ref": entry.get("id"),
        "size_mm2": float(size),
        "conductor": entry.get("conductor"),
        "insulation": entry.get("insulation"),
        "rated_kv": entry.get("rated_kv"),
        "r_ohm_per_km": float(entry.get("r_ohm_per_km") or 0.0),
        "x_ohm_per_km": float(entry.get("x_ohm_per_km") or 0.0),
        "c_nf_per_km": float(entry.get("c_nf_per_km") or 0.0),
        "max_i_ka": float(entry.get("max_i_ka") or 0.0),
    }


def cable_family(catalog: dict[str, Any], current_ref: str | None, vn_kv: float) -> list[dict[str, Any]]:
    """Ascending-size candidate cables of the relevant conductor/insulation/class family."""
    cables = [
        cand
        for entry in catalog.values()
        if entry.get("type") == "cable" and (cand := _candidate(entry)) is not None
    ]
    current = catalog.get(current_ref) if current_ref else None
    if current and current.get("type") == "cable":
        family = [
            c
            for c in cables
            if c["conductor"] == current.get("conductor")
            and c["insulation"] == current.get("insulation")
            and c["rated_kv"] == current.get("rated_kv")
        ]
        if family:
            return sorted(family, key=lambda c: c["size_mm2"])
    ratings = sorted({c["rated_kv"] for c in cables if c["rated_kv"] is not None and c["rated_kv"] >= vn_kv})
    rated = ratings[0] if ratings else max((c["rated_kv"] or 0) for c in cables)
    in_class = [c for c in cables if c["rated_kv"] == rated]
    cu_xlpe = [c for c in in_class if (c["conductor"] or "").upper().startswith("CU") and "XLPE" in (c["insulation"] or "").upper()]
    family = cu_xlpe or in_class
    return sorted(family, key=lambda c: c["size_mm2"])


def evaluate_candidate(
    cand: dict[str, Any],
    *,
    current_a: float,
    cos_phi: float,
    length_km: float,
    vn_kv: float,
    parallel: int,
    fault_current_a: float | None,
    max_drop_percent: float,
    clearing_s: float,
) -> dict[str, Any]:
    """Check one candidate against the three sizing criteria."""
    sin_phi = math.sqrt(max(0.0, 1.0 - cos_phi * cos_phi))
    per_circuit_a = current_a / parallel
    ampacity_a = cand["max_i_ka"] * 1000.0 * parallel
    drop_percent = (
        math.sqrt(3.0) * per_circuit_a * length_km * (cand["r_ohm_per_km"] * cos_phi + cand["x_ohm_per_km"] * sin_phi)
        / (vn_kv * 1000.0)
        * 100.0
    ) if vn_kv > 0 else None
    k = _k_factor(cand.get("conductor"), cand.get("insulation"))
    min_sc_mm2 = None
    sc_ok = None
    if fault_current_a is not None:
        min_sc_mm2 = fault_current_a * math.sqrt(clearing_s) / (k * parallel)
        sc_ok = cand["size_mm2"] >= min_sc_mm2
    return {
        "ampacity_a": round(ampacity_a, 1),
        "ampacity_ok": ampacity_a >= current_a,
        "drop_percent": round(drop_percent, 3) if drop_percent is not None else None,
        "drop_ok": drop_percent is not None and drop_percent <= max_drop_percent,
        "min_sc_mm2": round(min_sc_mm2, 1) if min_sc_mm2 is not None else None,
        "sc_ok": sc_ok,
        "passes": bool(ampacity_a >= current_a and (drop_percent is None or drop_percent <= max_drop_percent) and sc_ok is not False),
    }


def _current_candidate(line: Any, family: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify the installed cable: catalogue ref first, then nearest R match."""
    ref = getattr(line, "catalog_ref", None)
    for cand in family:
        if cand["catalog_ref"] == ref:
            return cand
    pseudo = {
        "catalog_ref": ref,
        "size_mm2": 0.0,
        "conductor": family[0]["conductor"] if family else "CU",
        "insulation": family[0]["insulation"] if family else "XLPE",
        "rated_kv": family[0]["rated_kv"] if family else None,
        "r_ohm_per_km": line.r_ohm_per_km,
        "x_ohm_per_km": line.x_ohm_per_km,
        "c_nf_per_km": line.c_nf_per_km,
        "max_i_ka": line.max_i_ka,
    }
    best: dict[str, Any] | None = None
    best_rel = 0.2
    for cand in family:
        if cand["r_ohm_per_km"] > 0:
            rel = abs(cand["r_ohm_per_km"] - line.r_ohm_per_km) / cand["r_ohm_per_km"]
            if rel < best_rel:
                best_rel = rel
                best = cand
    if best is not None:
        pseudo["size_mm2"] = best["size_mm2"]
        pseudo["conductor"] = best["conductor"]
        pseudo["insulation"] = best["insulation"]
        if not pseudo["catalog_ref"]:
            pseudo["catalog_ref"] = best["catalog_ref"]
    return pseudo


def size_cables(
    grid: Any,
    catalog: dict[str, Any],
    branch_currents: dict[str, dict[str, float]],
    fault_currents_a: dict[str, float] | None = None,
    *,
    max_drop_percent: float = DEFAULT_MAX_DROP_PERCENT,
    clearing_s: float = DEFAULT_CLEARING_S,
) -> dict[str, Any]:
    """Propose the next cable size per line. See module docstring for criteria."""
    fault_currents_a = fault_currents_a or {}
    buses = {bus.id: bus for bus in grid.buses}
    rows: list[dict[str, Any]] = []
    for line in grid.lines:
        from_bus = buses.get(line.from_bus)
        vn_kv = float(getattr(from_bus, "vn_kv", 0.0) or 0.0)
        load = branch_currents.get(line.id)
        fault_a = fault_currents_a.get(line.from_bus)
        family = cable_family(catalog, getattr(line, "catalog_ref", None), vn_kv)
        current_cand = _current_candidate(line, family)
        row: dict[str, Any] = {
            "line_id": line.id,
            "from_bus": line.from_bus,
            "to_bus": line.to_bus,
            "length_km": line.length_km,
            "parallel": line.parallel,
            "vn_kv": vn_kv,
            "current_a": None,
            "cos_phi": None,
            "fault_current_a": fault_a,
            "current_cable": current_cand,
            "current_checks": None,
            "required_cable": None,
            "proposed_cable": None,
            "status": "no_load_data",
            "reasons": [],
        }
        if load is None:
            row["reasons"].append("No load-flow current for this line — run a load flow first.")
            rows.append(row)
            continue
        current_a = float(load["current_a"])
        cos_phi = min(1.0, max(0.0, float(load.get("cos_phi", 0.95))))
        row["current_a"] = round(current_a, 1)
        row["cos_phi"] = round(cos_phi, 3)
        if fault_a is None:
            row["reasons"].append("No fault current at the from-bus — SC withstand not checked.")
        checks = evaluate_candidate(
            current_cand,
            current_a=current_a,
            cos_phi=cos_phi,
            length_km=line.length_km,
            vn_kv=vn_kv,
            parallel=line.parallel,
            fault_current_a=fault_a,
            max_drop_percent=max_drop_percent,
            clearing_s=clearing_s,
        )
        row["current_checks"] = checks
        reasons: list[str] = []
        if not checks["ampacity_ok"]:
            reasons.append(f"Ampacity {checks['ampacity_a']:.0f} A < load {current_a:.0f} A.")
        if checks["drop_percent"] is not None and not checks["drop_ok"]:
            reasons.append(f"Voltage drop {checks['drop_percent']:.2f}% > {max_drop_percent}% limit.")
        if checks["sc_ok"] is False:
            reasons.append(
                f"SC withstand: needs >= {checks['min_sc_mm2']:.0f} mm2 for {fault_a / 1000:.1f} kA / {clearing_s:g} s."
            )
        row["reasons"].extend(reasons)
        required = None
        for cand in family:
            result = evaluate_candidate(
                cand,
                current_a=current_a,
                cos_phi=cos_phi,
                length_km=line.length_km,
                vn_kv=vn_kv,
                parallel=line.parallel,
                fault_current_a=fault_a,
                max_drop_percent=max_drop_percent,
                clearing_s=clearing_s,
            )
            if result["passes"]:
                required = cand
                break
        row["required_cable"] = required
        if checks["passes"]:
            row["status"] = "ok"
        elif required is None:
            row["status"] = "no_candidate"
            row["reasons"].append("No catalogue cable in this family satisfies all criteria.")
        else:
            row["status"] = "undersized"
            row["proposed_cable"] = required
        rows.append(row)
    return {
        "rows": rows,
        "undersized_count": sum(1 for r in rows if r["status"] == "undersized"),
        "max_drop_percent": max_drop_percent,
        "clearing_s": clearing_s,
        "notes": [
            "Ampacity uses the pack rating without extra derating; apply installation derating separately.",
            "Voltage drop is the cable's own drop at load-flow current, not the whole path from the source.",
            "SC withstand is adiabatic (Ik*sqrt(t)/k) with k by conductor/insulation; t = clearing time.",
        ],
    }
