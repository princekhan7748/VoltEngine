"""``.volt`` project-directory format (B1).

A project is a folder (conventionally named ``<name>.volt``) holding::

    <name>.volt/
      project.json            manifest: name, pack pin, scenario index
      scenarios/<id>.volt.json  one VoltGrid per scenario
      reports/                generated reports (user-owned, never auto-deleted here)
      packs/                  project-local installed standards packs (B4)

Single ``.volt.json`` files remain fully supported: :func:`load_grid_any`
accepts either a project directory (loads its active scenario) or a plain
grid file. All writes are atomic (temp file + ``os.replace``) and every
path is resolved inside the project root, so a crafted scenario id cannot
escape the folder.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from voltengine.cgm.models import VoltGrid

PROJECT_FILE = "project.json"
PROJECT_FORMAT = "voltengine-project"
PROJECT_FORMAT_VERSION = 1
SCENARIOS_DIR = "scenarios"
REPORTS_DIR = "reports"
PACKS_DIR = "packs"

_SCENARIO_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_MAX_ID_LEN = 80


class ProjectError(ValueError):
    """Raised for malformed manifests, bad scenario ids or missing scenarios."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def check_scenario_id(scenario_id: str) -> str:
    sid = (scenario_id or "").strip()
    if not sid or len(sid) > _MAX_ID_LEN or not _SCENARIO_ID_RE.match(sid) or ".." in sid:
        raise ProjectError(f"Invalid scenario id: {scenario_id!r}")
    return sid


def slugify_scenario_id(name: str, fallback: str = "main") -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (name or "").strip()).strip("-._")
    return slug[:_MAX_ID_LEN] or fallback


def project_root(folder: str | Path) -> Path:
    return Path(folder).expanduser().resolve()


def is_project_dir(folder: str | Path) -> bool:
    return (project_root(folder) / PROJECT_FILE).is_file()


def _manifest_path(root: Path) -> Path:
    return root / PROJECT_FILE


def _read_manifest(root: Path) -> dict[str, Any]:
    path = _manifest_path(root)
    if not path.is_file():
        raise ProjectError(f"Not a VoltEngine project (no {PROJECT_FILE}): {root}")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Cannot read project manifest {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != PROJECT_FORMAT:
        raise ProjectError(f"{path} is not a {PROJECT_FORMAT} manifest.")
    if data.get("format_version") != PROJECT_FORMAT_VERSION:
        raise ProjectError(
            f"Unsupported project format_version {data.get('format_version')!r} "
            f"(expected {PROJECT_FORMAT_VERSION})."
        )
    data.setdefault("scenarios", [])
    return data


def _write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _write_manifest(root: Path, manifest: dict[str, Any]) -> None:
    _write_json_atomic(_manifest_path(root), manifest)


def _scenario_path(root: Path, scenario_id: str) -> Path:
    sid = check_scenario_id(scenario_id)
    path = (root / SCENARIOS_DIR / f"{sid}.volt.json").resolve()
    if root.resolve() not in path.parents:
        raise ProjectError(f"Scenario path escapes project folder: {scenario_id!r}")
    return path


def _scenario_entry(root: Path, entry: dict[str, Any]) -> dict[str, Any]:
    """Manifest entry enriched with on-disk grid stats (never raises)."""
    out = dict(entry)
    path = root / entry.get("file", "")
    try:
        stat = path.stat()
        out["modified_at"] = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
        out["size_bytes"] = stat.st_size
        grid = VoltGrid.model_validate_json(path.read_text(encoding="utf-8-sig"))
        out.update(
            {
                "grid_id": grid.id,
                "grid_name": grid.name,
                "buses": len(grid.buses),
                "loads": len(grid.loads),
                "lines": len(grid.lines),
                "transformers": len(grid.transformers),
                "error": None,
            }
        )
    except Exception as exc:  # per-file errors surface in the explorer, not fatal
        out["error"] = str(exc)
    return out


def project_summary(folder: str | Path) -> dict[str, Any]:
    root = project_root(folder)
    manifest = _read_manifest(root)
    reports = []
    reports_dir = root / REPORTS_DIR
    if reports_dir.is_dir():
        for file in sorted(reports_dir.iterdir(), key=lambda p: p.name.lower()):
            if file.is_file():
                stat = file.stat()
                reports.append(
                    {
                        "name": file.name,
                        "size_bytes": stat.st_size,
                        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(timespec="seconds"),
                    }
                )
    installed: list[dict[str, Any]] = []
    packs_dir = root / PACKS_DIR
    if packs_dir.is_dir():
        for folder_ in sorted(packs_dir.iterdir(), key=lambda p: p.name.lower()):
            if folder_.is_dir() and (folder_ / "pack.volt.json").is_file():
                installed.append({"id": folder_.name, "path": str(folder_)})
    return {
        "is_project": True,
        "path": str(root),
        "name": manifest.get("name", root.name),
        "created_at": manifest.get("created_at"),
        "updated_at": manifest.get("updated_at"),
        "pack": manifest.get("pack") or {},
        "active_scenario": manifest.get("active_scenario"),
        "scenarios": [_scenario_entry(root, e) for e in manifest.get("scenarios", [])],
        "reports": reports,
        "installed_packs": installed,
    }


def init_project(
    folder: str | Path,
    name: str | None = None,
    pack_id: str | None = None,
) -> dict[str, Any]:
    """Create a ``.volt`` project directory (idempotent)."""
    root = project_root(folder)
    root.mkdir(parents=True, exist_ok=True)
    for sub in (SCENARIOS_DIR, REPORTS_DIR, PACKS_DIR):
        (root / sub).mkdir(parents=True, exist_ok=True)
    if _manifest_path(root).is_file():
        return project_summary(root)
    display = name or root.name.removesuffix(".volt") or "Untitled project"
    manifest: dict[str, Any] = {
        "format": PROJECT_FORMAT,
        "format_version": PROJECT_FORMAT_VERSION,
        "name": display,
        "created_at": _now(),
        "updated_at": _now(),
        "pack": {"id": pack_id} if pack_id else {},
        "active_scenario": "main",
        "scenarios": [{"id": "main", "name": "Main scenario", "file": f"{SCENARIOS_DIR}/main.volt.json"}],
    }
    _write_manifest(root, manifest)
    default_grid = VoltGrid(id="main-grid", name=display)
    _write_json_atomic(_scenario_path(root, "main"), default_grid.model_dump(mode="json"))
    return project_summary(root)


def save_scenario(
    folder: str | Path,
    scenario_id: str,
    grid: dict[str, Any],
    name: str | None = None,
) -> dict[str, Any]:
    """Validate and store *grid* as a scenario; returns its summary entry."""
    root = project_root(folder)
    manifest = _read_manifest(root)
    sid = check_scenario_id(scenario_id)
    validated = VoltGrid.model_validate(grid)
    _write_json_atomic(_scenario_path(root, sid), validated.model_dump(mode="json"))
    entries = manifest.setdefault("scenarios", [])
    entry = next((e for e in entries if e.get("id") == sid), None)
    if entry is None:
        entry = {"id": sid, "name": name or sid, "file": f"{SCENARIOS_DIR}/{sid}.volt.json"}
        entries.append(entry)
    elif name:
        entry["name"] = name
    if not manifest.get("active_scenario"):
        manifest["active_scenario"] = sid
    manifest["updated_at"] = _now()
    _write_manifest(root, manifest)
    return _scenario_entry(root, entry)


def load_scenario(folder: str | Path, scenario_id: str) -> dict[str, Any]:
    root = project_root(folder)
    _read_manifest(root)
    path = _scenario_path(root, scenario_id)
    if not path.is_file():
        raise ProjectError(f"Unknown scenario: {scenario_id!r}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def set_active_scenario(folder: str | Path, scenario_id: str) -> dict[str, Any]:
    root = project_root(folder)
    manifest = _read_manifest(root)
    sid = check_scenario_id(scenario_id)
    if sid not in {e.get("id") for e in manifest.get("scenarios", [])}:
        raise ProjectError(f"Unknown scenario: {scenario_id!r}")
    manifest["active_scenario"] = sid
    manifest["updated_at"] = _now()
    _write_manifest(root, manifest)
    return project_summary(root)


def delete_scenario(folder: str | Path, scenario_id: str) -> dict[str, Any]:
    root = project_root(folder)
    manifest = _read_manifest(root)
    sid = check_scenario_id(scenario_id)
    entries = manifest.get("scenarios", [])
    if sid not in {e.get("id") for e in entries}:
        raise ProjectError(f"Unknown scenario: {scenario_id!r}")
    if len(entries) <= 1:
        raise ProjectError("Cannot delete the project's only scenario.")
    _scenario_path(root, sid).unlink(missing_ok=True)
    manifest["scenarios"] = [e for e in entries if e.get("id") != sid]
    if manifest.get("active_scenario") == sid:
        manifest["active_scenario"] = manifest["scenarios"][0]["id"]
    manifest["updated_at"] = _now()
    _write_manifest(root, manifest)
    return project_summary(root)


def pin_pack(
    folder: str | Path,
    pack_id: str,
    version: str | None = None,
    sha256: str | None = None,
) -> dict[str, Any]:
    root = project_root(folder)
    manifest = _read_manifest(root)
    pin: dict[str, Any] = {"id": pack_id}
    if version:
        pin["version"] = version
    if sha256:
        pin["sha256"] = sha256
    manifest["pack"] = pin
    manifest["updated_at"] = _now()
    _write_manifest(root, manifest)
    return project_summary(root)


_SEARCH_LISTS = (
    "buses", "external_grids", "lines", "transformers", "loads",
    "static_generators", "generators", "storages", "shunts", "switches",
    "relays", "coordination_pairs", "annotations",
)


def search_project(folder: str | Path, query: str, limit: int = 50) -> dict[str, Any]:
    """Case-insensitive substring search over scenario element ids/names/text (B7).

    Works on a ``.volt`` project directory (all scenarios) or a plain folder
    of ``*.volt.json`` files. Returns capped, per-scenario-grouped matches.
    """
    needle = (query or "").strip().lower()
    if not needle:
        return {"query": query, "matches": [], "truncated": False}
    root = project_root(folder)
    files: list[tuple[str | None, Path]] = []
    if is_project_dir(root):
        manifest = _read_manifest(root)
        for entry in manifest.get("scenarios", []):
            files.append((entry.get("id"), root / entry.get("file", "")))
    elif root.is_dir():
        files = [(p.stem.removesuffix(".volt"), p) for p in sorted(root.glob("*.volt.json"))]
    else:
        raise ProjectError(f"Folder does not exist: {root}")
    matches: list[dict[str, Any]] = []
    truncated = False
    for scenario_id, path in files:
        if not path.is_file():
            continue
        try:
            grid = VoltGrid.model_validate_json(path.read_text(encoding="utf-8-sig"))
        except Exception:
            continue
        haystacks: list[tuple[str, str, str]] = [(grid.id, "", grid.name or "")]
        for list_name in _SEARCH_LISTS:
            for el in getattr(grid, list_name, []):
                text = getattr(el, "text", "") if list_name == "annotations" else ""
                haystacks.append((el.id, list_name, getattr(el, "name", "") or text))
        for eid, list_name, label in haystacks:
            if needle in eid.lower() or needle in label.lower():
                if len(matches) >= limit:
                    truncated = True
                    break
                matches.append(
                    {"scenario_id": scenario_id, "list": list_name, "id": eid, "name": label}
                )
        if truncated:
            break
    return {"query": query, "matches": matches, "truncated": truncated}


def load_grid_any(path: str | Path) -> dict[str, Any]:
    """Load a VoltGrid dict from a project directory or a single grid file."""
    target = Path(path).expanduser()
    if target.is_dir():
        root = target.resolve()
        manifest = _read_manifest(root)
        active = manifest.get("active_scenario")
        if not active:
            raise ProjectError(f"Project {root} has no active scenario.")
        return load_scenario(root, active)
    if target.is_file():
        return json.loads(target.read_text(encoding="utf-8-sig"))
    raise ProjectError(f"Path does not exist: {target}")
