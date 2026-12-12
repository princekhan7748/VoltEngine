"""DOCX engineering report (E5): SLD image, load flow, short circuit,
cable schedule, arc-flash results and compliance violations in one
Word document. Optional dependency: ``python-docx`` (lazy import).
"""

from __future__ import annotations

import io
from typing import Any

from voltengine.cgm.models import VoltGrid


def _sld_png_bytes(grid: VoltGrid) -> bytes | None:
    """Simple schematic PNG from element layout positions (matplotlib)."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None

    def pos(element: Any, default: tuple[float, float]) -> tuple[float, float]:
        layout = getattr(element, "layout", None)
        x = getattr(layout, "x", None)
        y = getattr(layout, "y", None)
        return (float(x), float(y)) if x is not None and y is not None else default

    bus_pos: dict[str, tuple[float, float]] = {}
    for index, bus in enumerate(grid.buses):
        bus_pos[bus.id] = pos(bus, ((index % 4) * 220.0, (index // 4) * 160.0))
    if not bus_pos:
        return None

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.set_aspect("equal")
    ax.axis("off")

    def xy(bus_id: str) -> tuple[float, float]:
        return bus_pos.get(bus_id, (0.0, 0.0))

    for line in grid.lines:
        x1, y1 = xy(line.from_bus)
        x2, y2 = xy(line.to_bus)
        ax.plot([x1, x2], [y1, y2], color="#5b6b7a", lw=1.2, zorder=1)
    for trafo in grid.transformers:
        x1, y1 = xy(trafo.hv_bus)
        x2, y2 = xy(trafo.lv_bus)
        ax.plot([x1, x2], [y1, y2], color="#2bb889", lw=1.6, zorder=1)
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        ax.plot(mx, my, marker="o", ms=13, mfc="none", mec="#2bb889", mew=1.6, zorder=2)
    for bus in grid.buses:
        x, y = bus_pos[bus.id]
        width = 90.0
        ax.plot([x - width / 2, x + width / 2], [y, y], color="#20262d", lw=5, solid_capstyle="butt", zorder=3)
        ax.annotate(
            bus.name or bus.id,
            (x, y),
            textcoords="offset points",
            xytext=(0, 10),
            ha="center",
            fontsize=8,
        )
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=150)
    plt.close(fig)
    return buffer.getvalue()


def build_docx_report(
    grid: VoltGrid,
    *,
    pack: Any = None,
    lf: Any = None,
    sc: Any = None,
    arc_flash: Any = None,
    bom: dict[str, Any] | None = None,
    title: str | None = None,
) -> bytes:
    """Build the DOCX report as bytes.

    ``lf``/``sc``: StudyResults; when omitted, ``grid.results`` entries are
    used, else the studies are run. ``arc_flash``: dict with ``rows`` (or a
    bare list) of per-bus results, or ``grid.results["arc_flash"]``.
    ``bom``: output of ``reporting.bom.generate_bom`` (enables totals +
    cable schedule; without it, catalogued lines are grouped directly).
    """
    try:
        import docx
    except ImportError as exc:  # pragma: no cover - exercised only w/o dep
        raise RuntimeError(
            "python-docx is required for DOCX reports; install with: pip install python-docx"
        ) from exc

    from voltengine.reporting.compliance import (
        _build_load_flow_rows,
        _build_short_circuit_rows,
        _collect_violations,
    )
    from voltengine.solvers.studies import run_load_flow, run_short_circuit

    results = grid.results or {}
    if lf is None:
        lf = results.get("load_flow") or run_load_flow(grid)
    if sc is None:
        sc = results.get("short_circuit") or run_short_circuit(grid)
    if arc_flash is None:
        arc_flash = results.get("arc_flash")

    document = docx.Document()
    document.add_heading(title or grid.name or grid.id, level=0)
    document.add_paragraph("VoltEngine engineering report")

    meta = document.add_table(rows=0, cols=2)
    meta_rows = [
        ("Grid", f"{grid.id} ({grid.name or ''})".strip()),
        ("Base power", f"{grid.sn_mva:g} MVA"),
        ("Buses", str(len(grid.buses))),
        ("Lines", str(len(grid.lines))),
        ("Transformers", str(len(grid.transformers))),
        ("Loads", str(len(grid.loads))),
        ("Generators", str(len(grid.generators) + len(grid.static_generators))),
    ]
    if pack is not None:
        meta_rows.append(("Standards pack", f"{pack.id} {pack.version}"))
    for label, value in meta_rows:
        meta.add_row().cells[0].text = label
        meta.rows[-1].cells[1].text = value

    document.add_heading("Executive summary", level=1)
    violations = _collect_violations(lf, sc)
    document.add_paragraph(
        f"Load flow converged: {lf.converged}. Short circuit converged: {sc.converged}. "
        f"Compliance violations: {len(violations)}."
    )
    if bom:
        document.add_paragraph(
            f"BOM grand total ({bom.get('currency')}): "
            f"{bom.get('totals', {}).get('grand_total')}"
        )

    document.add_heading("Single-line diagram (schematic)", level=1)
    png = _sld_png_bytes(grid)
    if png:
        document.add_picture(io.BytesIO(png))
    else:
        document.add_paragraph("SLD image unavailable (matplotlib not installed).")

    document.add_heading("Load flow results", level=1)
    table = document.add_table(rows=1, cols=3)
    table.rows[0].cells[0].text = "Bus"
    table.rows[0].cells[1].text = "Voltage (pu)"
    table.rows[0].cells[2].text = "Max loading (%)"
    for row in _build_load_flow_rows(grid, lf):
        cells = table.add_row().cells
        cells[0].text = str(row["bus"])
        cells[1].text = "" if row["vm_pu"] is None else f"{row['vm_pu']:.4f}"
        cells[2].text = "" if row["loading_percent"] is None else f"{row['loading_percent']:.2f}"

    document.add_heading("Short-circuit results", level=1)
    table = document.add_table(rows=1, cols=3)
    table.rows[0].cells[0].text = "Bus"
    table.rows[0].cells[1].text = "Ik'' (kA)"
    table.rows[0].cells[2].text = "ip (kA)"
    for row in _build_short_circuit_rows(grid, sc):
        cells = table.add_row().cells
        cells[0].text = str(row["bus"])
        cells[1].text = "" if row["ikss_ka"] is None else f"{row['ikss_ka']:.3f}"
        cells[2].text = "" if row["ip_ka"] is None else f"{row['ip_ka']:.3f}"

    document.add_heading("Cable schedule", level=1)
    if bom:
        from voltengine.reporting.bom_export import bom_cable_schedule

        cable_rows = bom_cable_schedule(bom)
    else:
        cable_rows = [
            {
                "catalog_ref": line.catalog_ref,
                "description": line.name,
                "circuits_or_units": line.parallel,
                "total_quantity": round(line.length_km * 1000 * line.parallel, 1),
                "unit": "meter",
                "material_total": None,
            }
            for line in grid.lines
            if line.catalog_ref
        ]
    if cable_rows:
        table = document.add_table(rows=1, cols=5)
        for idx, header in enumerate(["Catalog ref", "Description", "Circuits", "Quantity", "Unit"]):
            table.rows[0].cells[idx].text = header
        for row in cable_rows:
            cells = table.add_row().cells
            cells[0].text = str(row["catalog_ref"])
            cells[1].text = str(row["description"])
            cells[2].text = str(row["circuits_or_units"])
            cells[3].text = str(row["total_quantity"])
            cells[4].text = str(row["unit"])
    else:
        document.add_paragraph("No catalogued cables in this grid.")

    document.add_heading("Arc-flash results", level=1)
    arc_rows = arc_flash.get("rows") if isinstance(arc_flash, dict) else arc_flash
    if arc_rows:
        table = document.add_table(rows=1, cols=4)
        for idx, header in enumerate(["Bus", "Incident energy (cal/cm2)", "PPE category", "Working distance (mm)"]):
            table.rows[0].cells[idx].text = header
        for row in arc_rows:
            cells = table.add_row().cells
            cells[0].text = str(row.get("bus") or row.get("bus_id") or "")
            cells[1].text = str(row.get("incident_energy_cal_cm2", ""))
            cells[2].text = str(row.get("ppe_category", ""))
            cells[3].text = str(row.get("working_distance_mm", ""))
    else:
        document.add_paragraph("Arc-flash study not run for this report.")

    document.add_heading("Compliance violations", level=1)
    if violations:
        table = document.add_table(rows=1, cols=3)
        table.rows[0].cells[0].text = "Scope"
        table.rows[0].cells[1].text = "Element"
        table.rows[0].cells[2].text = "Message"
        for violation in violations:
            cells = table.add_row().cells
            cells[0].text = str(violation.get("scope") or violation.get("rule_id") or "")
            cells[1].text = str(violation.get("element_id") or "")
            cells[2].text = str(violation.get("message") or "")
    else:
        document.add_paragraph("No violations recorded.")

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


__all__ = ["build_docx_report"]
