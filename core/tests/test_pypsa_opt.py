import json
from pathlib import Path

import pytest

pytest.importorskip("pypsa")
pytest.importorskip("pandas")

from voltengine.cgm.models import VoltGrid
from voltengine.solvers.pypsa_opt import hosting_capacity, run_der_optimization


def example_grid():
    path = Path(__file__).parents[2] / "examples" / "factory_substation.volt.json"
    return VoltGrid.model_validate(json.loads(path.read_text(encoding="utf-8")))


def tiny_one_bus_grid():
    return VoltGrid.model_validate(
        {
            "id": "tiny-1bus",
            "buses": [{"id": "b1", "vn_kv": 0.4}],
            "external_grids": [{"id": "grid", "bus": "b1", "s_sc_max_mva": 10.0}],
            "loads": [{"id": "load-1", "bus": "b1", "p_mw": 1.0}],
        }
    )


def tiny_two_bus_grid():
    return VoltGrid.model_validate(
        {
            "id": "tiny-2bus",
            "buses": [
                {"id": "b-hv", "vn_kv": 11.0},
                {"id": "b-lv", "vn_kv": 0.4},
            ],
            "external_grids": [{"id": "grid", "bus": "b-hv", "s_sc_max_mva": 10.0}],
            "transformers": [
                {
                    "id": "tr-1",
                    "hv_bus": "b-hv",
                    "lv_bus": "b-lv",
                    "sn_mva": 1.0,
                    "vn_hv_kv": 11.0,
                    "vn_lv_kv": 0.415,
                    "vk_percent": 5.0,
                    "vkr_percent": 1.1,
                }
            ],
            "loads": [{"id": "load-lv", "bus": "b-lv", "p_mw": 1.0}],
        }
    )


def test_tiny_grid_optimal_and_balanced():
    grid = tiny_one_bus_grid()
    result = run_der_optimization(grid, hours=24, load_profile=[1.0] * 24)

    assert result["optimal"], result["messages"]
    assert result["objective_currency"] >= 0
    assert result["load_mwh"] == pytest.approx(24.0, rel=1e-6, abs=1e-6)
    assert result["total_generation_mwh"] == pytest.approx(24.0, rel=1e-6, abs=1e-4)
    assert result["dispatched_mw_by_generator"]["grid"] == pytest.approx(1.0, rel=1e-6, abs=1e-6)
    # 24 h at the default grid marginal cost of 80.
    assert result["objective_currency"] == pytest.approx(24.0 * 80.0, rel=1e-6, abs=1e-3)
    assert result["peak_line_loading_percent"] is None
    assert result["unserved_mwh"] == pytest.approx(0.0, abs=1e-6)


def test_factory_grid_24h_with_storage_copy():
    data = json.loads(
        (Path(__file__).parents[2] / "examples" / "factory_substation.volt.json").read_text(
            encoding="utf-8"
        )
    )
    # The factory example ships without storage; add one on the LV busbar copy.
    data["storages"] = [
        {
            "id": "ess-1",
            "bus": "bus-04kv",
            "p_mw": 0.0,
            "max_e_mwh": 0.5,
            "soc_percent": 10.0,
            "sn_mva": 0.25,
        }
    ]
    grid = VoltGrid.model_validate(data)

    result = run_der_optimization(grid, hours=24)

    assert result["optimal"], result["messages"]
    assert result["hours"] == 24
    assert result["load_mwh"] > 0
    assert "pv-1" in result["dispatched_mw_by_generator"]
    assert result["curtailed_mwh"] >= 0
    assert "ess-1" in result["storage"]
    summary = result["storage"]["ess-1"]
    assert summary["charge_mwh"] >= 0
    assert summary["discharge_mwh"] >= 0
    assert summary["final_soc_mwh"] <= 0.5 + 1e-9

    discharged = sum(s["discharge_mwh"] for s in result["storage"].values())
    charged = sum(s["charge_mwh"] for s in result["storage"].values())
    served = result["total_generation_mwh"] + discharged - charged
    assert served == pytest.approx(result["load_mwh"], rel=1e-4, abs=1e-6)


def test_storage_arbitrage_charges_midday_discharges_evening():
    pv_profile = (
        [0.0] * 6
        + [0.1, 0.3, 0.6, 0.9, 1.0, 1.0, 1.0, 0.9, 0.6, 0.3, 0.1]
        + [0.0] * 7
    )
    load_profile = [0.3] * 18 + [1.0] * 6
    assert len(pv_profile) == 24

    grid = VoltGrid.model_validate(
        {
            "id": "storage-case",
            "buses": [{"id": "b1", "vn_kv": 0.4}],
            "external_grids": [{"id": "grid", "bus": "b1", "s_sc_max_mva": 10.0}],
            "loads": [{"id": "load-1", "bus": "b1", "p_mw": 1.0}],
            "static_generators": [
                {"id": "pv-1", "bus": "b1", "kind": "pv", "p_mw": 2.0}
            ],
            "storages": [
                {
                    "id": "ess-1",
                    "bus": "b1",
                    "p_mw": 1.0,
                    "max_e_mwh": 2.0,
                    "soc_percent": 0.0,
                    "sn_mva": 1.0,
                }
            ],
        }
    )

    result = run_der_optimization(
        grid, hours=24, load_profile=load_profile, pv_profile=pv_profile
    )

    assert result["optimal"], result["messages"]
    summary = result["storage"]["ess-1"]
    assert summary["charge_mwh"] > 0
    assert summary["discharge_mwh"] > 0
    assert summary["final_soc_mwh"] <= 2.0 + 1e-9
    assert summary["final_soc_mwh"] >= -1e-9
    assert result["dispatched_mw_by_generator"]["pv-1"] > 0
    assert result["curtailed_mwh"] > 0


def test_hosting_capacity_tiny_grid_and_invalid_bus():
    grid = tiny_two_bus_grid()
    result = hosting_capacity(
        grid,
        "b-lv",
        hours=24,
        load_profile=[0.5] * 24,
        pv_profile=[1.0] * 24,
    )

    assert result["bus_id"] == "b-lv"
    assert result["hosting_mw"] >= 0
    # Flat 0.5 MW load (1 MW x 0.5 profile) with no storage absorbs exactly
    # 0.5 MW of flat must-take PV; anything above that is curtailed.
    assert result["hosting_mw"] == pytest.approx(0.5, abs=0.01)
    assert result["existing_pv_mw"] == pytest.approx(0.0)
    assert result["binding_element"] in (None, "tr-1")

    with pytest.raises(ValueError):
        hosting_capacity(grid, "no-such-bus", hours=24)


def test_profile_length_mismatch_raises():
    grid = tiny_one_bus_grid()
    with pytest.raises(ValueError):
        run_der_optimization(grid, hours=24, load_profile=[1.0, 1.0])
    with pytest.raises(ValueError):
        run_der_optimization(grid, hours=24, pv_profile=[0.5] * 23)
    with pytest.raises(ValueError):
        run_der_optimization(grid, hours=24, wind_profile=[0.5] * 25)


def test_snapshots_list_and_custom_grid_cost():
    grid = tiny_one_bus_grid()
    snapshots = [f"2026-06-01T{hour:02d}:00:00" for hour in range(24)]
    result = run_der_optimization(
        grid,
        snapshots=snapshots,
        load_profile=[1.0] * 24,
        marginal_costs={"grid": 100.0},
    )

    assert result["optimal"], result["messages"]
    assert result["snapshots"] == 24
    assert result["objective_currency"] == pytest.approx(24.0 * 100.0, rel=1e-6, abs=1e-3)
