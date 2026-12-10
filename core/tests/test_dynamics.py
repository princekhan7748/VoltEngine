"""Classical-model transient stability (solvers/dynamics.py): RMS swing model."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from voltengine.cgm.models import VoltGrid
from voltengine.solvers.dynamics import simulate_transient_stability

REPO = Path(__file__).resolve().parents[2]
FACTORY = REPO / "examples" / "factory_substation.volt.json"


def _smib_grid(gen_p_mw: float = 50.0) -> VoltGrid:
    """Single machine infinite bus: gen -- line -- infinite bus, small load."""
    return VoltGrid.model_validate(
        {
            "id": "smib",
            "frequency_hz": 50,
            "buses": [
                {"id": "bus-gen", "vn_kv": 11.0},
                {"id": "bus-grid", "vn_kv": 11.0},
            ],
            "external_grids": [
                {"id": "grid", "bus": "bus-grid", "vm_pu": 1.0, "va_degree": 0.0}
            ],
            "lines": [
                {
                    "id": "line-1",
                    "from_bus": "bus-gen",
                    "to_bus": "bus-grid",
                    "length_km": 10.0,
                    "r_ohm_per_km": 0.01,
                    "x_ohm_per_km": 0.1,
                    "max_i_ka": 1.0,
                }
            ],
            "loads": [{"id": "load-1", "bus": "bus-gen", "p_mw": 5.0, "q_mvar": 2.0}],
            "generators": [
                {"id": "gen-1", "bus": "bus-gen", "p_mw": gen_p_mw, "sn_mva": 100.0, "vm_pu": 1.0}
            ],
        }
    )


def test_smib_no_fault_delta_stays_bounded():
    grid = _smib_grid()
    res = simulate_transient_stability(
        grid,
        machine_params={"gen-1": {"H": 5.0, "D": 0.01}},
        events=[],
        t_end_s=2.0,
        dt_s=0.01,
    )
    assert res["stable"], res["messages"]
    delta = np.array(res["machines"]["gen-1"]["delta_deg"])
    assert float(np.max(np.abs(delta - delta[0]))) < 10.0


def test_smib_fault_excursions_grow():
    grid = _smib_grid()
    events = [
        {"time_s": 0.1, "clear_time_s": 0.25, "bus": "bus-gen", "impedance_pu": 0.05}
    ]
    res = simulate_transient_stability(grid, events=events, t_end_s=2.0, dt_s=0.01)
    delta = np.array(res["machines"]["gen-1"]["delta_deg"])
    assert float(np.max(np.abs(delta - delta[0]))) > 5.0


def test_smib_severe_fault_loss_of_synchronism():
    grid = _smib_grid()
    events = [
        {"time_s": 0.1, "clear_time_s": 0.6, "bus": "bus-gen", "impedance_pu": 0.01}
    ]
    res = simulate_transient_stability(grid, events=events, t_end_s=3.0, dt_s=0.01)
    assert (not res["stable"]) or res["loss_of_synchronism"]


def test_no_generators_graceful_message():
    grid = VoltGrid.model_validate(
        {
            "id": "nosync",
            "buses": [{"id": "b", "vn_kv": 11.0}],
            "external_grids": [
                {"id": "grid", "bus": "b", "vm_pu": 1.0, "s_sc_max_mva": 250.0}
            ],
            "loads": [{"id": "l", "bus": "b", "p_mw": 1.0}],
        }
    )
    res = simulate_transient_stability(grid)
    assert not res["stable"]
    assert res["machines"] == {}
    assert res["t"] == []
    assert res["messages"]


def test_factory_no_synchronous_generators():
    grid = VoltGrid.model_validate(json.loads(FACTORY.read_text(encoding="utf-8")))
    res = simulate_transient_stability(grid)
    assert not res["stable"]
    assert res["machines"] == {}
    assert res["messages"]
