"""F1: catalog search over the JSON standards packs (volt-pack search)."""

from pathlib import Path

import pytest

from voltengine.packs.cli import main, search_catalog

IEC_PACK = Path(__file__).resolve().parents[2] / "standards" / "packs" / "pack-iec-global"


def test_search_matches_id_and_name_case_insensitively():
    hits = search_catalog(IEC_PACK, "MCCB")
    ids = {h["id"] for h in hits}
    assert "cb-mccb-100" in ids
    assert all(h["pack"] == "pack-iec-global" for h in hits)
    assert all(h["kind"] == "breakers" for h in hits)


def test_search_kind_filter():
    hits = search_catalog(IEC_PACK, "xlpe", kind="cables")
    assert hits
    assert all(h["kind"] == "cables" for h in hits)
    assert all("xlpe" in str(h.get("insulation") or h.get("name") or "").lower()
               or "xlpe" in h["id"] for h in hits)


def test_search_numeric_value_and_no_match():
    hits = search_catalog(IEC_PACK, "95", kind="cable")
    assert hits  # 95 mm2 cables or 95 in rating fields
    assert search_catalog(IEC_PACK, "zzz-no-such-item-zzz") == []


def test_search_rejects_non_pack_dir(tmp_path):
    with pytest.raises(ValueError, match="pack.volt.json"):
        search_catalog(tmp_path, "anything")


def test_cli_search_prints_matches(capsys):
    assert main(["search", "mccb", "--pack", str(IEC_PACK), "--kind", "breakers"]) == 0
    out = capsys.readouterr().out
    assert "cb-mccb-100" in out
