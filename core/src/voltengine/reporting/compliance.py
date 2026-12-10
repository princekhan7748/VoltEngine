"""Compliance report rendering using Jinja2 templates from Standards Packs."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from jinja2 import Environment, FileSystemLoader, select_autoescape

from voltengine.cgm.models import VoltGrid, StudyResults
from voltengine.packs.loader import ResolvedPack
from voltengine.solvers.studies import run_load_flow, run_short_circuit
from voltengine.checks.rules import evaluate_load_flow, evaluate_short_circuit


def _build_load_flow_rows(
    grid: VoltGrid,
    lf_result: StudyResults,
) -> list[dict[str, Any]]:
    """Build load flow rows per bus with voltage and max branch loading."""
    rows = []
    # Map bus -> max loading from connected lines and transformers
    bus_loadings: dict[str, float] = {}

    for line_id, branch_result in lf_result.lines.items():
        line = next((ln for ln in grid.lines if ln.id == line_id), None)
        if line:
            for bus_id in (line.from_bus, line.to_bus):
                current = bus_loadings.get(bus_id, 0.0)
                bus_loadings[bus_id] = max(current, branch_result.loading_percent)

    for trafo_id, branch_result in lf_result.transformers.items():
        trafo = next((t for t in grid.transformers if t.id == trafo_id), None)
        if trafo:
            for bus_id in (trafo.hv_bus, trafo.lv_bus):
                current = bus_loadings.get(bus_id, 0.0)
                bus_loadings[bus_id] = max(current, branch_result.loading_percent)

    for bus in grid.buses:
        vm_pu = lf_result.buses.get(bus.id, {}).vm_pu if bus.id in lf_result.buses else None
        loading = bus_loadings.get(bus.id)
        rows.append({
            "bus": bus.id,
            "vm_pu": round(vm_pu, 4) if vm_pu is not None else None,
            "loading_percent": round(loading, 2) if loading is not None else None,
        })

    return rows


def _build_short_circuit_rows(
    grid: VoltGrid,
    sc_result: StudyResults,
) -> list[dict[str, Any]]:
    """Build short circuit rows per bus."""
    rows = []
    for bus in grid.buses:
        sc_bus = sc_result.short_circuit.get(bus.id)
        if sc_bus:
            rows.append({
                "bus": bus.id,
                "ikss_ka": round(sc_bus.ikss_ka, 3),
                "ip_ka": round(sc_bus.ip_ka, 3) if sc_bus.ip_ka is not None else None,
            })
        else:
            rows.append({
                "bus": bus.id,
                "ikss_ka": None,
                "ip_ka": None,
            })
    return rows


def _collect_violations(
    lf_result: StudyResults | None,
    sc_result: StudyResults | None,
) -> list[dict[str, Any]]:
    """Combine and deduplicate violations from both study results."""
    violations = []
    seen = set()

    for result in (lf_result, sc_result):
        if result and result.violations:
            for v in result.violations:
                key = (v.rule, v.element, v.message)
                if key not in seen:
                    seen.add(key)
                    violations.append({
                        "rule": v.rule,
                        "severity": v.severity,
                        "message": v.message,
                    })

    return violations


def render_compliance_report(
    grid: VoltGrid,
    pack: ResolvedPack,
    load_flow_result: StudyResults | None = None,
    short_circuit_result: StudyResults | None = None,
) -> str:
    """Render the compliance report HTML from a pack's template.

    If study results are not provided, runs load flow and short circuit with the pack's rules.

    Args:
        grid: The VoltGrid to report on.
        pack: The ResolvedPack containing the template and rules.
        load_flow_result: Optional pre-computed load flow results.
        short_circuit_result: Optional pre-computed short circuit results.

    Returns:
        Rendered HTML string.
    """
    # Run studies if not provided
    if load_flow_result is None:
        load_flow_result = run_load_flow(grid, rules=pack.rules)
    if short_circuit_result is None:
        short_circuit_result = run_short_circuit(grid, rules=pack.rules)

    # Evaluate rules if not already done (run_* already evaluates if rules provided)
    # But ensure violations are present
    if load_flow_result and not load_flow_result.violations and pack.rules:
        lf_violations = evaluate_load_flow(grid, load_flow_result, pack.rules)
        load_flow_result.violations.extend(lf_violations)
    if short_circuit_result and not short_circuit_result.violations and pack.rules:
        sc_violations = evaluate_short_circuit(grid, short_circuit_result, pack.rules)
        short_circuit_result.violations.extend(sc_violations)

    # Build template context
    load_flow_rows = _build_load_flow_rows(grid, load_flow_result)
    short_circuit_rows = _build_short_circuit_rows(grid, short_circuit_result)
    violations = _collect_violations(load_flow_result, short_circuit_result)

    # Locate template
    template_path = pack.templates.get("compliance_pdf")
    if not template_path or not template_path.exists():
        # Fallback: try to find it relative to pack base
        # The loader stores templates as resolved Paths
        raise FileNotFoundError(
            f"Compliance template 'compliance_pdf' not found in pack '{pack.id}'"
        )

    template_dir = template_path.parent
    template_name = template_path.name

    env = Environment(
        loader=FileSystemLoader(template_dir),
        autoescape=select_autoescape(["html", "xml", "j2"]),
    )
    template = env.get_template(template_name)

    html = template.render(
        project={"id": grid.id, "name": grid.name},
        pack={
            "id": pack.id,
            "version": pack.version,
            "sha256": pack.sha256,
        },
        load_flow_rows=load_flow_rows,
        short_circuit_rows=short_circuit_rows,
        violations=violations,
    )

    return html
