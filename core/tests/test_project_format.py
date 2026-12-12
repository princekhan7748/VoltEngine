"""B1: .volt project directory format; B4: pack install/rollback."""

import json
import shutil
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.cgm.models import VoltGrid
from voltengine.packs.installer import PackInstallError, install_pack, list_backups, rollback_pack
from voltengine.packs.loader import load_pack
from voltengine.project.project import (
    ProjectError,
    delete_scenario,
    init_project,
    is_project_dir,
    load_grid_any,
    load_scenario,
    pin_pack,
    project_summary,
    save_scenario,
    set_active_scenario,
)

client = TestClient(app)
REPO = Path(__file__).resolve().parents[2]
IEC_PACK = REPO / "standards" / "packs" / "pack-iec-global"


def _grid(grid_id="g1", name="Feeder A"):
    return VoltGrid.model_validate(
        {
            "id": grid_id,
            "name": name,
            "buses": [
                {"id": "B1", "vn_kv": 11.0},
                {"id": "B2", "vn_kv": 0.4},
            ],
            "loads": [{"id": "L1", "bus": "B2", "p_mw": 0.1, "q_mvar": 0.02}],
        }
    ).model_dump(mode="json")


def test_init_creates_layout_and_is_idempotent(tmp_path):
    folder = tmp_path / "demo.volt"
    summary = init_project(folder, name="Demo", pack_id="pack-iec-global")
    assert summary["is_project"] and summary["name"] == "Demo"
    assert summary["pack"] == {"id": "pack-iec-global"}
    assert summary["active_scenario"] == "main"
    assert (folder / "project.json").is_file()
    assert (folder / "scenarios" / "main.volt.json").is_file()
    assert (folder / "reports").is_dir()
    again = init_project(folder, name="Ignored")
    assert again["name"] == "Demo"  # idempotent: existing manifest wins
    assert is_project_dir(folder)


def test_save_load_scenario_and_active_switch(tmp_path):
    folder = tmp_path / "p.volt"
    init_project(folder)
    entry = save_scenario(folder, "summer-peak", _grid(), name="Summer peak")
    assert entry["id"] == "summer-peak" and entry["buses"] == 2 and entry["error"] is None
    loaded = load_scenario(folder, "summer-peak")
    assert loaded["id"] == "g1"
    summary = set_active_scenario(folder, "summer-peak")
    assert summary["active_scenario"] == "summer-peak"
    assert {s["id"] for s in summary["scenarios"]} == {"main", "summer-peak"}
    # Active scenario drives load_grid_any on the directory.
    assert load_grid_any(folder)["id"] == "g1"


def test_single_file_compat(tmp_path):
    single = tmp_path / "one.volt.json"
    single.write_text(json.dumps(_grid()), encoding="utf-8")
    assert load_grid_any(single)["id"] == "g1"


def test_bad_scenario_id_and_traversal_rejected(tmp_path):
    folder = tmp_path / "p.volt"
    init_project(folder)
    for bad in ("../escape", "a/b", "", "two words", ".."):
        with pytest.raises(ProjectError):
            save_scenario(folder, bad, _grid())
    assert not (tmp_path / "escape.volt.json").exists()


def test_invalid_grid_rejected_and_delete_rules(tmp_path):
    folder = tmp_path / "p.volt"
    init_project(folder)
    with pytest.raises(Exception):
        save_scenario(folder, "ok", {"id": "g", "buses": [{"id": "B", "vn_kv": -1}]})
    with pytest.raises(ProjectError):  # only scenario
        delete_scenario(folder, "main")
    save_scenario(folder, "alt", _grid("g2"))
    summary = delete_scenario(folder, "alt")
    assert [s["id"] for s in summary["scenarios"]] == ["main"]


def test_corrupt_scenario_surfaces_as_entry_error(tmp_path):
    folder = tmp_path / "p.volt"
    init_project(folder)
    (folder / "scenarios" / "main.volt.json").write_text("{broken", encoding="utf-8")
    summary = project_summary(folder)
    assert summary["scenarios"][0]["error"]


def test_pin_pack_and_unknown_scenario(tmp_path):
    folder = tmp_path / "p.volt"
    init_project(folder)
    summary = pin_pack(folder, "pack-ansi-us", version="1.0.0", sha256="abc")
    assert summary["pack"] == {"id": "pack-ansi-us", "version": "1.0.0", "sha256": "abc"}
    with pytest.raises(ProjectError):
        set_active_scenario(folder, "nope")
    with pytest.raises(ProjectError):
        load_scenario(folder, "nope")


def test_project_api_endpoints(tmp_path):
    folder = str(tmp_path / "api.volt")
    r = client.post("/project/init", json={"folder": folder, "pack_id": "pack-iec-global"})
    assert r.status_code == 200, r.text
    r = client.post("/project/scenario/save", json={"folder": folder, "scenario_id": "s1", "grid": _grid()})
    assert r.status_code == 200 and r.json()["buses"] == 2
    r = client.get("/project/scenario", params={"folder": folder, "scenario_id": "s1"})
    assert r.status_code == 200 and r.json()["loads"][0]["id"] == "L1"
    r = client.get("/project/summary", params={"folder": folder})
    assert r.status_code == 200 and len(r.json()["scenarios"]) == 2
    r = client.post("/project/scenario/delete", json={"folder": folder, "scenario_id": "missing"})
    assert r.status_code == 400


def _pack_copy(tmp_path: Path, version: str = "9.9.9") -> Path:
    dest = tmp_path / "src" / "pack-iec-global"
    shutil.copytree(IEC_PACK, dest)
    manifest_path = dest / "pack.volt.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["version"] = version
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return dest


def test_install_new_pack_from_folder(tmp_path):
    root = tmp_path / "standards"
    (root / "packs").mkdir(parents=True)
    # Parent packs shipping beside the target root so `extends` resolves.
    shutil.copytree(IEC_PACK, root / "packs" / "pack-iec-global")
    src = _pack_copy(tmp_path)
    result = install_pack(src, root=root, force=True)
    assert result[0]["id"] == "pack-iec-global" and result[0]["version"] == "9.9.9"
    loaded = load_pack("pack-iec-global", root=root)
    assert loaded.version == "9.9.9"


def test_install_requires_force_and_rollback_restores(tmp_path):
    root = tmp_path / "packs"
    root.mkdir()
    src_v1 = _pack_copy(tmp_path / "a", version="1.0.0")
    first = install_pack(src_v1, root=root)
    assert first[0]["status"] == "installed"
    again = install_pack(src_v1, root=root)  # same hash -> unchanged, no force needed
    assert again[0]["status"] == "unchanged"

    src_v2 = _pack_copy(tmp_path / "b", version="2.0.0")
    with pytest.raises(PackInstallError):  # different hash without force
        install_pack(src_v2, root=root)
    forced = install_pack(src_v2, root=root, force=True)
    assert forced[0]["backup"] and Path(forced[0]["backup"]).is_dir()
    assert load_pack("pack-iec-global", root=root.parent).version == "2.0.0"

    backups = list_backups("pack-iec-global", root=root.parent)
    assert len(backups) == 1 and backups[0]["version"] == "1.0.0"
    rolled = rollback_pack("pack-iec-global", root=root.parent)
    assert rolled["version"] == "1.0.0"
    assert load_pack("pack-iec-global", root=root.parent).version == "1.0.0"
    # The 2.0.0 install is itself backed up now.
    assert len(list_backups("pack-iec-global", root=root.parent)) == 1


def test_install_from_zip_and_rejects_traversal(tmp_path):
    root = tmp_path / "packs"
    root.mkdir()
    src = _pack_copy(tmp_path)
    archive = tmp_path / "pack.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for file in src.rglob("*"):
            if file.is_file():
                zf.write(file, Path("pack-iec-global") / file.relative_to(src))
    result = install_pack(archive, root=root)
    assert result[0]["status"] == "installed"

    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../escape.txt", "x")
        zf.write(src / "pack.volt.json", "pack.volt.json")
    with pytest.raises(PackInstallError):
        install_pack(evil, root=root)
    assert not (tmp_path / "escape.txt").exists()


def test_pack_api_endpoints(tmp_path):
    root = tmp_path / "packs"
    root.mkdir()
    src = _pack_copy(tmp_path)
    r = client.post("/packs/install", json={"source": str(src), "root": str(root.parent)})
    assert r.status_code == 200, r.text
    assert r.json()[0]["id"] == "pack-iec-global"
    r = client.get("/packs/backups", params={"pack_id": "pack-iec-global", "root": str(root.parent)})
    assert r.status_code == 200 and r.json() == []
    r = client.post("/packs/rollback", json={"pack_id": "pack-iec-global", "root": str(root.parent)})
    assert r.status_code == 400

def test_search_project_matches_names_ids_and_annotations(tmp_path):
    from voltengine.project.project import search_project

    folder = tmp_path / "s.volt"
    init_project(folder)
    grid = _grid()
    grid["buses"][1]["name"] = "MCC Board"
    grid["annotations"] = [{"id": "note-1", "text": "Check earthing pit", "x": 0, "y": 0}]
    save_scenario(folder, "main", grid)
    save_scenario(folder, "alt", _grid("g2"))

    hits = search_project(folder, "mcc")
    assert [(h["scenario_id"], h["id"]) for h in hits["matches"]] == [("main", "B2")]
    hits = search_project(folder, "EARTHING")
    assert hits["matches"][0]["list"] == "annotations"
    hits = search_project(folder, "g1")
    assert hits["matches"][0]["id"] == "g1" and hits["matches"][0]["list"] == ""
    assert search_project(folder, "  ")["matches"] == []
    capped = search_project(folder, "b", limit=1)
    assert len(capped["matches"]) == 1 and capped["truncated"] is True
    # Plain folder of .volt.json files also works.
    plain = search_project(str(folder / "scenarios"), "mcc")
    assert plain["matches"][0]["id"] == "B2"
