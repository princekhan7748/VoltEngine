import json
import math
from pathlib import Path

import pytest

from voltengine.cgm.models import VoltGrid
from voltengine.checks.tcc import (
    SUPPORTED_CURVES,
    coordination_report,
    curve_time,
    pickup_secondary_a,
    relay_operating_time,
)

REPO = Path(__file__).resolve().parents[2]
FACTORY = REPO / "examples" / "factory_substation.volt.json"


def _grid_with_relays() -> VoltGrid:
    payload = json.loads(FACTORY.read_text(encoding="utf-8"))
    payload["relays"] = [
        {
            "id": "r-mcc",
            "name": "MCC incomer",
            "bus": "bus-mcc",
            "ct_primary_a": 400.0,
            "ct_secondary_a": 5.0,
            "curve": "iec_very_inverse",
            "pickup_a": 320.0,
            "tms": 0.3,
        },
        {
            "id": "r-lv",
            "name": "LV main",
            "bus": "bus-04kv",
            "ct_primary_a": 2000.0,
            "ct_secondary_a": 5.0,
            "curve": "iec_standard_inverse",
            "pickup_a": 1600.0,
            "tms": 0.5,
        },
    ]
    payload["coordination_pairs"] = [
        {"id": "pair-1", "upstream_relay": "r-lv", "downstream_relay": "r-mcc", "required_cti_s": 0.30}
    ]
    return VoltGrid.model_validate(payload)


def test_iec_standard_inverse_hand_calculation() -> None:
    # t = TMS * 0.14 / (M^0.02 - 1), M = 1000/100 = 10, TMS = 0.5
    expected = 0.5 * 0.14 / (10**0.02 - 1.0)
    assert curve_time("iec_standard_inverse", 10.0, 0.5) == pytest.approx(expected)
    assert curve_time("iec_standard_inverse", 10.0, 0.5) == pytest.approx(1.485, abs=0.01)


def test_ieee_very_inverse_hand_calculation() -> None:
    # IEEE C37.112 very inverse: t = TMS * (19.61 / (M^2 - 1) + 0.491), M = 10, TMS = 0.5
    expected = 0.5 * (19.61 / (10**2 - 1.0) + 0.491)
    assert curve_time("ieee_very_inverse", 10.0, 0.5) == pytest.approx(expected)
    assert curve_time("ieee_very_inverse", 10.0, 0.5) == pytest.approx(0.3445, abs=0.001)


def test_no_trip_at_or_below_pickup() -> None:
    for curve in SUPPORTED_CURVES:
        assert curve_time(curve, 1.0, 0.5) is None
        assert curve_time(curve, 0.8, 0.5) is None


def test_unknown_curve_rejected() -> None:
    with pytest.raises(ValueError):
        curve_time("made_up_curve", 5.0, 0.5)


def test_operating_time_and_secondary_pickup() -> None:
    grid = _grid_with_relays()
    r_mcc = next(r for r in grid.relays if r.id == "r-mcc")
    # 3200 A fault / 320 A pickup = M 10, IEC very inverse TMS 0.3: 0.3*13.5/9 = 0.45 s
    assert relay_operating_time(r_mcc, 3200.0) == pytest.approx(0.45)
    # secondary pickup: 320 * 5/400 = 4 A
    assert pickup_secondary_a(r_mcc) == pytest.approx(4.0)


def test_coordination_report_flags_margin() -> None:
    grid = _grid_with_relays()
    # Fault at bus-mcc: 18.96 kA (factory SC). Downstream r-mcc (VI 320A/0.3):
    # M=59.3 -> t=0.3*13.5/58.3=0.069s. Upstream r-lv (SI 1600A/0.5):
    # M=11.85 -> t=0.5*0.14/(11.85^0.02-1)=1.381s. Margin ~1.31s >= 0.30 -> pass.
    report = coordination_report(grid, {"bus-mcc": 18_963.0, "bus-04kv": 27_013.0})
    assert report["all_pairs_pass"] is True
    pair = report["pairs"][0]
    assert pair["pass"] is True
    assert pair["margin_s"] == pytest.approx(pair["upstream_time_s"] - pair["downstream_time_s"])
    assert pair["margin_s"] >= 0.30
    # Curves are plottable log-log points starting just above pickup.
    curve = report["curves"]["r-mcc"]
    assert curve[0]["current_a"] == pytest.approx(320.0 * 1.05, abs=1.0)
    assert all(math.isfinite(p["time_s"]) and p["time_s"] > 0 for p in curve)


def test_coordination_failure_when_margins_too_small() -> None:
    grid = _grid_with_relays()
    # Make upstream nearly as fast as downstream: tiny TMS standard-inverse.
    grid.relays[1].tms = 0.05
    report = coordination_report(grid, {"bus-mcc": 18_963.0})
    assert report["pairs"][0]["pass"] is False
    assert report["all_pairs_pass"] is False


def test_grid_without_protection_fields_still_parses() -> None:
    payload = json.loads(FACTORY.read_text(encoding="utf-8"))
    payload.pop("relays", None)
    payload.pop("coordination_pairs", None)
    grid = VoltGrid.model_validate(payload)
    assert grid.relays == []
    assert coordination_report(grid)["relays"] == []


def test_relay_referencing_unknown_bus_rejected() -> None:
    payload = json.loads(FACTORY.read_text(encoding="utf-8"))
    payload["relays"] = [{"id": "r-bad", "bus": "bus-nope", "pickup_a": 100.0}]
    with pytest.raises(ValueError):
        VoltGrid.model_validate(payload)
