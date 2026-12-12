from __future__ import annotations

import math

import pytest

from voltengine.solvers.layout import apply_layout, auto_layout
from voltengine.solvers.raw_import import load_raw_file, parse_raw_text

RAW_TEXT = """Minimal test network
Handcrafted PSS/E RAW v36-like case
Case 1
0
101,'HV',11.0,1,0,0,1.02,0,1,1,1,1,1
102,'LV',0.4,2,0,0,0.98,0,1,1,1,1,1
Q
1
102,'LOAD1',1,1,1,25.0,8.0,0,0,0,0,1,1.0,0
Q
3
101,'SWINGGEN',1,0,50.0,10.0,20.0,-20.0,1.02,101,10.0,0,0,0,0.1,1.0,1,0,0,0.95
Q
4
101,102,'L1',0.01,0.02,0.0003,19.0525588,0,0,0,0,1,1,2.0
Q
5
101,102,0,'T1',1,1,1,0,0,1,'TR1',1,1,1.0,2,1.0,3,1.0,4,1.0,'YG',1.0
101,102,0,'T1',1,1,1,0,0,1,'TR1',1,1,1.0,2,1.0,3,1.0,4,1.0,1.05,11.0,0.0
0,0,0,'',0,0,0,0,0,1,'',0,0,0,0,0,0,0,0,0,0,0
0.01,0.05,1.0,0,0,0,0,0,0,0,0,1,'TR1',1
Q
9
999,'FAKE',1
Q
0
"""

SLACK_RAW_TEXT = """Slack generator case
Handcrafted PSS/E RAW
Case 2
0
201,'ONLY',11.0,4,0,0,1.0,0,1,1,1,1,1
Q
3
201,'SLACKGEN',1,0,10.0,2.0,5.0,-5.0,1.01,201,2.0,0,0,0,0.1,1.0,1,0,0,0.9
Q
0
"""

PSSE_STYLE_RAW_TEXT = """@!IC,SBASE,REV,XFRRAT,NXFRAT,BASFRQ
0,  100.00, 36,     0,     1, 60.00
PSS(R)E PROGRAM APPLICATION GUIDE EXAMPLE
BASE CASE INCLUDING SEQUENCE DATA
0 / END OF SYSTEM-WIDE DATA, BEGIN BUS DATA
101,'HV',11.0,3,0,0,1.02,0,1,1,1,1,1
102,'LV',0.4,1,0,0,0.98,0,1,1,1,1,1
Q
0 / END OF BUS DATA, BEGIN LOAD DATA
102,'LOAD1',1,1,1,25.0,8.0,0,0,0,0,1,1.0,0
Q
0 / END OF LOAD DATA, BEGIN FIXED SHUNT DATA
102,'1 ',1,0.5,2.0,'SH1'
Q
0 / END OF FIXED SHUNT DATA, BEGIN VOLTAGE DROOP CONTROL DATA
102,1,1.0
Q
0 / END OF VOLTAGE DROOP CONTROL DATA, BEGIN GENERATOR DATA
101,'1 ',258.0,103.0,600.0,-100.0,1.02,101,0,1000.0,0.01,0.3,0,0,1.0,1
Q
0 / END OF GENERATOR DATA, BEGIN BRANCH DATA
101,102,'1 ',0.01,0.02,0.0003,'',19.0525588,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,2.0
Q
0 / END OF BRANCH DATA, BEGIN TRANSFORMER DATA
101,102,0,'1 ',1,1,1,0,0,1,'TR1',1,1,1.0,0,1.0,0,1.0,0,''
0.01,0.05,1.0,0,0,0,0,0,0,0,0
1.0,0,0,1.0
1.0,0,0,1.0
Q
0 / END OF TRANSFORMER DATA, BEGIN AREA DATA
1,'AREA1',0,0,0,0,0,0,0,0
Q
0 / END OF AREA DATA
Q
"""


def test_parse_raw_text_minimal_network():
    grid, info = parse_raw_text(RAW_TEXT)

    assert [bus.id for bus in grid.buses] == ["bus-101", "bus-102"]
    assert [bus.name for bus in grid.buses] == ["HV", "LV"]
    assert [bus.vn_kv for bus in grid.buses] == [11.0, 0.4]

    assert len(grid.transformers) == 1
    trafo = grid.transformers[0]
    assert trafo.hv_bus == "bus-101"
    assert trafo.lv_bus == "bus-102"
    assert trafo.sn_mva == pytest.approx(1.0)
    assert trafo.vk_percent == pytest.approx(5.0)
    assert trafo.vkr_percent == pytest.approx(1.0)
    assert trafo.vector_group == "Dyn11"
    assert trafo.tap_pos == 1
    assert trafo.tap_step_percent == pytest.approx(5.0)

    assert len(grid.loads) == 1
    load = grid.loads[0]
    assert load.bus == "bus-102"
    assert load.p_mw == pytest.approx(0.25)
    assert load.q_mvar == pytest.approx(0.08)
    assert load.in_service is True

    assert len(grid.external_grids) == 1
    ext = grid.external_grids[0]
    assert ext.bus == "bus-101"
    assert ext.vm_pu == pytest.approx(1.02)
    assert ext.s_sc_max_mva == pytest.approx(10.0)
    assert grid.generators == []

    assert len(grid.lines) == 1
    line = grid.lines[0]
    assert line.length_km == pytest.approx(2.0)
    assert line.r_ohm_per_km == pytest.approx(0.00605)
    assert line.x_ohm_per_km == pytest.approx(0.0121)
    assert line.max_i_ka == pytest.approx(1.0)
    expected_c = (0.0003 / 1.21) / (2.0 * math.pi * 50.0) * 1e9 / 2.0
    assert line.c_nf_per_km == pytest.approx(expected_c)

    assert info["skipped_sections"][9] == 1
    assert any("vector group" in warning.lower() for warning in info["warnings"])
    assert any("s_sc_max_mva estimated" in warning for warning in info["warnings"])


def test_parse_raw_text_slack_generator_bus_type():
    grid, _info = parse_raw_text(SLACK_RAW_TEXT)

    assert grid.external_grids == []
    assert len(grid.generators) == 1
    generator = grid.generators[0]
    assert generator.bus == "bus-201"
    assert generator.slack is True
    assert generator.p_mw == pytest.approx(0.1)
    assert generator.sn_mva == pytest.approx(2.0)
    assert generator.vm_pu == pytest.approx(1.01)


def test_parse_raw_text_psse_sequential_style():
    grid, info = parse_raw_text(PSSE_STYLE_RAW_TEXT)

    assert [bus.id for bus in grid.buses] == ["bus-101", "bus-102"]
    assert len(grid.loads) == 1
    assert grid.loads[0].bus == "bus-102"
    assert grid.loads[0].p_mw == pytest.approx(25.0)
    assert len(grid.shunts) == 1
    assert grid.shunts[0].bus == "bus-102"
    assert grid.shunts[0].p_mw == pytest.approx(0.5)
    assert grid.shunts[0].q_mvar == pytest.approx(-2.0)
    assert len(grid.external_grids) == 1
    assert grid.external_grids[0].bus == "bus-101"
    assert grid.generators == []
    assert len(grid.lines) == 1
    assert len(grid.transformers) == 1
    assert grid.transformers[0].vector_group == "Dyn11"
    assert grid.transformers[0].sn_mva == pytest.approx(1.0)
    assert grid.transformers[0].vk_percent == pytest.approx(5.0990195)
    assert grid.transformers[0].vkr_percent == pytest.approx(1.0)
    skipped = sum(info["skipped_sections"].values())
    assert skipped >= 2


def test_load_raw_file(tmp_path):
    path = tmp_path / "mini.raw"
    path.write_text(RAW_TEXT, encoding="utf-8")

    grid, info = load_raw_file(path)

    assert grid.id == "mini"
    assert len(grid.buses) == 2
    assert info["skipped_sections"][9] == 1


def test_auto_layout_is_complete_deterministic_and_ranked():
    grid, _info = parse_raw_text(RAW_TEXT)

    first = auto_layout(grid)
    second = auto_layout(grid)

    assert first == second
    assert set(first) == {element.id for element in grid.all_elements()}
    assert first["bus-101"]["x"] == pytest.approx(100.0)
    assert first["bus-102"]["x"] == pytest.approx(360.0)
    assert first["bus-101"]["x"] < first["bus-102"]["x"]
    assert first["bus-101"]["y"] == pytest.approx(100.0)
    assert first["bus-102"]["y"] == pytest.approx(100.0)

    load = grid.loads[0]
    assert first[load.id]["x"] == pytest.approx(450.0)
    assert first[load.id]["y"] == pytest.approx(100.0)


def test_apply_layout_sets_node_and_edge_coordinates():
    grid, _info = parse_raw_text(RAW_TEXT)
    layout = auto_layout(grid)

    result = apply_layout(grid, layout)

    assert result is grid
    bus_hv = grid.buses[0]
    assert bus_hv.layout.x == pytest.approx(100.0)
    assert bus_hv.layout.y == pytest.approx(100.0)
    trafo = grid.transformers[0]
    assert trafo.layout.x == pytest.approx(layout[trafo.id]["x"])
    assert trafo.layout.y == pytest.approx(layout[trafo.id]["y"])
    line = grid.lines[0]
    assert len(line.layout.waypoints) == 1
    assert line.layout.waypoints[0].x == pytest.approx(layout[line.id]["x"])
    assert line.layout.waypoints[0].y == pytest.approx(layout[line.id]["y"])
    assert grid.loads[0].layout.x == pytest.approx(450.0)
