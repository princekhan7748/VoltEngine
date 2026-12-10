"""Time-series load flow analysis for VoltGrid."""

from __future__ import annotations

from voltengine.cgm.models import VoltGrid, StudyResults
from voltengine.solvers.studies import run_load_flow
from voltengine.solvers.scaling import scale_grid


def _deep_copy_grid(grid: VoltGrid) -> VoltGrid:
    return VoltGrid.model_validate(grid.model_dump())


def _apply_snapshot(grid: VoltGrid, snapshot: dict) -> VoltGrid:
    """Apply snapshot scaling factors to a grid copy.

    Per-element scales override global scales.
    """
    load_scale = snapshot.get("load_scale", 1.0)
    generation_scale = snapshot.get("generation_scale")
    load_scales = snapshot.get("load_scales")
    generation_scales = snapshot.get("generation_scales")

    new_grid = _deep_copy_grid(grid)

    if load_scales is not None:
        for element_id, factor in load_scales.items():
            if factor != 1.0:
                new_grid = scale_grid(new_grid, load_factor=factor, element_ids=[element_id])

    if generation_scales is not None:
        for element_id, factor in generation_scales.items():
            if factor != 1.0:
                new_grid = scale_grid(new_grid, generation_factor=factor, element_ids=[element_id])

    if load_scale != 1.0:
        new_grid = scale_grid(new_grid, load_factor=load_scale)

    if generation_scale is not None and generation_scale != 1.0:
        new_grid = scale_grid(new_grid, generation_factor=generation_scale)

    return new_grid


def _summarize_results(results: StudyResults) -> dict:
    converged = results.converged
    max_loading = 0.0
    min_vm = float("inf")
    max_vm = float("-inf")
    violation_count = len(results.violations)
    violations = [
        {
            "rule": v.rule,
            "element": v.element,
            "severity": v.severity,
            "message": v.message,
        }
        for v in results.violations
    ]

    for bus_result in results.buses.values():
        if bus_result.vm_pu < min_vm:
            min_vm = bus_result.vm_pu
        if bus_result.vm_pu > max_vm:
            max_vm = bus_result.vm_pu

    for branch_result in results.lines.values():
        if branch_result.loading_percent > max_loading:
            max_loading = branch_result.loading_percent
    for branch_result in results.transformers.values():
        if branch_result.loading_percent > max_loading:
            max_loading = branch_result.loading_percent

    if min_vm == float("inf"):
        min_vm = 0.0
    if max_vm == float("-inf"):
        max_vm = 0.0

    element_loading = {}
    for element_id, result in results.lines.items():
        element_loading[element_id] = result.loading_percent
    for element_id, result in results.transformers.items():
        element_loading[element_id] = result.loading_percent

    return {
        "converged": converged,
        "max_loading_percent": max_loading,
        "min_vm_pu": min_vm,
        "max_vm_pu": max_vm,
        "violation_count": violation_count,
        "violations": violations,
        "element_loading": element_loading,
    }


def run_time_series(
    grid: VoltGrid,
    snapshots: list[dict],
    rules: dict | None = None,
) -> dict:
    """Run a sequence of load flows with per-snapshot scaling.

    Args:
        grid: The base grid to analyze.
        snapshots: List of snapshot dicts. Each may contain:
            - "load_scale": float, multiplier for all loads (default 1.0)
            - "generation_scale": float, multiplier for all generators + static generators (default None)
            - "load_scales": dict[element_id, factor], per-load overrides
            - "generation_scales": dict[element_id, factor], per-generator overrides
            - "label": optional string label for the snapshot
        rules: Optional rules dict for violation evaluation.

    Returns:
        Dict with:
            - "steps": list of per-step result dicts with keys:
                index, label, converged, max_loading_percent, min_vm_pu, max_vm_pu,
                violation_count, violations, element_loading
            - "worst_step": index of worst step (by violation_count, then max_loading), or None
            - "all_converged": bool
            - "max_loading_percent": overall maximum loading across steps
            - "min_vm_pu": overall minimum voltage across steps
            - "element_max_loading": dict[element_id, max loading % across steps]

    Raises:
        ValueError: If snapshots is empty or has more than 10000 entries.
    """
    if not snapshots:
        raise ValueError("snapshots must not be empty")
    if len(snapshots) > 10000:
        raise ValueError("snapshots must not exceed 10000 entries")

    steps = []
    all_converged = True
    overall_max_loading = 0.0
    overall_min_vm = float("inf")
    overall_max_vm = float("-inf")
    element_max_loading: dict[str, float] = {}

    for idx, snapshot in enumerate(snapshots):
        label = snapshot.get("label", f"step-{idx}")

        try:
            scaled_grid = _apply_snapshot(grid, snapshot)
            results = run_load_flow(scaled_grid, rules=rules)
            summary = _summarize_results(results)
        except Exception as exc:
            summary = {
                "converged": False,
                "max_loading_percent": 0.0,
                "min_vm_pu": 0.0,
                "max_vm_pu": 0.0,
                "violation_count": 0,
                "violations": [],
                "element_loading": {},
                "error": str(exc),
            }

        step_result = {
            "index": idx,
            "label": label,
            **summary,
        }
        steps.append(step_result)

        if not summary["converged"]:
            all_converged = False

        if summary["max_loading_percent"] > overall_max_loading:
            overall_max_loading = summary["max_loading_percent"]
        if summary["min_vm_pu"] < overall_min_vm:
            overall_min_vm = summary["min_vm_pu"]
        if summary["max_vm_pu"] > overall_max_vm:
            overall_max_vm = summary["max_vm_pu"]

        for element_id, loading in summary.get("element_loading", {}).items():
            if element_id not in element_max_loading or loading > element_max_loading[element_id]:
                element_max_loading[element_id] = loading

    if overall_min_vm == float("inf"):
        overall_min_vm = 0.0
    if overall_max_vm == float("-inf"):
        overall_max_vm = 0.0

    worst_step = None
    if steps:
        worst_step = max(
            range(len(steps)),
            key=lambda i: (steps[i]["violation_count"], steps[i]["max_loading_percent"]),
        )

    return {
        "steps": steps,
        "worst_step": worst_step,
        "all_converged": all_converged,
        "max_loading_percent": overall_max_loading,
        "min_vm_pu": overall_min_vm,
        "max_vm_pu": overall_max_vm,
        "element_max_loading": element_max_loading,
    }
