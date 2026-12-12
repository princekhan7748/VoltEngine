"""C4 remainder: vector SLD PDF export (themes, overlays)."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.cgm.models import VoltGrid
from voltengine.reporting.sld_pdf import render_sld_pdf
from voltengine.solvers.studies import run_load_flow

client = TestClient(app)
FACTORY = Path(__file__).resolve().parents[2] / "examples" / "factory_substation.volt.json"


def _factory() -> VoltGrid:
    return VoltGrid.model_validate_json(FACTORY.read_text(encoding="utf-8"))


def test_sld_pdf_renders_factory():
    data = render_sld_pdf(_factory())
    assert data.startswith(b"%PDF")
    assert len(data) > 2000
    assert b"Single-line diagram" in data or b"Factory" in data


def test_sld_pdf_dark_theme_and_overlay():
    grid = _factory()
    results = run_load_flow(grid)
    assert results.converged
    grid.results["load_flow"] = results
    light = render_sld_pdf(grid, theme="light", overlay=True)
    dark = render_sld_pdf(grid, theme="dark", overlay=True)
    assert light.startswith(b"%PDF") and dark.startswith(b"%PDF")
    assert light != dark


def test_sld_pdf_endpoint():
    payload = {"grid": json.loads(FACTORY.read_text(encoding="utf-8"))}
    r = client.post("/sld/export-pdf", json=payload)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert "voltengine-sld.pdf" in r.headers["content-disposition"]
    assert r.content.startswith(b"%PDF")


def test_sld_pdf_endpoint_bad_grid():
    r = client.post("/sld/export-pdf", json={"grid": {"id": "x", "buses": [{"id": "B", "vn_kv": -1}]}})
    assert r.status_code in (400, 422)
    empty = VoltGrid(id="empty")
    r = client.post("/sld/export-pdf", json={"grid": empty.model_dump(mode="json")})
    assert r.status_code == 400
