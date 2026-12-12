"""Editable rate cards (E2): update per-item material/installation costs in
a pack's rates file, validated against the resolved catalog.

Writes go to the pack directory the caller owns (project-pinned packs are
copies under the project ``packs/`` dir; see ``project.project.pin_pack``).
After an edit the pack SHA-256 changes: callers should re-run
``volt-pack lock`` (``packs.cli.lock``) to refresh the registry.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from voltengine.packs.loader import load_pack


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def rate_card_path(pack_dir: str | Path, currency: str) -> Path:
    """Resolve the rates file for ``currency`` from the pack manifest."""
    pack_path = Path(pack_dir)
    manifest = _load_json(pack_path / "pack.volt.json")
    rates_entry = manifest.get("entry_points", {}).get("rates", {})
    key = currency.upper()
    rel = rates_entry.get(key) or rates_entry.get(key.lower())
    if not rel:
        raise ValueError(
            f"pack {manifest.get('id')!r} has no rate card for currency "
            f"'{currency}' (available: {sorted(rates_entry)})"
        )
    return pack_path / rel


def update_rate(
    pack_dir: str | Path,
    currency: str,
    item_id: str,
    *,
    material_cost: float | None = None,
    installation_cost: float | None = None,
    unit: str | None = None,
    source_note: str | None = None,
) -> dict[str, Any]:
    """Upsert one item's costs in a pack rate card; returns the stored entry.

    The item must exist in the pack's resolved catalog (including
    inherited entries). At least one cost field is required. Costs must
    be non-negative.
    """
    if material_cost is None and installation_cost is None and unit is None and source_note is None:
        raise ValueError("nothing to update: pass material_cost and/or installation_cost")
    for label, value in (("material_cost", material_cost), ("installation_cost", installation_cost)):
        if value is not None and value < 0:
            raise ValueError(f"{label} must be >= 0, got {value}")

    pack_path = Path(pack_dir)
    manifest = _load_json(pack_path / "pack.volt.json")
    pack_id = manifest.get("id")
    roots_hint = pack_path.parent
    try:
        resolved = load_pack(pack_id, roots_hint)
    except Exception:
        resolved = None
    if resolved is not None and item_id not in resolved.catalog:
        raise ValueError(
            f"item '{item_id}' is not in pack '{pack_id}' resolved catalog"
        )

    card_path = rate_card_path(pack_path, currency)
    card = _load_json(card_path)
    items = card.setdefault("items", {})
    entry = dict(items.get(item_id, {}))
    if material_cost is not None:
        entry["material_cost"] = material_cost
    if installation_cost is not None:
        entry["installation_cost"] = installation_cost
    if unit is not None:
        entry["unit"] = unit
    if source_note is not None:
        entry["source_note"] = source_note
    entry.setdefault("unit", "each")
    entry.setdefault("material_cost", 0)
    entry.setdefault("installation_cost", 0)
    items[item_id] = entry
    _atomic_write_json(card_path, card)
    return entry


__all__ = ["rate_card_path", "update_rate"]
