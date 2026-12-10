import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from voltengine.cgm.models import VoltGrid
from voltengine.packs.loader import load_pack
from voltengine.solvers.studies import run_load_flow
from voltengine.api.app import app

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "examples" / "overloaded_feeder.volt.json"


def example_grid():
    return VoltGrid.model_validate(json.loads(EXAMPLE.read_text(encoding="utf-8")))


def test_overloaded_example_load_flow():
    grid = example_grid()
    pack = load_pack("pack-iec-global", REPO / "standards")
    result = run_load_flow(grid, rules=pack.rules)
    assert result.converged, result.messages
    assert result.transformers["tr-1"].loading_percent > 100
    critical_thermal = [
        v for v in result.violations
        if v.rule == "load_flow.thermal_loading_percent"
        and v.severity == "critical"
        and v.element in ("tr-1", "cbl-mcc")
    ]
    assert len(critical_thermal) >= 1


def test_overloaded_example_api():
    client = TestClient(app)
    grid = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    resp = client.post("/studies/load-flow", json={"grid": grid, "pack_id": "pack-iec-global"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["violations"]
    assert any(
        v["severity"] == "critical" for v in data["violations"]
    )
