"""V6 pack-data audit regression tests.

Checks over the shipped standards packs: identifiers unique, cable
ampacity/resistance monotonic within (voltage, cores, conductor) families
and resistance within a sane band of theoretical conductor resistance,
transformer impedance sanity (vkr < vk), breaker making >= breaking
duty, and every resolved catalog id priced in every rate card of its
pack (including inherited catalogs, e.g. BNBC extends IEC).
"""

import json
from collections import defaultdict
from pathlib import Path

import pytest

from voltengine.packs.loader import load_pack

PACKS_ROOT = Path(__file__).resolve().parents[2] / "standards" / "packs"
STANDARDS_ROOT = Path(__file__).resolve().parents[2] / "standards"


def _pack_dirs() -> list[Path]:
    return sorted(p for p in PACKS_ROOT.iterdir() if (p / "pack.volt.json").is_file())


def _own_records(pack_dir: Path) -> list[dict]:
    manifest = json.loads((pack_dir / "pack.volt.json").read_text(encoding="utf-8-sig"))
    records = []
    for rel in manifest["entry_points"].get("catalog", []):
        data = json.loads((pack_dir / rel).read_text(encoding="utf-8-sig"))
        records.extend(data if isinstance(data, list) else data.get("items", []))
    return records


@pytest.mark.parametrize("pack_dir", _pack_dirs(), ids=lambda p: p.name)
def test_pack_ids_unique_and_rediscovered(pack_dir):
    records = _own_records(pack_dir)
    ids = [r["id"] for r in records]
    assert len(ids) == len(set(ids)), f"duplicate catalog ids in {pack_dir.name}"
    # Resolved pack (with inheritance) must load through the real loader.
    pack = load_pack(pack_dir.name, STANDARDS_ROOT)
    assert pack.id == pack_dir.name


def _cables(pack_dir: Path) -> list[dict]:
    return [r for r in _own_records(pack_dir) if r.get("type") == "cable"]


@pytest.mark.parametrize("pack_dir", _pack_dirs(), ids=lambda p: p.name)
def test_cable_families_monotonic_and_physical(pack_dir):
    cables = _cables(pack_dir)
    if not cables:
        pytest.skip("pack declares no cables of its own")
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for cable in cables:
        groups[(cable.get("rated_kv"), cable.get("cores"), cable.get("conductor"))].append(cable)
    for key, items in groups.items():
        items.sort(key=lambda c: c["size_mm2"])
        for a, b in zip(items, items[1:]):
            assert b["max_i_ka"] >= a["max_i_ka"], f"{key}: ampacity decreases {a['id']} -> {b['id']}"
            assert b["r_ohm_per_km"] <= a["r_ohm_per_km"] * 1.05, (
                f"{key}: resistance rises with size {a['id']} -> {b['id']}"
            )
    for cable in cables:
        rho = 22.0 if cable.get("conductor") == "copper" else 36.0  # ohm*mm2/m at op. temp, approx
        ratio = cable["r_ohm_per_km"] / (rho / cable["size_mm2"])
        assert 0.5 <= ratio <= 2.5, f"{cable['id']}: R/theory={ratio:.2f}"
        assert 0 < cable["x_ohm_per_km"] < 1.0, cable["id"]
        assert 0 <= cable["c_nf_per_km"] < 2000, cable["id"]


@pytest.mark.parametrize("pack_dir", _pack_dirs(), ids=lambda p: p.name)
def test_transformer_and_breaker_sanity(pack_dir):
    for record in _own_records(pack_dir):
        if record.get("type") == "transformer":
            assert record["vkr_percent"] < record["vk_percent"], record["id"]
            assert 1.5 <= record["vk_percent"] <= 20, record["id"]
            assert record["sn_mva"] > 0 and record["vn_hv_kv"] > record["vn_lv_kv"], record["id"]
        if record.get("type") == "breaker":
            assert record["rated_making_ka"] >= record["rated_breaking_ka"], record["id"]
        if record.get("type") == "inverter":
            assert 80 <= record["efficiency_percent"] <= 100, record["id"]


@pytest.mark.parametrize("pack_dir", _pack_dirs(), ids=lambda p: p.name)
def test_every_resolved_catalog_id_is_priced(pack_dir):
    pack = load_pack(pack_dir.name, STANDARDS_ROOT)
    resolved_ids = set(pack.catalog.keys())
    manifest = json.loads((pack_dir / "pack.volt.json").read_text(encoding="utf-8-sig"))
    rates = manifest["entry_points"].get("rates", {})
    for currency, rel in rates.items():
        card = json.loads((pack_dir / rel).read_text(encoding="utf-8-sig"))
        items = card.get("items", {})
        missing = resolved_ids - set(items)
        assert not missing, f"{pack_dir.name}/{currency}: unpriced ids {sorted(missing)[:5]}"
        for item_id, entry in items.items():
            assert entry.get("material_cost", 0) >= 0, item_id
            assert entry.get("installation_cost", 0) >= 0, item_id
