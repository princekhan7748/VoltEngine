"""B3 core: parameter-level grid diff + Git branch operations."""

import json
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.project.diff import diff_against_ref, diff_grids
from voltengine.project.gitversion import (
    checkout_branch,
    commit_snapshot,
    create_branch,
    init_repo,
    list_branches,
)

client = TestClient(app)
HAS_GIT = shutil.which("git") is not None
pytestmark = pytest.mark.skipif(not HAS_GIT, reason="git not on PATH")


def _grid(**over):
    grid = {
        "id": "g1",
        "name": "Before",
        "frequency_hz": 50,
        "buses": [{"id": "B1", "vn_kv": 11.0, "layout": {"x": 0, "y": 0}}],
        "loads": [{"id": "L1", "bus": "B1", "p_mw": 0.1, "q_mvar": 0.0}],
    }
    grid.update(over)
    return grid


def test_diff_added_removed_changed_and_moved():
    old = _grid()
    new = _grid(
        name="After",
        loads=[
            {"id": "L1", "bus": "B1", "p_mw": 0.25, "q_mvar": 0.0},
            {"id": "L2", "bus": "B1", "p_mw": 0.05, "q_mvar": 0.0, "name": "Extra"},
        ],
        buses=[{"id": "B1", "vn_kv": 11.0, "layout": {"x": 99, "y": 0}}],
    )
    diff = diff_grids(old, new)
    assert diff["has_changes"]
    assert diff["grid_changes"] == {"name": {"old": "Before", "new": "After"}}
    assert diff["added"] == [{"list": "loads", "id": "L2", "name": "Extra"}]
    assert diff["removed"] == []
    changed = {(c["list"], c["id"]): c for c in diff["changed"]}
    assert changed[("loads", "L1")]["changes"]["p_mw"] == {"old": 0.1, "new": 0.25}
    assert changed[("loads", "L1")]["moved"] is False
    assert changed[("buses", "B1")]["moved"] is True
    assert "1 added" in diff["summary"]


def test_diff_identical_and_removed():
    assert diff_grids(_grid(), _grid())["has_changes"] is False
    diff = diff_grids(_grid(), _grid(loads=[]))
    assert diff["removed"][0]["id"] == "L1"


def test_grid_diff_and_branch_api(tmp_path):
    folder = tmp_path / "proj"
    folder.mkdir()
    r = client.post("/project/grid-diff", json={"old": _grid(), "new": _grid(name="X")})
    assert r.status_code == 200 and r.json()["grid_changes"]["name"]["new"] == "X"
    r = client.post("/project/grid-diff", json={"old": _grid()})
    assert r.status_code == 400
    r = client.get("/project/git-branches", params={"folder": str(folder)})
    assert r.status_code == 409  # not a repo


def _repo(tmp_path):
    folder = tmp_path / "proj"
    folder.mkdir()
    init_repo(folder)
    (folder / "main.volt.json").write_text(json.dumps(_grid()), encoding="utf-8")
    commit_snapshot(folder, "initial")
    return folder


def test_branch_create_list_checkout(tmp_path):
    folder = _repo(tmp_path)
    result = create_branch(folder, "scenario/summer")
    names = {b["name"] for b in result["branches"]}
    assert "scenario/summer" in names and result["current"] == "main"
    switched = checkout_branch(folder, "scenario/summer")
    assert switched["current"] == "scenario/summer"
    current = next(b for b in switched["branches"] if b["current"])
    assert current["name"] == "scenario/summer" and current["commit"]


def test_branch_name_validation(tmp_path):
    folder = _repo(tmp_path)
    for bad in ("", "-x", "a b", "a..b", "ends/", "x.lock"):
        with pytest.raises(RuntimeError):
            create_branch(folder, bad)


def test_checkout_refuses_dirty_tree(tmp_path):
    folder = _repo(tmp_path)
    create_branch(folder, "other")
    (folder / "main.volt.json").write_text(json.dumps(_grid(name="Dirty")), encoding="utf-8")
    with pytest.raises(RuntimeError, match="uncommitted"):
        checkout_branch(folder, "other")
    switched = checkout_branch(folder, "other", force=True)
    assert switched["current"] == "other"
    # force checkout discards the dirty edit
    assert json.loads((folder / "main.volt.json").read_text(encoding="utf-8"))["name"] == "Before"


def test_diff_against_ref_reports_parameter_changes(tmp_path):
    folder = _repo(tmp_path)
    grid = _grid()
    grid["loads"][0]["p_mw"] = 0.9
    (folder / "main.volt.json").write_text(json.dumps(grid), encoding="utf-8")
    (folder / "new.volt.json").write_text(json.dumps(_grid()), encoding="utf-8")
    result = diff_against_ref(folder)
    assert result["ref"] == "HEAD"
    assert result["new_files"] == ["new.volt.json"]
    assert len(result["files"]) == 1
    entry = result["files"][0]
    assert entry["file"] == "main.volt.json" and entry["deleted"] is False
    change = entry["diff"]["changed"][0]
    assert change["id"] == "L1" and change["changes"]["p_mw"] == {"old": 0.1, "new": 0.9}


def test_branch_api_endpoints(tmp_path):
    folder = _repo(tmp_path)
    r = client.post("/project/git-branch/create", json={"folder": str(folder), "name": "dev"})
    assert r.status_code == 200, r.text
    r = client.post("/project/git-branch/checkout", json={"folder": str(folder), "branch": "dev"})
    assert r.status_code == 200 and r.json()["current"] == "dev"
    r = client.get("/project/git-diff", params={"folder": str(folder)})
    assert r.status_code == 200 and r.json()["files"] == []
    r = client.post("/project/git-branch/create", json={"folder": str(folder), "name": "bad name"})
    assert r.status_code == 400
