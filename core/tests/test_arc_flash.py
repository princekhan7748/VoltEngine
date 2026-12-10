"""Tests for the IEEE 1584-2002 arc-flash estimate (checks/arc_flash.py).

These are screening estimates of the 2002 closed-form model, not the
IEEE 1584-2018 revision declared by the pack (see module docstring).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from voltengine.cgm.models import Bus, ShortCircuitBusResult, StudyResults, VoltGrid
from voltengine.checks.arc_flash import arc_flash_estimate, arc_flash_at_buses
from voltengine.solvers.studies import run_short_circuit

EXAMPLES = Path(__file__).parents[2] / "examples"


def test_energy_increases_with_fault_current():
    low = arc_flash_estimate(0.48, 10.0, 0.1)
    high = arc_flash_estimate(0.48, 30.0, 0.1)
    assert high["incident_energy_cal_cm2"] > low["incident_energy_cal_cm2"]


def test_energy_increases_with_clearing_time():
    short = arc_flash_estimate(0.48, 20.0, 0.05)
    long = arc_flash_estimate(0.48, 20.0, 0.2)
    assert long["incident_energy_cal_cm2"] == 4.0 * short["incident_energy_cal_cm2"]
    assert long["arc_duration_s"] == 0.2


def test_energy_decreases_with_distance():
    near = arc_flash_estimate(0.48, 20.0, 0.1, working_distance_mm=300.0)
    far = arc_flash_estimate(0.48, 20.0, 0.1, working_distance_mm=910.0)
    assert far["incident_energy_cal_cm2"] < near["incident_energy_cal_cm2"]


def test_boundary_self_consistency():
    row = arc_flash_estimate(0.48, 20.0, 0.1)
    boundary_mm = row["boundary_distance_m"] * 1000.0
    at_boundary = arc_flash_estimate(
        0.48, 20.0, 0.1, working_distance_mm=boundary_mm
    )
    energy = at_boundary["incident_energy_cal_cm2"]
    assert 1.2 * 0.95 <= energy <= 1.2 * 1.05, energy


def test_sanity_ballpark_480v_20ka_0_1s():
    # 480 V, Ik = 20 kA, t = 0.1 s, d = 455 mm, box, grounded: roughly the
    # 2-15 cal/cm^2 ballpark (actual printed; see module docstring for constants).
    row = arc_flash_estimate(0.48, 20.0, 0.1, electrode_config="box", grounded=True)
    print(f"\nsanity 480 V / 20 kA / 0.1 s / box / grounded: {row['incident_energy_cal_cm2']:.3f} cal/cm^2")
    assert 1.0 <= row["incident_energy_cal_cm2"] <= 15.0, row


def test_arc_flash_at_buses_factory():
    path = EXAMPLES / "factory_substation.volt.json"
    grid = VoltGrid.model_validate(json.loads(path.read_text(encoding="utf-8")))
    result = run_short_circuit(grid)
    assert result.converged, result.messages
    rows = arc_flash_at_buses(grid, result)
    ids = {row["bus_id"] for row in rows}
    assert "bus-04kv" in ids
    row04 = next(row for row in rows if row["bus_id"] == "bus-04kv")
    assert row04["incident_energy_cal_cm2"] > 0.0
    assert row04["boundary_distance_m"] > 0.0


def test_arc_flash_at_buses_missing_duty_excluded():
    grid = VoltGrid(
        id="g",
        buses=[Bus(id="b1", vn_kv=0.4), Bus(id="b2", vn_kv=0.4)],
    )
    sc = StudyResults(
        study="short_circuit",
        converged=True,
        solver="test",
        solver_version="0.0.1",
        short_circuit={"b1": ShortCircuitBusResult(ikss_ka=10.0)},
    )
    rows = arc_flash_at_buses(grid, sc)
    assert [row["bus_id"] for row in rows] == ["b1"]


def test_arc_flash_at_buses_clearing_times():
    grid = VoltGrid(id="g", buses=[Bus(id="b1", vn_kv=0.4)])
    sc = StudyResults(
        study="short_circuit",
        converged=True,
        solver="test",
        solver_version="0.0.1",
        short_circuit={"b1": ShortCircuitBusResult(ikss_ka=10.0)},
    )
    rows = arc_flash_at_buses(grid, sc, clearing_times={"b1": 0.5}, default_time_s=0.2)
    assert rows[0]["arc_duration_s"] == 0.5
    rows = arc_flash_at_buses(grid, sc, clearing_times={}, default_time_s=0.2)
    assert rows[0]["arc_duration_s"] == 0.2
