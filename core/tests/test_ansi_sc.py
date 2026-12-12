"""ANSI C37 symmetrical fault path (solvers/ansi_sc.py)."""

import json
from pathlib import Path

import pytest

from voltengine.cgm.models import VoltGrid
from voltengine.packs.loader import load_pack
from voltengine.solvers.studies import run_short_circuit

REPO = Path(__file__).resolve().parents[2]
FACTORY = REPO / "examples" / "factory_substation.volt.json"


def _single_bus_grid() -> VoltGrid:
    return VoltGrid.model_validate({
        "id": "ansi-hand",
        "name": "ANSI hand calc",
        "buses": [{"id": "bus-11kv", "name": "11 kV", "vn_kv": 11.0}],
        "external_grids": [{
            "id": "grid", "name": "Grid", "bus": "bus-11kv", "vm_pu": 1.0,
            "s_sc_max_mva": 250.0, "s_sc_min_mva": 150.0,
            "rx_max": 0.1, "rx_min": 0.1,
        }],
    })


def test_ansi_hand_calculation():
    # Ik = S''k / (sqrt(3) * Un) with no c-factor (ANSI prefault = nominal):
    # 250 / (sqrt(3) * 11) = 13.122 kA.
    result = run_short_circuit(_single_bus_grid(), standard="ANSI_C37")
    assert result.converged, result.messages
    assert result.solver.startswith("ANSI")
    duty = result.short_circuit["bus-11kv"]
    assert duty.ikss_ka == pytest.approx(13.122, abs=0.01)
    assert duty.ip_ka is not None and duty.ip_ka > duty.ikss_ka
    assert duty.ith_ka is not None and duty.ith_ka > duty.ikss_ka  # A6: thermal duty with DC decay
    assert duty.interrupting_ka is not None and duty.interrupting_ka > 0
    assert duty.local_generation_fraction == pytest.approx(0.0, abs=1e-9)  # remote source only


def test_ansi_dispatch_via_pack_rules():
    grid = VoltGrid.model_validate(json.loads(FACTORY.read_text(encoding="utf-8")))
    pack = load_pack("pack-ansi-us", REPO / "standards")
    assert pack.rules["short_circuit"]["standard"] == "ANSI_C37"
    result = run_short_circuit(grid, rules=pack.rules)
    assert result.converged, result.messages
    assert result.solver.startswith("ANSI")
    # At the 11 kV infeed bus the ANSI duty is the source duty itself.
    assert result.short_circuit["bus-11kv"].ikss_ka == pytest.approx(13.122, abs=0.05)


def test_ansi_lv_duty_below_iec_max():
    grid = VoltGrid.model_validate(json.loads(FACTORY.read_text(encoding="utf-8")))
    ansi = run_short_circuit(grid, standard="ANSI_C37")
    iec = run_short_circuit(grid)  # IEC 60909 max case (cmax raises LV duty)
    assert ansi.converged and iec.converged
    assert ansi.short_circuit["bus-04kv"].ikss_ka < iec.short_circuit["bus-04kv"].ikss_ka
    assert ansi.short_circuit["bus-04kv"].ikss_ka > 10.0  # still plausible


def test_ansi_rejects_single_phase_fault():
    result = run_short_circuit(_single_bus_grid(), standard="ANSI_C37", fault="1ph")
    assert not result.converged
    assert any("three-phase" in message for message in result.messages)


def test_ansi_requires_source_data():
    grid = VoltGrid.model_validate({
        "id": "ansi-nosource",
        "buses": [{"id": "bus-11kv", "name": "11 kV", "vn_kv": 11.0}],
        "external_grids": [{"id": "grid", "name": "Grid", "bus": "bus-11kv"}],
    })
    result = run_short_circuit(grid, standard="ANSI_C37")
    assert not result.converged
    assert any("s_sc_max_mva" in message for message in result.messages)
