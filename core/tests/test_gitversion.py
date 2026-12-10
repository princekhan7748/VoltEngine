"""Git versioning of a project folder: init -> commit -> log."""

import json
import shutil

import pytest

from voltengine.project import commit_snapshot, init_repo, log_entries, repo_status

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None, reason="git executable not available"
)


@pytest.fixture()
def project_folder(tmp_path):
    (tmp_path / "grid.volt.json").write_text(
        json.dumps({"id": "g1", "buses": []}), encoding="utf-8"
    )
    return tmp_path


def test_status_of_non_repo(project_folder):
    status = repo_status(project_folder)
    assert status["is_repo"] is False


def test_init_commit_and_log(project_folder):
    status = init_repo(project_folder)
    assert status["is_repo"] is True
    assert status["commit_count"] == 0
    assert "grid.volt.json" in status["dirty_files"]

    committed = commit_snapshot(project_folder, "initial grid")
    assert committed["commit"]
    assert committed["commit_count"] == 1
    assert committed["dirty_files"] == []

    entries = log_entries(project_folder)
    assert len(entries) == 1
    assert entries[0]["message"] == "initial grid"
    assert entries[0]["hash"] == committed["commit"]


def test_commit_without_changes_raises(project_folder):
    init_repo(project_folder)
    commit_snapshot(project_folder, "first")
    with pytest.raises(RuntimeError, match="Nothing to commit"):
        commit_snapshot(project_folder, "second")


def test_commit_requires_repo(project_folder):
    with pytest.raises(Exception, match="not a Git repository"):
        commit_snapshot(project_folder, "nope")


def test_missing_folder_raises(tmp_path):
    with pytest.raises(NotADirectoryError):
        repo_status(tmp_path / "does-not-exist")


def test_git_api_endpoints(project_folder):
    from fastapi.testclient import TestClient

    from voltengine.api.app import app

    client = TestClient(app)
    folder = str(project_folder)

    status = client.get("/project/git-status", params={"folder": folder})
    assert status.status_code == 200
    assert status.json()["is_repo"] is False

    init = client.post("/project/git-init", json={"folder": folder})
    assert init.status_code == 200
    assert init.json()["is_repo"] is True

    commit = client.post(
        "/project/git-commit", json={"folder": folder, "message": "api snapshot"}
    )
    assert commit.status_code == 200
    assert commit.json()["commit_count"] == 1

    log = client.get("/project/git-log", params={"folder": folder})
    assert log.status_code == 200
    assert log.json()[0]["message"] == "api snapshot"

    missing = client.get(
        "/project/git-status", params={"folder": str(project_folder / "nope")}
    )
    assert missing.status_code == 404
