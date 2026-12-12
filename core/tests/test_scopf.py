"""D6: security-constrained OPF (screening + PTDF corrective redispatch)."""

import pytest
from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.cgm.models import VoltGrid
from voltengine.solvers.scopf import run_scopf

client = TestClient(app)


def _grid():
    return VoltGrid.model_validate(
        {
            "id": "scopf3",
            "sn_mva": 100.0,
            "buses": [
                {"id": "B1", "vn_kv": 11.0},
                {"id": "B2", "vn_kv": 11.0},
                {"id": "B3", "vn_kv": 11.0},
            ],
            "external_grids": [
                {"id": "EG", "bus": "B1", "vm_pu": 1.0, "s_sc_max_mva": 500.0, "rx_max": 0.1}
            ],
            "generators": [
                {"id": "G2", "bus": "B2", "p_mw": 0.0, "vm_pu": 1.0, "sn_mva": 40.0, "cos_phi": 0.95},
                {"id": "G3", "bus": "B3", "p_mw": 0.0, "vm_pu": 1.0, "sn_mva": 40.0, "cos_phi": 0.95},
            ],
            "lines": [
                {"id": "L12", "from_bus": "B1", "to_bus": "B2", "length_km": 2.0,
                 "r_ohm_per_km": 0.05, "x_ohm_per_km": 0.2, "max_i_ka": 3.0},
                {"id": "L23", "from_bus": "B2", "to_bus": "B3", "length_km": 2.0,
                 "r_ohm_per_km": 0.05, "x_ohm_per_km": 0.2, "max_i_ka": 3.0},
                {"id": "L13", "from_bus": "B1", "to_bus": "B3", "length_km": 2.0,
                 "r_ohm_per_km": 0.05, "x_ohm_per_km": 0.35, "max_i_ka": 0.9},
            ],
            "loads": [{"id": "LD3", "bus": "B3", "p_mw": 30.0, "q_mvar": 3.0}],
        }
    )


COSTS = {"ext_grid": 50.0, "generators": {"G2": 5.0, "G3": 90.0}}


def test_scopf_secures_generator_outage_by_redispatch():
    result = run_scopf(_grid(), costs=COSTS)
    assert result["base_opf"]["optimal"] is True
    # Base OPF leans on cheap G2; SCOPF must move some output to expensive G3 at B3.
    assert result["dispatch_mw"].get("G3", 0.0) > 5.0
    assert result["secure"] is True
    assert result["iterations"], "expected at least one corrective iteration"
    worst = max(
        c["max_loading_percent"] for c in result["screening_after"]["contingencies"] if c["converged"]
    )
    assert worst <= 100.0


def test_scopf_endpoint_and_n_minus_1_1_screen():
    payload = {
        "grid": _grid().model_dump(mode="json"),
        "costs": COSTS,
        "check_n_minus_1_1": True,
        "max_pairs": 6,
    }
    r = client.post("/studies/scop-f", json=payload)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["study"] == "scopf" and body["secure"] is True
    assert body["n_minus_1_1"]["pairs_checked"] >= 1
    assert "worst_pair" in body["n_minus_1_1"]
