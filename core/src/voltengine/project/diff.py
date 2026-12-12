"""Parameter-level diff between two VoltGrid dicts (B3 diff viewer).

Element lists are matched by ``id``. For elements present on both sides,
every differing field (except ``layout``, reported separately as a move)
is listed as ``{param: {"old": ..., "new": ...}}``. ``results`` payloads
are ignored — they are solver output, not model parameters.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .gitversion import _check_folder, _run, is_repo

ELEMENT_LISTS = (
    "buses",
    "external_grids",
    "lines",
    "transformers",
    "loads",
    "static_generators",
    "generators",
    "storages",
    "shunts",
    "switches",
    "relays",
    "coordination_pairs",
    "annotations",
)

_SCALAR_FIELDS = ("name", "description", "frequency_hz", "sn_mva", "standards_pack")


def _by_id(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(item.get("id")): item for item in items if isinstance(item, dict) and item.get("id")}


def _element_changes(old: dict[str, Any], new: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    changes: dict[str, Any] = {}
    moved = False
    for key in sorted(set(old) | set(new)):
        if key == "id":
            continue
        if key == "layout":
            if old.get(key) != new.get(key):
                moved = True
            continue
        if old.get(key) != new.get(key):
            changes[key] = {"old": old.get(key), "new": new.get(key)}
    return changes, moved


def diff_grids(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Diff two VoltGrid-as-dict payloads. Returns added/removed/changed elements."""
    grid_changes: dict[str, Any] = {}
    for field in _SCALAR_FIELDS:
        if old.get(field) != new.get(field):
            grid_changes[field] = {"old": old.get(field), "new": new.get(field)}

    added: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []
    for list_name in ELEMENT_LISTS:
        old_by_id = _by_id(old.get(list_name) or [])
        new_by_id = _by_id(new.get(list_name) or [])
        for eid in sorted(new_by_id.keys() - old_by_id.keys()):
            el = new_by_id[eid]
            added.append({"list": list_name, "id": eid, "name": el.get("name", "")})
        for eid in sorted(old_by_id.keys() - new_by_id.keys()):
            el = old_by_id[eid]
            removed.append({"list": list_name, "id": eid, "name": el.get("name", "")})
        for eid in sorted(old_by_id.keys() & new_by_id.keys()):
            changes, moved = _element_changes(old_by_id[eid], new_by_id[eid])
            if changes or moved:
                changed.append(
                    {
                        "list": list_name,
                        "id": eid,
                        "name": new_by_id[eid].get("name", old_by_id[eid].get("name", "")),
                        "changes": changes,
                        "moved": moved,
                    }
                )
    summary = f"{len(added)} added, {len(removed)} removed, {len(changed)} changed"
    if grid_changes:
        summary += f", grid settings changed ({', '.join(sorted(grid_changes))})"
    return {
        "grid_changes": grid_changes,
        "added": added,
        "removed": removed,
        "changed": changed,
        "summary": summary,
        "has_changes": bool(added or removed or changed or grid_changes),
    }


def _git_show_grid(folder, ref: str, rel_path: str) -> dict[str, Any] | None:
    result = _run(folder, "show", f"{ref}:{rel_path}")
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) and "buses" in data else None


def diff_against_ref(folder: str | Path, ref: str = "HEAD") -> dict[str, Any]:
    """Per-file grid diffs of the working tree against *ref* (default HEAD).

    Only ``*.volt.json`` files that exist in *ref* and differ on disk are
    included; brand-new files are reported under ``new_files``.
    """
    path = _check_folder(folder)
    if not is_repo(path):
        raise ValueError("Project folder is not a Git repository yet.")
    tracked = _run(path, "ls-tree", "-r", "--name-only", ref)
    if tracked.returncode != 0:
        raise ValueError(f"Cannot list files at {ref}: {tracked.stderr.strip()}")
    files: list[dict[str, Any]] = []
    new_files: list[str] = []
    for rel in tracked.stdout.splitlines():
        if not rel.endswith(".volt.json"):
            continue
        committed = _git_show_grid(path, ref, rel)
        worktree_file = path / rel
        if not worktree_file.is_file():
            files.append({"file": rel, "deleted": True, "diff": None})
            continue
        try:
            worktree = json.loads(worktree_file.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue
        if committed is None:
            new_files.append(rel)
            continue
        diff = diff_grids(committed, worktree)
        if diff["has_changes"]:
            files.append({"file": rel, "deleted": False, "diff": diff})
    status = _run(path, "status", "--porcelain")
    for line in status.stdout.splitlines():
        if line.startswith("?? ") and line[3:].endswith(".volt.json"):
            new_files.append(line[3:])
    return {"ref": ref, "files": files, "new_files": sorted(set(new_files))}
