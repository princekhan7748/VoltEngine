"""Tests for the VoltEngine SDK facade, grid compare, and xlsx export."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from voltengine.cgm.models import Load, VoltGrid
from voltengine.reporting.compare import compare_grids
from voltengine.reporting.results_export import export_results_xlsx, results_to_rows
from voltengine.sdk import bom, load_flow, open_grid, save_grid, short_circuit

EXAMPLES = Path(__file__).parents[2] / "examples"
FACTORY = EXAMPLES / "factory_substation.volt.json"
OVERLOADED = EXAMPLES / "overloaded_feeder.volt.json"


def _load_example_dict() -> dict:
    return json.loads(FACTORY.read_text(encoding="utf-8"))


class TestSDK:
    def test_open_grid_from_path_and_dict(self):
        grid = open_grid(FACTORY)
        assert grid.id == "factory-substation"
        assert len(grid.buses) == 3
        assert isinstance(open_grid(_load_example_dict()), VoltGrid)

    def test_load_flow_on_factory_path_converged(self):
        result = load_flow(FACTORY)
        assert result.converged, result.messages
        assert result.solver == "pandapower"
        assert set(result.buses) == {b.id for b in open_grid(FACTORY).buses}

    def test_load_flow_with_pack_rules(self):
        result = load_flow(FACTORY, pack_id="pack-iec-global")
        assert result.converged, result.messages
        assert result.pack_id == "pack-iec-global"
        assert result.pack_version == "1.0.0"

    def test_short_circuit_iec_with_bd_pack(self):
        result = short_circuit(
            FACTORY, pack_id="pack-bd-bnbc", standard="IEC", fault="3ph", case="max"
        )
        assert result.study == "short_circuit"
        assert "IEC" in result.solver
        assert result.converged, result.messages

    def test_short_circuit_from_dict(self):
        result = short_circuit(_load_example_dict(), pack_id="pack-iec-global", standard="IEC")
        assert result.converged, result.messages

    def test_save_grid_roundtrip(self):
        grid = open_grid(FACTORY)
        saved = save_grid(grid, Path(__file__).with_name("tmp_roundtrip.volt.json"))
        assert saved.exists()
        assert open_grid(saved).id == "factory-substation"
        saved.unlink()

    def test_bom_default_currency_from_pack(self):
        report = bom(FACTORY, pack_id="pack-iec-global")
        assert report["currency"] == "USD"
        assert report["pack_id"] == "pack-iec-global"
        assert report["totals"]["grand_total"] == 66540.0

    def test_bom_explicit_currency(self):
        report = bom(FACTORY, pack_id="pack-bd-bnbc", currency="BDT")
        assert report["currency"] == "BDT"


class TestCompare:
    def test_factory_vs_overloaded_changed_loads(self):
        diff = compare_grids(open_grid(FACTORY), open_grid(OVERLOADED))
        changed = {d["id"]: d for d in diff["changed"].get("loads", [])}
        assert "load-main" in changed
        assert changed["load-main"]["fields"]["p_mw"] == {"from": 0.35, "to": 0.85}
        assert "load-mcc" in changed
        assert changed["load-mcc"]["fields"]["p_mw"] == {"from": 0.25, "to": 0.55}
        assert diff["summary"]["total_changed"] >= 2

    def test_layout_only_change_ignored(self):
        a = open_grid(FACTORY)
        b = open_grid(FACTORY)
        b.buses[0].layout.x = 999.0
        diff = compare_grids(a, b)
        assert diff["changed"] == {}
        assert diff["summary"]["total_changed"] == 0

    def test_layout_only_change_included_when_flag_off(self):
        a = open_grid(FACTORY)
        b = open_grid(FACTORY)
        b.buses[0].layout.x = 999.0
        diff = compare_grids(a, b, ignore_layout=False)
        assert "buses" in diff["changed"]
        assert diff["summary"]["total_changed"] == 1

    def test_added_element_detected(self):
        a = open_grid(FACTORY)
        b = open_grid(FACTORY)
        b.loads.append(Load(id="load-extra", bus="bus-mcc", p_mw=0.1, q_mvar=0.05))
        diff = compare_grids(a, b)
        assert diff["added"]["loads"] == ["load-extra"]
        assert diff["summary"]["total_added"] == 1

    def test_removed_and_unchanged_grid(self):
        diff = compare_grids(open_grid(FACTORY), open_grid(FACTORY))
        assert diff["summary"] == {"total_added": 0, "total_removed": 0, "total_changed": 0}


class TestResultsExport:
    def test_results_to_rows_shapes(self):
        grid = open_grid(OVERLOADED)
        lf = load_flow(grid, pack_id="pack-iec-global")
        sc = short_circuit(grid, pack_id="pack-iec-global", standard="IEC")
        rows = results_to_rows({"lf": lf, "sc": sc})
        assert set(rows) == {"buses_LF", "lines_LF", "transformers_LF", "buses_SC"}
        assert {r["id"] for r in rows["buses_LF"]} == {b.id for b in grid.buses}
        assert {r["id"] for r in rows["lines_LF"]} == {l.id for l in grid.lines}
        assert {r["id"] for r in rows["buses_SC"]} == {b.id for b in grid.buses}

    def test_export_xlsx_sheets_and_violations(self, tmp_path):
        grid = open_grid(OVERLOADED)
        lf = load_flow(grid, pack_id="pack-iec-global")
        sc = short_circuit(grid, pack_id="pack-iec-global", standard="IEC")
        out = export_results_xlsx(grid, {"lf": lf, "sc": sc}, tmp_path / "sophi.xlsx")
        assert out.exists()
        wb = load_workbook(out)
        names = set(wb.sheetnames)
        assert {"buses_LF", "lines_LF", "transformers_LF", "buses_SC", "violations", "summary"} <= names
        ws = wb["violations"]
        records = list(ws.iter_rows(values_only=True))
        header = records[0]
        body = [dict(zip(header, r)) for r in records[1:] if any(v is not None for v in r)]
        thermal = [r for r in body if "thermal" in str(r.get("rule", "")).lower()]
        assert thermal, body
        summary = wb["summary"]
        values = [v for row in summary.iter_rows(values_only=True) for v in row if v is not None]
        assert grid.id in values
        assert "lf" in values and "sc" in values

    def test_freeze_and_autofilter(self, tmp_path):
        grid = open_grid(FACTORY)
        lf = load_flow(grid)
        out = export_results_xlsx(grid, {"lf": lf}, tmp_path / "fmt.xlsx")
        wb = load_workbook(out)
        ws = wb["buses_LF"]
        assert ws.freeze_panes == "A2"
        assert ws.auto_filter.ref is not None

    def test_export_from_path_grid(self, tmp_path):
        out = export_results_xlsx(open_grid(FACTORY), {"lf": load_flow(FACTORY)}, tmp_path / "p.xlsx")
        assert out.exists()
