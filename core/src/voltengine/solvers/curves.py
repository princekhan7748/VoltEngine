"""PV and QV curve analysis for VoltGrid."""

from __future__ import annotations

from typing import Any

from voltengine.cgm.models import VoltGrid
from voltengine.solvers.scaling import scale_grid
from voltengine.solvers.studies import run_load_flow


def pv_curve(
    grid: VoltGrid,
    rules: dict[str, Any] | None = None,
    start: float = 1.0,
    step: float = 0.1,
    max_factor: float = 3.0,
) -> dict[str, Any]:
    """Compute a PV (nose) curve by scaling load until voltage collapse.

    Args:
        grid: Base VoltGrid.
        rules: Optional rules dict passed to load flow.
        start: Initial load factor (default 1.0 = base case).
        step: Load factor increment per step.
        max_factor: Maximum load factor to attempt.

    Returns:
        Dict with:
        - "points": list of {factor, converged, min_vm_pu, max_loading_percent}
        - "nose_factor": first non-converged factor (refined by bisection) or None
        - "messages": list[str]
    """
    if step <= 0:
        raise ValueError("step must be > 0")
    if max_factor < start:
        raise ValueError("max_factor must be >= start")

    points: list[dict[str, Any]] = []
    messages: list[str] = []
    nose_factor: float | None = None

    factor = start
    last_converged_grid = None
    last_converged_factor = None

    while factor <= max_factor + 1e-9:
        scaled = scale_grid(grid, load_factor=factor)
        result = run_load_flow(scaled, rules=rules)

        point = {
            "factor": round(factor, 3),
            "converged": result.converged,
            "min_vm_pu": min((b.vm_pu for b in result.buses.values()), default=1.0),
            "max_loading_percent": max(
                (br.loading_percent for br in (*result.lines.values(), *result.transformers.values())), default=0.0
            ),
        }
        points.append(point)

        if result.converged:
            last_converged_grid = scaled
            last_converged_factor = factor
            factor += step
        else:
            nose_factor = factor
            messages.append(f"Load flow failed at factor {factor:.3f}: {result.messages}")
            break

    if nose_factor is not None and last_converged_factor is not None:
        lo = last_converged_factor
        hi = nose_factor
        for _ in range(5):
            mid = (lo + hi) / 2
            scaled = scale_grid(grid, load_factor=mid)
            result = run_load_flow(scaled, rules=rules)
            if result.converged:
                lo = mid
            else:
                hi = mid
        nose_factor = round((lo + hi) / 2, 3)
        points.append({
            "factor": nose_factor,
            "converged": False,
            "min_vm_pu": None,
            "max_loading_percent": None,
        })

    return {
        "points": points,
        "nose_factor": nose_factor,
        "messages": messages,
    }


def qv_curve(
    grid: VoltGrid,
    bus_id: str,
    q_mvar_points: list[float],
) -> dict[str, Any]:
    """Compute a QV curve by injecting reactive power at a bus.

    Args:
        grid: Base VoltGrid.
        bus_id: Target bus ID for shunt injection.
        q_mvar_points: List of capacitive reactive power injections in Mvar (positive = capacitive).

    Returns:
        Dict with:
        - "bus": bus_id
        - "points": list of {q_mvar_added, converged, vm_pu}
        - "messages": list[str]

    Raises:
        ValueError: If bus_id is unknown.
    """
    if bus_id not in grid.bus_ids():
        raise ValueError(f"Unknown bus ID: {bus_id!r}")

    points: list[dict[str, Any]] = []
    messages: list[str] = []

    for i, q_added in enumerate(q_mvar_points):
        new_grid = grid.model_copy(deep=True)
        shunt_id = f"qv-{i}"
        from voltengine.cgm.models import Shunt
        new_shunt = Shunt(
            id=shunt_id,
            name=f"QV curve shunt {i}",
            bus=bus_id,
            q_mvar=-q_added,
            vn_kv=next(b.vn_kv for b in new_grid.buses if b.id == bus_id),
        )
        new_grid.shunts.append(new_shunt)

        result = run_load_flow(new_grid)

        point = {
            "q_mvar_added": q_added,
            "converged": result.converged,
            "vm_pu": result.buses.get(bus_id, {}).vm_pu if result.converged else None,
        }
        points.append(point)

        if not result.converged:
            messages.append(f"Load flow failed at q_mvar_added={q_added}: {result.messages}")

    return {
        "bus": bus_id,
        "points": points,
        "messages": messages,
    }
