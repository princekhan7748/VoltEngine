"""E5: DOCX report contains SLD image, LF/SC tables, cable schedule,
arc-flash rows and violations."""

import io
import json
from pathlib import Path

from voltengine.cgm.models import VoltGrid
from voltengine.packs.loader import load_pack
from voltengine.reporting.bom import generate_bom
from voltengine.reporting.docx_report import build_docx_report

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "factory_substation.volt.json"


def _factory() -> VoltGrid:
    return VoltGrid.model_validate(json.loads(EXAMPLE.read_text(encoding="utf-8")))


def test_docx_report_sections_and_tables():
    import docx

    grid = _factory()
    pack = load_pack("pack-iec-global")
    bom = generate_bom(grid, pack, "USD")
    arc = {
        "rows": [
            {
                "bus": "bus-11kv",
                "incident_energy_cal_cm2": 3.2,
                "ppe_category": 1,
                "working_distance_mm": 910,
            }
        ]
    }
    data = build_docx_report(grid, pack=pack, bom=bom, arc_flash=arc)
    assert data[:2] == b"PK"  # DOCX is a zip package

    document = docx.Document(io.BytesIO(data))
    headings = [p.text for p in document.paragraphs if p.style.name.startswith("Heading")]
    for expected in (
        "Executive summary",
        "Single-line diagram (schematic)",
        "Load flow results",
        "Short-circuit results",
        "Cable schedule",
        "Arc-flash results",
        "Compliance violations",
    ):
        assert expected in headings
    assert len(document.inline_shapes) >= 1  # SLD image embedded
    assert len(document.tables) >= 4
    all_text = "\n".join(p.text for p in document.paragraphs)
    assert "bus-11kv" in all_text or any(
        "bus-11kv" in cell.text for t in document.tables for r in t.rows for cell in r.cells
    )


def test_docx_report_without_arc_or_bom_notes_sections():
    import docx

    grid = _factory()
    data = build_docx_report(grid)
    document = docx.Document(io.BytesIO(data))
    texts = [p.text for p in document.paragraphs]
    assert any("Arc-flash study not run" in t for t in texts)
