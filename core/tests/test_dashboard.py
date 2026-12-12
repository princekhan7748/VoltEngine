"""E4 compliance dashboard core tests (deterministic example grids + packs)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from voltengine.cgm.models import BranchResult, BusResult, StudyResults, VoltGrid
from voltengine.packs.loader import load_pack
from voltengine.reporting import dashboard as dashboard_module
from voltengine.reporting.dashboard import build_dashboard

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "examples"


def _grid(name):
    return VoltGrid.model_validate(json.loads((EXAMPLES / name).read_text(encoding="utf-8")))


def _factory():
    return _grid("factory_substation.volt.json")


def _overloaded():
    return _grid("overloaded_feeder.volt.json")


def _pack(pack_id):
    return load_pack(pack_id, REPO / "standards")


def _by_id(dashboard):
    return {check["id"]: check for check in dashboard["checks"]}


def _ids(dashboard):
    return [check["id"] for check in dashboard["checks"]]


def _total_load_kw(grid):
    return sum(
        load.p_mw * (load.scaling if load.scaling is not None else 1.0)
        for load in grid.loads
        if load.in_service
    ) * 1000


def _stub_lf(transformer_loading=95.0):
    return StudyResults(
        study="load_flow",
        converged=True,
        solver="stub",
        solver_version="0",
        buses={
            "bus-11kv": BusResult(vm_pu=1.0, va_degree=0.0),
            "bus-04kv": BusResult(vm_pu=1.01, va_degree=0.0),
        },
        transformers={
            "tr-1": BranchResult(
                loading_percent=transformer_loading,
                i_ka=0.0,
                p_from_mw=0.0,
                q_from_mvar=0.0,
                p_to_mw=0.0,
                q_to_mvar=0.0,
            )
        },
    )


def test_factory_iec_dashboard():
    pack = _pack("pack-iec-global")
    dashboard = build_dashboard(_factory(), pack)
    by_id = _by_id(dashboard)

    assert dashboard["pack_id"] == "pack-iec-global"
    assert dashboard["pack_version"] == pack.version
    assert by_id["model.topology"]["status"] == "pass"
    assert by_id["model.topology"]["value"] == 0
    assert by_id["model.topology"]["limit"] == 0
    assert "load_flow.bus_voltage" in by_id
    assert _ids(dashboard) == [
        "model.topology",
        "load_flow.bus_voltage",
        "load_flow.thermal",
        "load_flow.voltage_drop",
        "short_circuit.breaker_duty",
        "trigger.substation_sizing_reserve",
        "protection.coordination",
        "harmonics.thd",
        "arc_flash.limits",
    ]
    for check in dashboard["checks"]:
        assert set(check) == {
            "id", "label", "category", "status", "detail",
            "reference", "element", "value", "limit",
        }
        assert check["status"] in {"pass", "fail", "warning", "not_evaluated"}
    assert dashboard["counts"]["total"] == len(dashboard["checks"])
    assert (
        dashboard["counts"]["pass"]
        + dashboard["counts"]["fail"]
        + dashboard["counts"]["warning"]
        + dashboard["counts"]["not_evaluated"]
        == dashboard["counts"]["total"]
    )
    assert dashboard["counts"] == {
        "pass": 6, "fail": 0, "warning": 0, "not_evaluated": 3, "total": 9,
    }
    assert dashboard["overall"] == "not_evaluated"
    assert dashboard["overall"] in {"pass", "warning", "fail", "not_evaluated"}
    assert "pack-iec-global" in dashboard["summary"][0]
    assert by_id["short_circuit.breaker_duty"]["status"] == "pass"
    assert by_id["trigger.substation_sizing_reserve"]["status"] == "pass"
    assert "1.000" in by_id["load_flow.bus_voltage"]["detail"]


def test_factory_bnbc_substation_trigger_warning():
    grid = _factory()
    pack = _pack("pack-bd-bnbc")
    total_kw = _total_load_kw(grid)
    assert total_kw == pytest.approx(600.0)

    dashboard = build_dashboard(grid, pack)
    by_id = _by_id(dashboard)

    assert "trigger.substation_review_above_50kw" in by_id
    if total_kw > 50:
        trigger = by_id["trigger.substation_review_above_50kw"]
        assert trigger["status"] == "warning"
        assert "50" in trigger["detail"]
        assert "600" in trigger["detail"]
        assert trigger["reference"]
    else:
        assert by_id["trigger.substation_review_above_50kw"]["status"] == "pass"
        assert "Not triggered" in by_id["trigger.substation_review_above_50kw"]["detail"]

    assert by_id["earthing.documented_limits"]["status"] == "not_evaluated"
    assert "building <=" in by_id["earthing.documented_limits"]["detail"]
    assert "1" in by_id["earthing.documented_limits"]["detail"]
    assert "Earthing study" in by_id["earthing.documented_limits"]["detail"]
    assert _ids(dashboard) == [
        "model.topology",
        "load_flow.bus_voltage",
        "load_flow.thermal",
        "load_flow.voltage_drop",
        "short_circuit.breaker_duty",
        "trigger.substation_review_above_50kw",
        "earthing.documented_limits",
        "protection.coordination",
        "harmonics.thd",
        "arc_flash.limits",
    ]
    assert dashboard["overall"] == "warning"
    assert dashboard["counts"] == {
        "pass": 5, "fail": 0, "warning": 1, "not_evaluated": 4, "total": 10,
    }
    assert "pack-bd-bnbc" in dashboard["summary"][0]


def test_custom_pack_stub_triggers():
    pack = SimpleNamespace(
        id="pack-custom-stub",
        version="0.1",
        rules={
            "conditional_triggers": [
                {
                    "id": "unsupported_one",
                    "description": "Unsupported condition",
                    "condition": "voltage_kv > 11",
                    "check": "transformer_loading_percent <= 80",
                    "severity": "warning",
                    "reference": "REF-UNSUPPORTED",
                },
                {
                    "id": "trafo_margin",
                    "description": "Transformer margin",
                    "condition": "total_load_kw > 50",
                    "check": "transformer_loading_percent <= 80",
                    "severity": "warning",
                    "reference": "REF-MARGIN",
                },
                {
                    "id": "trafo_critical",
                    "description": "Transformer critical",
                    "condition": "total_load_kw >= 50",
                    "check": "transformer_loading_percent <= 80.0",
                    "severity": "critical",
                    "reference": "REF-CRITICAL",
                },
                {
                    "id": "never_triggered",
                    "description": "Never triggered",
                    "condition": "total_load_kw > 100000",
                    "check": "transformer_loading_percent <= 80",
                    "severity": "warning",
                    "reference": "REF-NEVER",
                },
                {
                    "id": "unknown_check",
                    "description": "Unknown check",
                    "condition": "total_load_kw > 50",
                    "check": "some_other_metric <= 3",
                    "severity": "warning",
                    "reference": "REF-UNKNOWN",
                },
            ]
        },
    )
    dashboard = build_dashboard(_factory(), pack, lf=_stub_lf(95.0), run_sc=False)
    by_id = _by_id(dashboard)

    unsupported = by_id["trigger.unsupported_one"]
    assert unsupported["status"] == "not_evaluated"
    assert "condition not evaluable by dashboard" in unsupported["detail"]
    assert unsupported["reference"] == "REF-UNSUPPORTED"

    margin = by_id["trigger.trafo_margin"]
    assert margin["status"] == "warning"
    assert margin["value"] == pytest.approx(95.0)
    assert margin["limit"] == pytest.approx(80.0)
    assert margin["element"] == "tr-1"

    critical = by_id["trigger.trafo_critical"]
    assert critical["status"] == "fail"
    assert critical["element"] == "tr-1"

    never = by_id["trigger.never_triggered"]
    assert never["status"] == "pass"
    assert "Not triggered" in never["detail"]
    assert "600" in never["detail"]

    unknown = by_id["trigger.unknown_check"]
    assert unknown["status"] == "not_evaluated"
    assert "check expression not evaluable" in unknown["detail"]

    assert dashboard["overall"] == "fail"
    assert dashboard["pack_id"] == "pack-custom-stub"


def test_no_pack_bus_voltage_not_evaluated():
    dashboard = build_dashboard(_factory(), None, lf=_stub_lf(50.0), run_sc=False)
    by_id = _by_id(dashboard)

    assert dashboard["pack_id"] is None
    assert dashboard["pack_version"] is None
    assert "no pack" in dashboard["summary"][0]
    assert by_id["load_flow.bus_voltage"]["status"] == "not_evaluated"
    assert by_id["load_flow.thermal"]["status"] == "not_evaluated"
    assert by_id["load_flow.voltage_drop"]["status"] == "not_evaluated"
    assert by_id["model.topology"]["status"] == "pass"
    assert "protection.coordination" not in by_id
    assert "harmonics.thd" not in by_id
    assert "arc_flash.limits" not in by_id
    assert "earthing.documented_limits" not in by_id
    assert not any(check_id.startswith("trigger.") for check_id in by_id)
    assert dashboard["counts"]["total"] == len(dashboard["checks"])


def test_study_failures_become_not_evaluated(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("solver exploded")

    monkeypatch.setattr(dashboard_module, "run_load_flow", boom)
    monkeypatch.setattr(dashboard_module, "run_short_circuit", boom)

    dashboard = build_dashboard(_factory(), _pack("pack-iec-global"))
    by_id = _by_id(dashboard)

    assert by_id["model.topology"]["status"] == "pass"
    assert by_id["load_flow.bus_voltage"]["status"] == "not_evaluated"
    assert "solver exploded" in by_id["load_flow.bus_voltage"]["detail"]
    assert by_id["load_flow.thermal"]["status"] == "not_evaluated"
    assert by_id["short_circuit.breaker_duty"]["status"] == "not_evaluated"
    assert "solver exploded" in by_id["short_circuit.breaker_duty"]["detail"]


def test_overloaded_iec_fails_voltage_and_thermal():
    dashboard = build_dashboard(_overloaded(), _pack("pack-iec-global"))
    by_id = _by_id(dashboard)

    assert dashboard["overall"] == "fail"
    assert dashboard["counts"]["fail"] >= 1
    assert by_id["load_flow.bus_voltage"]["status"] == "fail"
    assert by_id["load_flow.thermal"]["status"] == "fail"
    assert by_id["load_flow.voltage_drop"]["status"] == "warning"
    assert by_id["model.topology"]["status"] == "fail"
    assert dashboard["counts"] == {
        "pass": 1, "fail": 3, "warning": 2, "not_evaluated": 3, "total": 9,
    }
    assert dashboard["counts"]["total"] == len(dashboard["checks"])
