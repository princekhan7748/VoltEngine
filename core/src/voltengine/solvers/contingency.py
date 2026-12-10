"""N-1 contingency analysis for VoltGrid."""

from __future__ import annotations

from voltengine.cgm.models import VoltGrid, StudyResults
from voltengine.solvers.studies import _isolated_buses, run_load_flow


KINDS = ("line", "transformer", "generator", "static_generator")


def _deep_copy_grid(grid: VoltGrid) -> VoltGrid:
    return VoltGrid.model_validate(grid.model_dump())


def _get_element(grid: VoltGrid, kind: str, element_id: str):
    mapping = {
        "line": grid.lines,
        "transformer": grid.transformers,
        "generator": grid.generators,
        "static_generator": grid.static_generators,
        "storage": grid.storages,
    }
    collection = mapping.get(kind)
    if collection is None:
        raise ValueError(f"Unknown kind: {kind}")
    for element in collection:
        if element.id == element_id:
            return element
    raise ValueError(f"Element {element_id!r} of kind {kind!r} not found")


def outage_grid(grid: VoltGrid, kind: str, element_id: str) -> VoltGrid:
    """Return a deep copy of grid with the specified element set to in_service=False."""
    if kind not in ("line", "transformer", "generator", "static_generator", "storage"):
        raise ValueError(f"Unsupported kind for outage: {kind!r}")
    new_grid = _deep_copy_grid(grid)
    element = _get_element(new_grid, kind, element_id)
    element.in_service = False
    return new_grid


def _summarize_results(results: StudyResults, grid: VoltGrid, rules: dict | None = None) -> dict:
    converged = results.converged
    max_loading = 0.0
    min_vm = float("inf")
    max_vm = float("-inf")
    violation_count = len(results.violations) if rules is not None else 0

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

    return {
        "converged": converged,
        "isolated_buses": _isolated_buses(grid),
        "max_loading_percent": max_loading,
        "min_vm_pu": min_vm,
        "max_vm_pu": max_vm,
        "violations": violation_count,
    }


def run_contingencies(
    grid: VoltGrid,
    rules: dict | None = None,
    element_ids: list[str] | None = None,
    kinds: tuple[str, ...] = KINDS,
    max_cases: int = 100,
) -> dict:
    """Run N-1 contingency analysis on the grid.

    Args:
        grid: The base grid to analyze.
        rules: Optional rules dict for violation evaluation.
        element_ids: Optional list of element IDs to test. If None, all in-service elements of the given kinds.
        kinds: Tuple of element kinds to include (default: line, transformer, generator, static_generator).
        max_cases: Maximum number of contingency cases to run (default: 100).

    Returns:
        Dict with 'base' summary and 'contingencies' list of per-case summaries.
    """
    base_results = run_load_flow(grid, rules=rules)
    base_summary = _summarize_results(base_results, grid, rules)

    contingency_elements: list[tuple[str, str]] = []
    if element_ids is not None:
        for element_id in element_ids:
            found = False
            for kind in kinds:
                try:
                    _get_element(grid, kind, element_id)
                    contingency_elements.append((kind, element_id))
                    found = True
                    break
                except ValueError:
                    continue
            if not found:
                raise ValueError(f"Element {element_id!r} not found in kinds {kinds}")
    else:
        for kind in kinds:
            collection = getattr(grid, f"{kind}s" if kind != "transformer" else "transformers", None)
            if collection:
                for element in collection:
                    if element.in_service:
                        contingency_elements.append((kind, element.id))

    contingency_elements = contingency_elements[:max_cases]

    contingencies = []
    for kind, element_id in contingency_elements:
        try:
            outage = outage_grid(grid, kind, element_id)
            results = run_load_flow(outage, rules=rules)
            summary = _summarize_results(results, outage, rules)
            summary.update({
                "element_id": element_id,
                "kind": kind,
                "violation_count": len(results.violations) if rules is not None else 0,
                "violations": [
                    {
                        "rule": v.rule,
                        "element": v.element,
                        "severity": v.severity,
                        "message": v.message,
                    }
                    for v in results.violations
                ] if rules is not None else [],
            })
        except Exception as exc:
            summary = {
                "element_id": element_id,
                "kind": kind,
                "converged": False,
                "isolated_buses": [],
                "max_loading_percent": 0.0,
                "min_vm_pu": 0.0,
                "max_vm_pu": 0.0,
                "violation_count": 0,
                "violations": [],
                "error": str(exc),
            }
        contingencies.append(summary)

    return {"base": base_summary, "contingencies": contingencies}
