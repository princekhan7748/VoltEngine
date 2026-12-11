import json
from pathlib import Path

import pytest

from voltengine.cgm.models import VoltGrid

REPO = Path(__file__).resolve().parents[2]
FACTORY = REPO / "examples" / "factory_substation.volt.json"


def _factory() -> dict:
    return json.loads(FACTORY.read_text(encoding="utf-8"))


def test_grid_without_annotations_still_parses() -> None:
    payload = _factory()
    payload.pop("annotations", None)
    grid = VoltGrid.model_validate(payload)
    assert grid.annotations == []


def test_annotations_round_trip() -> None:
    payload = _factory()
    payload["annotations"] = [
        {"id": "note-1", "text": "Check cooler duty", "x": 120.0, "y": 240.0},
        {"id": "note-2", "text": "Future BESS", "x": 480.0, "y": 80.0},
    ]
    grid = VoltGrid.model_validate(payload)
    assert [a.id for a in grid.annotations] == ["note-1", "note-2"]
    dumped = VoltGrid.model_validate(grid.model_dump())
    assert dumped.annotations[0].text == "Check cooler duty"
    assert dumped.annotations[1].x == 480.0


def test_duplicate_annotation_id_rejected() -> None:
    payload = _factory()
    payload["annotations"] = [
        {"id": "note-1", "text": "one", "x": 0.0, "y": 0.0},
        {"id": "note-1", "text": "two", "x": 0.0, "y": 0.0},
    ]
    with pytest.raises(ValueError):
        VoltGrid.model_validate(payload)
