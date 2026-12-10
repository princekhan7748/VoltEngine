"""PDF compliance report endpoint."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.cgm.models import VoltGrid
from voltengine.packs.loader import load_pack
from voltengine.reporting import render_compliance_pdf

REPO = Path(__file__).resolve().parents[2]
FACTORY = REPO / "examples" / "factory_substation.volt.json"


def _grid() -> VoltGrid:
    return VoltGrid.model_validate(json.loads(FACTORY.read_text(encoding="utf-8")))


def test_render_compliance_pdf_bytes():
    pdf = render_compliance_pdf(_grid(), load_pack("pack-iec-global", REPO / "standards"))
    assert pdf[:5] == b"%PDF-"
    assert len(pdf) > 1000


def test_api_compliance_pdf_endpoint():
    client = TestClient(app)
    grid = json.loads(FACTORY.read_text(encoding="utf-8"))
    response = client.post(
        "/report/compliance-pdf",
        json={"grid": grid, "pack_id": "pack-iec-global"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content[:5] == b"%PDF-"
