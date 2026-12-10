"""Git versioning for a VoltEngine project folder.

A VoltEngine "project" on disk is a folder holding one or more
``.volt.json`` grid files. This module snapshots that folder into a
local Git repository owned by the project itself: init, status, commit
and log. It shells out to the user's ``git`` binary; no Git library is
bundled and nothing happens without an explicit call from the UI/API.

Safety rules enforced here:
- The folder must exist and be a directory.
- Commits stage everything in the folder (``git add -A``) but refuse to
  run when there is nothing to commit.
- A fallback author identity is supplied per-commit via ``-c`` so a
  machine without a configured Git identity still works; a configured
  user identity is never overridden.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

_FALLBACK_IDENTITY = (
    "-c", "user.name=VoltEngine",
    "-c", "user.email=voltengine@localhost",
)


class GitUnavailableError(RuntimeError):
    """Raised when no ``git`` executable is found on PATH."""


class NotARepoError(RuntimeError):
    """Raised when an operation needs a repo but the folder is not one."""


def _git_executable() -> str:
    exe = shutil.which("git")
    if exe is None:
        raise GitUnavailableError(
            "git was not found on PATH. Install Git (https://git-scm.com) "
            "to enable project versioning."
        )
    return exe


def _run(folder: Path, *args: str, identity: bool = False) -> subprocess.CompletedProcess:
    cmd = [_git_executable()]
    if identity:
        cmd += list(_FALLBACK_IDENTITY)
    cmd += ["-C", str(folder), *args]
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60, check=False,
    )


def _check_folder(folder: str | Path) -> Path:
    path = Path(folder).expanduser()
    if not path.is_dir():
        raise NotADirectoryError(f"Project folder does not exist: {path}")
    return path.resolve()


def is_repo(folder: str | Path) -> bool:
    """True when *folder* is inside a Git work tree."""
    path = _check_folder(folder)
    result = _run(path, "rev-parse", "--is-inside-work-tree")
    return result.returncode == 0 and result.stdout.strip() == "true"


def init_repo(folder: str | Path) -> dict:
    """Initialise a Git repo in *folder* (idempotent). Returns status."""
    path = _check_folder(folder)
    if not is_repo(path):
        result = _run(path, "init", "-b", "main")
        if result.returncode != 0:
            # Older Git without -b: retry with the default branch name.
            result = _run(path, "init")
        if result.returncode != 0:
            raise RuntimeError(f"git init failed: {result.stderr.strip()}")
    return repo_status(path)


def repo_status(folder: str | Path) -> dict:
    """Status of the project repo: branch, dirty files, commit count."""
    path = _check_folder(folder)
    if not is_repo(path):
        return {"is_repo": False, "path": str(path)}
    branch_result = _run(path, "branch", "--show-current")
    status_result = _run(path, "status", "--porcelain")
    count_result = _run(path, "rev-list", "--count", "HEAD")
    dirty = [line[3:] for line in status_result.stdout.splitlines() if len(line) > 3]
    commits = 0
    if count_result.returncode == 0:
        try:
            commits = int(count_result.stdout.strip() or "0")
        except ValueError:
            commits = 0
    return {
        "is_repo": True,
        "path": str(path),
        "branch": branch_result.stdout.strip(),
        "dirty_files": dirty,
        "commit_count": commits,
    }


def commit_snapshot(folder: str | Path, message: str) -> dict:
    """Stage everything in *folder* and commit it as one snapshot.

    Returns the new commit's hash plus the status after committing.
    Raises NotARepoError when the folder is not a repo yet and
    RuntimeError when there is nothing to commit.
    """
    path = _check_folder(folder)
    if not is_repo(path):
        raise NotARepoError(
            "Project folder is not a Git repository yet. "
            "Initialise versioning first (POST /project/git-init)."
        )
    text = (message or "").strip() or "VoltEngine snapshot"
    add = _run(path, "add", "-A")
    if add.returncode != 0:
        raise RuntimeError(f"git add failed: {add.stderr.strip()}")
    status = repo_status(path)
    if not status["dirty_files"]:
        raise RuntimeError("Nothing to commit: project folder is unchanged.")
    commit = _run(path, "commit", "-m", text, identity=True)
    if commit.returncode != 0:
        raise RuntimeError(f"git commit failed: {commit.stderr.strip()}")
    head = _run(path, "rev-parse", "HEAD")
    result = {"commit": head.stdout.strip(), "message": text}
    result.update(repo_status(path))
    return result


def log_entries(folder: str | Path, limit: int = 20) -> list[dict]:
    """Recent commits (newest first): hash, message, author, date."""
    path = _check_folder(folder)
    if not is_repo(path):
        raise NotARepoError("Project folder is not a Git repository yet.")
    fmt = "%H%x1f%s%x1f%an%x1f%aI%x1e"
    result = _run(path, "log", f"--max-count={max(1, limit)}", f"--pretty=format:{fmt}")
    if result.returncode != 0:
        return []
    entries = []
    for record in result.stdout.split("\x1e"):
        parts = record.strip().split("\x1f")
        if len(parts) == 4 and parts[0]:
            entries.append({
                "hash": parts[0],
                "message": parts[1],
                "author": parts[2],
                "date": parts[3],
            })
    return entries
