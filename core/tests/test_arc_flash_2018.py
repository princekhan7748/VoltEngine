"""IEEE 1584-2018 arc-flash engine: Annex D.2 worked example + branch behaviour."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.checks.arc_flash_2018 import (
    arc_flash_2018,
    enclosure_correction_factor,
    intermediate_arcing_current,
    ppe_category,
    variation_factor,
)


def _annex_d2(**overrides):
    kwargs = dict(
        voc_kv=0.48,
        bolted_fault_ka=45.0,
        gap_mm=32.0,
        working_distance_mm=609.6,
        electrode_configuration="VCB",
        enclosure_mm=(610.0, 610.0, 254.0),
        clearing_time_s=0.0613,
        clearing_time_min_s=0.319,
    )
    kwargs.update(overrides)
    return arc_flash_2018(**kwargs)


def test_annex_d2_intermediate_arcing_current():
    # IEEE 1584-2018 Annex D.2 Eq. (D.82): 32.449 kA at 600 V.
    assert intermediate_arcing_current("VCB", 0.6, 45.0, 32.0) == pytest.approx(32.449, rel=0.002)


def test_annex_d2_full_case():
    result = _annex_d2()
    assert result["arcing_current_ka"] == pytest.approx(28.793, rel=0.002)
    assert result["reduced_arcing_current_ka"] == pytest.approx(25.244, rel=0.002)
    assert result["enclosure_correction_factor"] == pytest.approx(1.085, rel=0.002)
    assert result["incident_energy_average_cal_cm2"] == pytest.approx(11.585 / 4.184, rel=0.01)
    assert result["incident_energy_reduced_cal_cm2"] == pytest.approx(53.156 / 4.184, rel=0.01)
    assert result["arc_flash_boundary_average_mm"] == pytest.approx(1029.0, rel=0.01)
    assert result["arc_flash_boundary_reduced_mm"] == pytest.approx(2669.0, rel=0.01)
    # The reduced-current case governs because clearing takes 319 ms there.
    assert result["governing_case"] == "reduced"
    assert result["ppe_category"] == "3"


def test_dreiym_480v_30ka_case():
    # Independent published walkthrough (480 V, 30 kA, VCB, 25 mm gap,
    # 18 in working distance, 50 ms): Iarc,600 24.123 kA, Iarc 22.032 kA,
    # VarCf 0.247, CF 1.000, E 11.145 J/cm2, AFB 753.1 mm.
    result = arc_flash_2018(
        voc_kv=0.48, bolted_fault_ka=30.0, gap_mm=25.0, working_distance_mm=457.2,
        electrode_configuration="VCB", enclosure_mm=(355.6, 304.8, 254.0), clearing_time_s=0.05,
    )
    assert result["intermediate_arcing_currents_ka"]["0.6"] == pytest.approx(24.123, rel=0.002)
    assert result["arcing_current_ka"] == pytest.approx(22.032, rel=0.002)
    assert result["variation_factor"] == pytest.approx(0.247, rel=0.01)
    assert result["enclosure_correction_factor"] == pytest.approx(1.0, rel=0.002)
    assert result["incident_energy_j_cm2"] == pytest.approx(11.145, rel=0.01)
    assert result["arc_flash_boundary_mm"] == pytest.approx(753.1, rel=0.01)


def test_variation_factor_matches_published_percent_table():
    # 0.5*VarCf at 480 V / VCB is 12.33 % (IEEE 1584-2018 Table 2 plot values).
    assert 0.5 * variation_factor("VCB", 0.48) == pytest.approx(0.1233, rel=0.02)
    assert 0.5 * variation_factor("VCB", 4.16) == pytest.approx(0.0234, rel=0.05)


def test_open_air_has_no_enclosure_correction():
    cf, box_type, _ = enclosure_correction_factor("VOA", 0.48, (300.0, 300.0, 200.0))
    assert cf == 1.0
    assert box_type == "open_air"


def test_hcb_energy_exceeds_vcb_for_same_inputs():
    base = dict(voc_kv=0.48, bolted_fault_ka=45.0, gap_mm=32.0, working_distance_mm=609.6,
                enclosure_mm=(610.0, 610.0, 254.0), clearing_time_s=0.319)
    vcb = arc_flash_2018(electrode_configuration="VCB", **base)
    hcb = arc_flash_2018(electrode_configuration="HCB", **base)
    assert hcb["incident_energy_cal_cm2"] > vcb["incident_energy_cal_cm2"]


def test_mv_case_runs_and_interpolates():
    result = arc_flash_2018(
        voc_kv=4.16, bolted_fault_ka=15.0, gap_mm=104.0, working_distance_mm=914.4,
        electrode_configuration="VCB", clearing_time_s=0.1,
    )
    assert result["arcing_current_ka"] > 0
    assert result["reduced_arcing_current_ka"] < result["arcing_current_ka"]
    assert set(result["intermediate_arcing_currents_ka"]) == {"0.6", "2.7", "14.3"}
    assert result["incident_energy_cal_cm2"] > 0


def test_lee_method_above_15kv():
    result = arc_flash_2018(
        voc_kv=33.0, bolted_fault_ka=20.0, gap_mm=152.0, working_distance_mm=914.4,
        clearing_time_s=0.2,
    )
    assert result["method"].startswith("Lee")
    assert result["arcing_current_ka"] == 20.0


def test_unknown_configuration_rejected():
    with pytest.raises(ValueError):
        _annex_d2(electrode_configuration="XYZ")


def test_ppe_category_bands():
    assert ppe_category(0.5).startswith("below")
    assert ppe_category(3.0) == "1"
    assert ppe_category(6.0) == "2"
    assert ppe_category(12.7) == "3"
    assert ppe_category(30.0) == "4"
    assert ppe_category(50.0).startswith(">4")


def test_endpoint_2018_edition_factory_grid():
    grid = json.loads((Path(__file__).resolve().parents[2] / "examples" / "factory_substation.volt.json").read_text(encoding="utf-8"))
    client = TestClient(app)
    response = client.post("/checks/arc-flash", json={"grid": grid, "edition": "2018"})
    assert response.status_code == 200
    body = response.json()
    assert body["edition"] == "2018"
    row = next(r for r in body["rows"] if r["bus_id"] == "bus-04kv")
    assert row["edition"] == "2018"
    assert row["electrode_configuration"] == "VCB"
    assert row["incident_energy_cal_cm2"] > 0
    assert row["arc_flash_boundary_mm"] > 0
    assert "ppe_category" in row
    # Default edition stays the 2002 screening model (backward compatible).
    legacy = client.post("/checks/arc-flash", json={"grid": grid}).json()
    assert legacy["edition"] == "2002"


def test_arc_flash_labels_pdf_endpoint():
    from voltengine.reporting.labels import render_arc_flash_labels_pdf

    result = _annex_d2()
    pdf = render_arc_flash_labels_pdf([{"bus_id": "bus-04kv", **result}], grid_name="Factory LV")
    assert pdf[:4] == b"%PDF"

    grid = json.loads((Path(__file__).resolve().parents[2] / "examples" / "factory_substation.volt.json").read_text(encoding="utf-8"))
    response = TestClient(app).post("/checks/arc-flash/labels", json={"grid": grid, "edition": "2018"})
    assert response.status_code == 200
    assert response.content[:4] == b"%PDF"
    assert "voltengine-arc-flash-labels.pdf" in response.headers.get("content-disposition", "")
