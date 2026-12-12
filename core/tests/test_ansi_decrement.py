"""A6: ANSI C37.010 decrement / interrupting duty + thermal ith."""

import math

import pytest
from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.cgm.models import VoltGrid
from voltengine.solvers.ansi_sc import _machine_decrement, run_ansi_short_circuit

client = TestClient(app)


def test_machine_decrement_monotonic():
    assert _machine_decrement(0.0) == pytest.approx(1.0)
    assert _machine_decrement(0.05) < 1.0
    assert _machine_decrement(0.5) < _machine_decrement(0.05) > 0.62


def _remote_only():
    return VoltGrid.model_validate(
        {
            "id": "ansi-remote",
            "frequency_hz": 60,
            "buses": [{"id": "B1", "vn_kv": 11.0}],
            "external_grids": [
                {"id": "EG", "bus": "B1", "vm_pu": 1.0, "s_sc_max_mva": 250.0, "rx_max": 0.1}
            ],
        }
    )


def _machine_only():
    return VoltGrid.model_validate(
        {
            "id": "ansi-machine",
            "frequency_hz": 60,
            "buses": [{"id": "B1", "vn_kv": 11.0}],
            "generators": [
                {"id": "G1", "bus": "B1", "p_mw": 10.0, "vm_pu": 1.0, "sn_mva": 12.5, "xdss_pu": 0.15}
            ],
        }
    )


def test_remote_only_no_decrement():
    out = run_ansi_short_circuit(_remote_only())
    row = out.short_circuit["B1"]
    assert row.ikss_ka == pytest.approx(250 / (math.sqrt(3) * 11), rel=1e-6)
    assert row.local_generation_fraction == pytest.approx(0.0, abs=1e-9)
    # Interrupting = Ik * asymmetry factor only (X/R = 10 from rx_max).
    ta = 10 / (2 * math.pi * 60)
    asym = math.sqrt(1 + 2 * math.exp(-2 * (3 / 60) / ta))
    assert row.interrupting_ka == pytest.approx(row.ikss_ka * asym, rel=1e-9)
    assert row.ith_ka > row.ikss_ka  # DC offset adds thermal duty


def test_machine_only_full_decrement():
    out = run_ansi_short_circuit(_machine_only(), contact_parting_cycles=3.0)
    row = out.short_circuit["B1"]
    assert row.local_generation_fraction == pytest.approx(1.0, abs=1e-6)
    ta = 10 / (2 * math.pi * 60)  # documented default X/R = 10 for machines
    asym = math.sqrt(1 + 2 * math.exp(-2 * (3 / 60) / ta))
    expected = row.ikss_ka * asym * _machine_decrement(3 / 60)
    assert row.interrupting_ka == pytest.approx(expected, rel=1e-9)
    assert row.interrupting_ka < row.ikss_ka * asym  # decrement bites
    # ith: m = Ta/tk * (1 - exp(-2tk/Ta)), tk = 1 s
    m = ta * (1 - math.exp(-2 / ta))
    assert row.ith_ka == pytest.approx(row.ikss_ka * math.sqrt(1 + m), rel=1e-9)


def test_mixed_sources_split_between_zero_and_one():
    from voltengine.cgm.models import Bus, ExternalGrid, Line

    grid = _machine_only()
    grid.buses.append(Bus(id="B2", vn_kv=11.0))
    grid.external_grids.append(
        ExternalGrid(id="EG", bus="B2", vm_pu=1.0, s_sc_max_mva=250.0, rx_max=0.1)
    )
    grid.lines.append(
        Line(
            id="L12",
            from_bus="B1",
            to_bus="B2",
            length_km=5.0,
            r_ohm_per_km=0.1,
            x_ohm_per_km=0.35,
            max_i_ka=0.5,
        )
    )
    out = run_ansi_short_circuit(grid)
    frac_b1 = out.short_circuit["B1"].local_generation_fraction
    frac_b2 = out.short_circuit["B2"].local_generation_fraction
    assert 0.0 < frac_b1 < 1.0
    assert 0.0 <= frac_b2 < frac_b1


def test_slower_contact_parting_lowers_interrupting():
    grid = _machine_only()
    fast = run_ansi_short_circuit(grid, contact_parting_cycles=2.0).short_circuit["B1"]
    slow = run_ansi_short_circuit(grid, contact_parting_cycles=8.0).short_circuit["B1"]
    assert slow.interrupting_ka < fast.interrupting_ka
    assert fast.ikss_ka == pytest.approx(slow.ikss_ka)  # symmetrical duty unchanged


def test_short_circuit_endpoint_threads_ansi_params():
    payload = {
        "grid": _machine_only().model_dump(mode="json"),
        "standard": "ANSI_C37",
        "contact_parting_cycles": 5.0,
        "thermal_time_s": 0.5,
    }
    r = client.post("/studies/short-circuit", json=payload)
    assert r.status_code == 200, r.text
    row = r.json()["short_circuit"]["B1"]
    assert row["interrupting_ka"] is not None and row["ith_ka"] is not None
    assert row["local_generation_fraction"] == pytest.approx(1.0, abs=1e-6)
