"""Standards-pack install / rollback (B4).

A pack source is a folder containing ``pack.volt.json``, a ``.zip`` of one
(such a zip may wrap the pack in a single top-level folder), or a folder of
packs. Installation validates the manifest, trial-loads the pack through
the normal loader, and only then replaces the destination — the previous
version is moved to ``<root>/.backups/<pack-id>/<version>-<sha8>-<ts>/`` so
:func:`rollback_pack` can restore it. Nothing here touches the network;
"from the voltengine-standards repo" means a local checkout/clone folder.
"""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .loader import _root as _packs_root
from .loader import compute_pack_sha256, load_pack
from .models import PackManifest

BACKUPS_DIR = ".backups"
_MAX_ZIP_BYTES = 200 * 1024 * 1024


class PackInstallError(RuntimeError):
    """Raised for invalid sources, existing destinations or failed checks."""


def _safe_id(pack_id: str) -> str:
    if not pack_id or "/" in pack_id or "\\" in pack_id or ".." in pack_id or pack_id in (".", ".."):
        raise PackInstallError(f"Invalid pack id: {pack_id!r}")
    return pack_id


def _manifest_of(pack_dir: Path) -> PackManifest:
    manifest_path = pack_dir / "pack.volt.json"
    if not manifest_path.is_file():
        raise PackInstallError(f"No pack.volt.json in {pack_dir}")
    try:
        return PackManifest.model_validate_json(manifest_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise PackInstallError(f"Invalid pack manifest in {pack_dir}: {exc}") from exc


def _extract_zip(source: Path, dest: Path) -> Path:
    total = 0
    with zipfile.ZipFile(source) as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if dest.resolve() not in target.parents and target != dest.resolve():
                raise PackInstallError(f"Unsafe zip entry: {member.filename!r}")
            total += member.file_size
            if total > _MAX_ZIP_BYTES:
                raise PackInstallError("Zip archive exceeds the 200 MiB install limit.")
        zf.extractall(dest)
    # Pack at archive root, or wrapped in one top-level folder.
    if (dest / "pack.volt.json").is_file():
        return dest
    children = [p for p in dest.iterdir() if p.is_dir()]
    if len(children) == 1 and (children[0] / "pack.volt.json").is_file():
        return children[0]
    raise PackInstallError("Zip does not contain a pack (no pack.volt.json).")


def _stage(source: Path, staging_root: Path) -> list[Path]:
    """Return the pack directories contained in *source* (already validated)."""
    if source.is_file() and source.suffix.lower() == ".zip":
        return [_extract_zip(source, staging_root / "extracted")]
    if source.is_dir():
        if (source / "pack.volt.json").is_file():
            return [source]
        packs = [p for p in sorted(source.iterdir()) if p.is_dir() and (p / "pack.volt.json").is_file()]
        if packs:
            return packs
    raise PackInstallError(
        f"Pack source must be a pack folder, a folder of packs, or a .zip of one: {source}"
    )


def _backup_existing(root: Path, pack_id: str) -> Path | None:
    dest = root / pack_id
    if not dest.exists():
        return None
    try:
        version = _manifest_of(dest).version
        sha8 = compute_pack_sha256(dest)[:8]
    except Exception:
        version, sha8 = "unknown", "nosha"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    backup = root / BACKUPS_DIR / pack_id / f"{version}-{sha8}-{stamp}"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(dest), str(backup))
    return backup


def list_backups(pack_id: str, root: str | Path | None = None) -> list[dict[str, Any]]:
    pid = _safe_id(pack_id)
    backups_dir = _packs_root(root) / BACKUPS_DIR / pid
    out: list[dict[str, Any]] = []
    if backups_dir.is_dir():
        for folder in sorted(backups_dir.iterdir(), key=lambda p: p.name):
            if folder.is_dir():
                try:
                    manifest = _manifest_of(folder)
                    version = manifest.version
                except PackInstallError:
                    version = folder.name.split("-", 1)[0]
                out.append({"pack_id": pid, "version": version, "path": str(folder), "name": folder.name})
    return out


def _install_one(pack_dir: Path, root: Path, force: bool) -> dict[str, Any]:
    manifest = _manifest_of(pack_dir)
    pid = _safe_id(manifest.id)
    # Entry-point files referenced by the manifest must exist.
    for rel in (manifest.entry_points or {}).values():
        rels = rel.values() if isinstance(rel, dict) else [rel] if isinstance(rel, str) else rel
        for item in rels or []:
            if isinstance(item, str) and not (pack_dir / item).exists():
                raise PackInstallError(f"Pack {pid} references missing file: {item}")
    sha256 = compute_pack_sha256(pack_dir)
    dest = root / pid
    if dest.exists():
        if compute_pack_sha256(dest) == sha256:
            return {"id": pid, "version": manifest.version, "sha256": sha256, "path": str(dest), "status": "unchanged", "backup": None}
        if not force:
            raise PackInstallError(
                f"Pack {pid} already installed at a different version/hash. "
                "Retry with force=true to replace it (the old version is kept for rollback)."
            )
    root.mkdir(parents=True, exist_ok=True)
    backup = _backup_existing(root, pid)
    try:
        shutil.copytree(pack_dir, dest)
        load_pack(pid, root=root)
    except Exception as exc:
        shutil.rmtree(dest, ignore_errors=True)
        if backup is not None and backup.exists():
            shutil.move(str(backup), str(dest))
        raise PackInstallError(f"Pack {pid} failed validation after install, rolled back: {exc}") from exc
    return {
        "id": pid,
        "version": manifest.version,
        "sha256": sha256,
        "path": str(dest),
        "status": "installed",
        "backup": str(backup) if backup else None,
    }


def install_pack(
    source: str | Path,
    root: str | Path | None = None,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Install one pack (or every pack in a folder of packs) into the packs root."""
    src = Path(source).expanduser()
    if not src.exists():
        raise PackInstallError(f"Pack source does not exist: {src}")
    packs_root = _packs_root(root)
    with tempfile.TemporaryDirectory(prefix="volt-pack-") as tmp:
        staged = _stage(src.resolve(), Path(tmp))
        return [_install_one(pack_dir, packs_root, force) for pack_dir in staged]


def rollback_pack(pack_id: str, root: str | Path | None = None) -> dict[str, Any]:
    """Restore the most recent backup of *pack_id* (current install is backed up)."""
    pid = _safe_id(pack_id)
    packs_root = _packs_root(root)
    backups = list_backups(pid, root=packs_root)
    if not backups:
        raise PackInstallError(f"No backups available to roll back {pid}.")
    latest = Path(backups[-1]["path"])
    _backup_existing(packs_root, pid)
    dest = packs_root / pid
    shutil.move(str(latest), str(dest))
    try:
        manifest = _manifest_of(dest)
    except PackInstallError as exc:
        raise PackInstallError(f"Rollback of {pid} produced an invalid pack: {exc}") from exc
    return {
        "id": pid,
        "version": manifest.version,
        "sha256": compute_pack_sha256(dest),
        "path": str(dest),
        "status": "rolled_back",
        "from_backup": str(latest),
    }
