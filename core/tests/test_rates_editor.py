"""E2: editable rate cards persist per pack/project copy."""

import json
import shutil
from pathlib import Path

import pytest

from voltengine.packs.loader import load_pack
from voltengine.packs.rates_editor import rate_card_path, update_rate

SOURCE_PACK = Path(__file__).resolve().parents[2] / "standards" / "packs" / "pack-iec-global"


@pytest.fixture()
def pack_copy(tmp_path):
    standards_root = tmp_path / "standards"
    target = standards_root / "packs" / "pack-iec-global"
    shutil.copytree(SOURCE_PACK, target)
    return target


def test_update_rate_persists_and_loads(pack_copy):
    entry = update_rate(
        pack_copy, "USD", "cb-mccb-100",
        material_cost=1234.5, installation_cost=200.0,
        source_note="Supplier quote 2026-12-12 (test)",
    )
    assert entry["material_cost"] == 1234.5
    card = json.loads(rate_card_path(pack_copy, "USD").read_text(encoding="utf-8"))
    assert card["items"]["cb-mccb-100"]["source_note"].startswith("Supplier quote")

    pack = load_pack("pack-iec-global", pack_copy.parents[1])
    assert pack.rates["USD"]["cb-mccb-100"]["material_cost"] == 1234.5


def test_update_rate_adds_catalog_item_missing_from_card(pack_copy):
    pack = load_pack("pack-iec-global", pack_copy.parents[1])
    candidate = next(iter(pack.catalog))
    # Remove the item from the copied EUR card, then re-add via the editor.
    eur_path = rate_card_path(pack_copy, "EUR")
    card = json.loads(eur_path.read_text(encoding="utf-8"))
    card["items"].pop(candidate, None)
    eur_path.write_text(json.dumps(card, indent=2), encoding="utf-8")
    entry = update_rate(pack_copy, "EUR", candidate, material_cost=10.0)
    assert entry["material_cost"] == 10.0
    assert entry["installation_cost"] == 0


def test_update_rate_rejects_bad_inputs(pack_copy):
    with pytest.raises(ValueError, match="not in pack"):
        update_rate(pack_copy, "USD", "no-such-item", material_cost=1.0)
    with pytest.raises(ValueError, match=">= 0"):
        update_rate(pack_copy, "USD", "cb-mccb-100", material_cost=-1.0)
    with pytest.raises(ValueError, match="nothing to update"):
        update_rate(pack_copy, "USD", "cb-mccb-100")
    with pytest.raises(ValueError, match="no rate card"):
        update_rate(pack_copy, "JPY", "cb-mccb-100", material_cost=1.0)
