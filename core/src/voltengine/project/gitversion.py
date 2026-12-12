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

import re
import shutil
import subprocess
from pathlib import Path

_BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")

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


def check_branch_name(name: str) -> str:
    branch = (name or "").strip()
    if (
        not branch
        or len(branch) > 100
        or not _BRANCH_RE.match(branch)
        or ".." in branch
        or branch.endswith("/")
        or branch.endswith(".lock")
    ):
        raise RuntimeError(f"Invalid branch name: {name!r}")
    return branch


def list_branches(folder: str | Path) -> dict:
    """All local branches with the current one flagged."""
    path = _check_folder(folder)
    if not is_repo(path):
        raise NotARepoError("Project folder is not a Git repository yet.")
    current = _run(path, "branch", "--show-current").stdout.strip()
    result = _run(path, "branch", "--format=%(refname:short)%09%(objectname:short)")
    branches = []
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if parts and parts[0]:
            branches.append(
                {
                    "name": parts[0].strip(),
                    "current": parts[0].strip() == current,
                    "commit": parts[1].strip() if len(parts) > 1 else "",
                }
            )
    return {"current": current, "branches": branches}


def create_branch(folder: str | Path, name: str) -> dict:
    """Create a branch at HEAD (does not switch to it)."""
    path = _check_folder(folder)
    if not is_repo(path):
        raise NotARepoError("Project folder is not a Git repository yet.")
    branch = check_branch_name(name)
    result = _run(path, "branch", branch)
    if result.returncode != 0:
        raise RuntimeError(f"git branch failed: {result.stderr.strip()}")
    return list_branches(path)


def checkout_branch(folder: str | Path, name: str, force: bool = False) -> dict:
    """Switch branches. Refuses on a dirty tree unless *force* is set."""
    path = _check_folder(folder)
    if not is_repo(path):
        raise NotARepoError("Project folder is not a Git repository yet.")
    branch = check_branch_name(name)
    if not force and repo_status(path).get("dirty_files"):
        raise RuntimeError(
            "Working tree has uncommitted changes. Commit or discard them before switching branches."
        )
    args = ["checkout"] + (["-f"] if force else []) + [branch]
    result = _run(path, *args)
    if result.returncode != 0:
        raise RuntimeError(f"git checkout failed: {result.stderr.strip()}")
    return list_branches(path)
