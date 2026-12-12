"""BOM currency completeness (E1) + XLSX/CSV export with grouped schedules (E3)."""

import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from voltengine.api.app import app
from voltengine.packs.loader import list_packs, load_pack
from voltengine.reporting.bom_export import bom_cable_schedule

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "factory_substation.volt.json"


def _factory() -> dict:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def test_every_pack_offers_gbp_inr_aed():
    for item in list_packs():
        pack = load_pack(item["id"])
        for currency in ("GBP", "INR", "AED"):
            assert currency in pack.rates, f"{item['id']} missing {currency}"
            assert set(pack.rates[currency].keys()) == set(pack.rates["USD"].keys())


def test_bom_gbp_totals_follow_fx_snapshot():
    client = TestClient(app)
    usd = client.post("/bom", json={"grid": _factory(), "currency": "USD"}).json()
    gbp = client.post("/bom", json={"grid": _factory(), "currency": "GBP"}).json()
    assert gbp["currency"] == "GBP"
    assert gbp["totals"]["grand_total"] == pytest.approx(usd["totals"]["grand_total"] / 1.27, rel=0.01)


def test_bom_xlsx_export_grouped_schedules():
    client = TestClient(app)
    response = client.post("/bom/export", json={"grid": _factory(), "format": "xlsx"})
    assert response.status_code == 200
    assert response.content[:2] == b"PK"
    workbook = load_workbook(io.BytesIO(response.content))
    assert workbook.sheetnames == ["BOM", "Cable schedule", "Switchgear & equipment", "Totals"]
    cable_rows = list(workbook["Cable schedule"].iter_rows(min_row=2, values_only=True))
    refs = [row[0] for row in cable_rows]
    assert "cbl-iec-cu-xlpe-4c-240" in refs
    # Factory feeder: 0.08 km x 2 parallel x 1000 = 160 m of that cable.
    row = cable_rows[refs.index("cbl-iec-cu-xlpe-4c-240")]
    assert row[2] == 1  # circuits
    assert row[3] == pytest.approx(160.0)


def test_bom_csv_export():
    client = TestClient(app)
    response = client.post("/bom/export", json={"grid": _factory(), "currency": "INR", "format": "csv"})
    assert response.status_code == 200
    text = response.text
    assert "cbl-mcc" in text
    assert "TOTALS" in text
    assert "currency=INR" in text


def test_cable_schedule_groups_same_ref():
    item = {
        "element_id": "l1", "element_type": "Line", "catalog_ref": "cbl-x",
        "description": "Cable X", "unit": "meter", "quantity": 100.0,
        "unit_material_cost": 10.0, "unit_installation_cost": 2.0,
        "material_total": 1000.0, "installation_total": 200.0, "line_total": 1200.0,
    }
    bom = {"items": [item, {**item, "element_id": "l2", "quantity": 50.0, "material_total": 500.0}]}
    rows = bom_cable_schedule(bom)
    assert len(rows) == 1
    assert rows[0]["circuits_or_units"] == 2
    assert rows[0]["total_quantity"] == pytest.approx(150.0)
