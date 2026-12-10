"""PDF compliance report: render the pack HTML template through xhtml2pdf.

xhtml2pdf is pure-Python (reportlab-based), unlike WeasyPrint which
needs a native GTK/Pango stack on Windows. It implements a CSS subset —
the pack template stylesheet is intentionally simple (tables, margins).
"""

from __future__ import annotations

import io

from voltengine.cgm.models import StudyResults, VoltGrid
from voltengine.packs.loader import ResolvedPack
from voltengine.reporting.compliance import render_compliance_report


def render_compliance_pdf(
    grid: VoltGrid,
    pack: ResolvedPack,
    load_flow_result: StudyResults | None = None,
    short_circuit_result: StudyResults | None = None,
) -> bytes:
    """Render the compliance report HTML for *grid*/*pack* as PDF bytes."""
    try:
        from xhtml2pdf import pisa
    except ImportError as exc:  # pragma: no cover - exercised via 501 path
        raise RuntimeError(
            "xhtml2pdf is not installed; PDF reports are unavailable. "
            "Install core dependencies (pip install -e core) to enable them."
        ) from exc
    html = render_compliance_report(
        grid, pack,
        load_flow_result=load_flow_result,
        short_circuit_result=short_circuit_result,
    )
    destination = io.BytesIO()
    result = pisa.CreatePDF(io.StringIO(html), dest=destination)
    if getattr(result, "err", 0):
        raise RuntimeError("PDF rendering failed (xhtml2pdf reported an error).")
    return destination.getvalue()
