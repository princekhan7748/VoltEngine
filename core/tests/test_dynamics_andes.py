"""ANDES RMS transient stability (solvers/dynamics_andes.py): GENCLS + Fault/Toggle.

Empirical basis (ANDES 2.0.0, repo venv): a 0.1 s fault (z=0.05 pu) on
``bus-gen1`` of the 3-bus grid below gives max rotor-angle separation
~14.6 deg (stable); a 1.5 s fault at the same bus drives the separation
to ~454 deg. ANDES does not error on the unstable case when its own
stability criteria are disabled (config.criteria=0): TDS completes to
``tf`` and the separation is reported numerically, so the unstable test
asserts ``stable is False`` and ``max_angle_separation_deg > 180`` with
``converged is True``.
"""

from __future__ import annotations

import sys

import pytest

from voltengine.cgm.models import VoltGrid
from voltengine.solvers.dynamics_andes import run_andes


def _grid_dict() -> dict:
    return {
        "id": "andes-3bus",
        "frequency_hz": 50,
        "buses": [
            {"id": "bus-grid", "vn_kv": 11.0},
            {"id": "bus-gen1", "vn_kv": 11.0},
            {"id": "bus-gen2", "vn_kv": 11.0},
        ],
        "external_grids": [
            {"id": "grid", "bus": "bus-grid", "vm_pu": 1.0, "va_degree": 0.0}
        ],
        "lines": [
            {
                "id": "line-1",
                "from_bus": "bus-gen1",
                "to_bus": "bus-grid",
                "length_km": 5.0,
                "r_ohm_per_km": 0.03,
                "x_ohm_per_km": 0.15,
                "c_nf_per_km": 10.0,
                "max_i_ka": 2.0,
            },
            {
                "id": "line-2",
                "from_bus": "bus-gen2",
                "to_bus": "bus-grid",
                "length_km": 5.0,
                "r_ohm_per_km": 0.03,
                "x_ohm_per_km": 0.15,
                "c_nf_per_km": 10.0,
                "max_i_ka": 2.0,
            },
            {
                "id": "line-3",
                "from_bus": "bus-gen1",
                "to_bus": "bus-gen2",
                "length_km": 5.0,
                "r_ohm_per_km": 0.04,
                "x_ohm_per_km": 0.18,
                "c_nf_per_km": 10.0,
                "max_i_ka": 2.0,
            },
        ],
        "loads": [
            {"id": "load-1", "bus": "bus-gen2", "p_mw": 20.0, "q_mvar": 5.0},
            {"id": "load-2", "bus": "bus-grid", "p_mw": 10.0, "q_mvar": 2.0},
        ],
        "generators": [
            {"id": "gen-1", "bus": "bus-gen1", "p_mw": 40.0, "sn_mva": 100.0, "vm_pu": 1.05},
            {"id": "gen-2", "bus": "bus-gen2", "p_mw": 30.0, "sn_mva": 100.0, "vm_pu": 1.05},
        ],
    }


def _grid() -> VoltGrid:
    return VoltGrid.model_validate(_grid_dict())


def _assert_series_consistent(res: dict) -> None:
    n = len(res["t"])
    assert n > 10
    for series in (
        list(res["gen_angle_deg"].values())
        + list(res["gen_speed_pu"].values())
        + list(res["bus_vm_pu"].values())
    ):
        assert len(series) == n


def test_brief_fault_is_stable():
    pytest.importorskip("andes")
    res = run_andes(
        _grid(),
        [{"type": "fault", "bus": "bus-gen1", "t_on": 0.5, "t_off": 0.6, "z": 0.05}],
        tf=3.0,
        dt=0.01,
    )
    assert res["converged"] and res["pflow_converged"] and res["tds_converged"]
    assert res["stable"] is True
    assert res["max_angle_separation_deg"] < 180.0
    assert set(res["gen_angle_deg"]) == {"gen-1", "gen-2"}
    assert set(res["gen_speed_pu"]) == {"gen-1", "gen-2"}
    assert set(res["bus_vm_pu"]) == {"bus-grid", "bus-gen1", "bus-gen2"}
    _assert_series_consistent(res)
    angle1 = res["gen_angle_deg"]["gen-1"]
    assert max(angle1) - min(angle1) > 5.0
    assert min(res["bus_vm_pu"]["bus-gen1"]) < 0.8


def test_long_fault_is_unstable():
    pytest.importorskip("andes")
    res = run_andes(
        _grid(),
        [{"type": "fault", "bus": "bus-gen1", "t_on": 0.5, "t_off": 2.0, "z": 0.05}],
        tf=4.0,
        dt=0.01,
    )
    assert res["converged"] is True
    assert res["stable"] is False
    assert res["max_angle_separation_deg"] > 180.0
    _assert_series_consistent(res)


def test_transformer_branch_fault_is_stable():
    pytest.importorskip("andes")
    grid = VoltGrid.model_validate(
        {
            "id": "andes-transformer",
            "frequency_hz": 50,
            "buses": [
                {"id": "bus-hv", "vn_kv": 132.0},
                {"id": "bus-gen1", "vn_kv": 11.0},
                {"id": "bus-gen2", "vn_kv": 11.0},
            ],
            "external_grids": [
                {"id": "grid", "bus": "bus-hv", "vm_pu": 1.0, "va_degree": 0.0}
            ],
            "transformers": [
                {
                    "id": "tr-1",
                    "hv_bus": "bus-hv",
                    "lv_bus": "bus-gen1",
                    "sn_mva": 100.0,
                    "vn_hv_kv": 132.0,
                    "vn_lv_kv": 11.0,
                    "vk_percent": 10.0,
                    "vkr_percent": 0.5,
                }
            ],
            "lines": [
                {
                    "id": "line-1",
                    "from_bus": "bus-gen1",
                    "to_bus": "bus-gen2",
                    "length_km": 5.0,
                    "r_ohm_per_km": 0.03,
                    "x_ohm_per_km": 0.15,
                    "max_i_ka": 2.0,
                },
                {
                    "id": "line-2",
                    "from_bus": "bus-gen2",
                    "to_bus": "bus-hv",
                    "length_km": 30.0,
                    "r_ohm_per_km": 0.1,
                    "x_ohm_per_km": 0.35,
                    "max_i_ka": 2.0,
                },
            ],
            "loads": [{"id": "load-1", "bus": "bus-gen2", "p_mw": 20.0, "q_mvar": 5.0}],
            "generators": [
                {"id": "gen-1", "bus": "bus-gen1", "p_mw": 40.0, "sn_mva": 100.0, "vm_pu": 1.05},
                {"id": "gen-2", "bus": "bus-gen2", "p_mw": 30.0, "sn_mva": 100.0, "vm_pu": 1.05},
            ],
        }
    )
    res = run_andes(
        grid,
        [{"type": "fault", "bus": "bus-gen1", "t_on": 0.5, "t_off": 0.6, "z": 0.05}],
        tf=2.0,
        dt=0.01,
    )
    assert res["converged"] and res["stable"]
    assert res["max_angle_separation_deg"] < 180.0
    _assert_series_consistent(res)


def test_endpoint_line_trip():
    pytest.importorskip("andes")
    from fastapi.testclient import TestClient

    from voltengine.api.app import app

    client = TestClient(app)
    resp = client.post(
        "/studies/dynamics-andes",
        json={
            "grid": _grid_dict(),
            "events": [{"type": "trip", "element": "line", "id": "line-3", "t": 1.0}],
            "tf": 2.0,
            "dt": 0.01,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["converged"] and body["stable"]
    assert set(body["gen_angle_deg"]) == {"gen-1", "gen-2"}
    assert len(body["gen_angle_deg"]["gen-1"]) == len(body["t"])


def test_missing_andes_raises_runtime_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "andes", None)
    with pytest.raises(RuntimeError, match="pip install"):
        run_andes(_grid(), [], tf=0.1)
