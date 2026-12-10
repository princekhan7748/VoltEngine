"""Thin Python SDK facade over VoltEngine core (ppspy-style ergonomics).

Entry points accept a ``.volt.json`` path (``str`` or ``Path``), a raw grid
dict, or a :class:`~voltengine.cgm.models.VoltGrid` object.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from voltengine.cgm.models import StudyResults, VoltGrid
from voltengine.packs.loader import list_packs, load_pack
from voltengine.reporting import generate_bom
from voltengine.solvers.studies import run_load_flow, run_short_circuit

_COLLECTIONS = (
    "buses",
    "lines",
    "transformers",
    "loads",
    "static_generators",
    "generators",
    "storages",
    "shunts",
    "switches",
    "external_grids",
)


def _load_grid(source: str | Path | dict[str, Any] | VoltGrid) -> VoltGrid:
    if isinstance(source, VoltGrid):
        return source
    if isinstance(source, dict):
        return VoltGrid.model_validate(source)
    path = Path(source)
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return VoltGrid.model_validate(data)


def _resolve_pack(
    pack_id: str | None, grid: VoltGrid, standards_root: str | Path | None
):
    """Resolve a standards pack like api/app.py: explicit id wins, else the
    grid's declared pack, else the first available pack. Loader errors with
    clear messages (e.g. unknown pack) propagate as-is."""
    if pack_id is not None:
        return load_pack(pack_id, root=standards_root)
    default_id = grid.standards_pack.id if grid.standards_pack else None
    if default_id:
        try:
            return load_pack(default_id, root=standards_root)
        except FileNotFoundError:
            pass
    available = [item["id"] for item in list_packs(root=standards_root)]
    if available:
        return load_pack(sorted(available)[0], root=standards_root)
    return None


def _default_currency(pack) -> str:
    default = pack.grid_defaults.get("default_currency")
    if default and default in pack.rates:
        return default
    if pack.rates:
        return sorted(pack.rates.keys())[0]
    raise ValueError(f"Pack '{pack.id}' has no rate currencies defined")


def open_grid(source: str | Path | dict[str, Any] | VoltGrid) -> VoltGrid:
    """Open a grid from a ``.volt.json`` path or a grid dict."""
    return _load_grid(source)


def save_grid(grid: VoltGrid | dict[str, Any], path: str | Path) -> Path:
    """Write a grid to ``path`` as ``model_dump_json(indent=2)``; returns path."""
    if isinstance(grid, dict):
        grid = VoltGrid.model_validate(grid)
    out = Path(path)
    out.write_text(grid.model_dump_json(indent=2), encoding="utf-8")
    return out


def load_flow(
    grid_or_path: str | Path | dict[str, Any] | VoltGrid,
    pack_id: str | None = None,
    standards_root: str | Path | None = None,
) -> StudyResults:
    """Run balanced AC load flow; pack rules loaded via loader when pack_id is
    given (else grid's standards pack / first available pack)."""
    grid = _load_grid(grid_or_path)
    pack = _resolve_pack(pack_id, grid, standards_root)
    result = run_load_flow(grid, rules=pack.rules if pack else None)
    if pack is not None:
        result.pack_id = pack.id
        result.pack_version = pack.version
    return result


def short_circuit(
    grid_or_path: str | Path | dict[str, Any] | VoltGrid,
    pack_id: str | None = None,
    fault: str = "3ph",
    case: str = "max",
    standard: str | None = None,
    standards_root: str | Path | None = None,
) -> StudyResults:
    """Run a short-circuit study (explicit ``standard`` wins over pack rules)."""
    grid = _load_grid(grid_or_path)
    pack = _resolve_pack(pack_id, grid, standards_root)
    result = run_short_circuit(
        grid,
        rules=pack.rules if pack else None,
        fault=fault,
        case=case,
        standard=standard,
    )
    if pack is not None:
        result.pack_id = pack.id
        result.pack_version = pack.version
    return result


def bom(
    grid_or_path: str | Path | dict[str, Any] | VoltGrid,
    pack_id: str | None = None,
    currency: str | None = None,
    standards_root: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a BOM report. Currency defaults to the pack's
    ``grid_defaults.default_currency``, else the first sorted rate currency."""
    grid = _load_grid(grid_or_path)
    pack = _resolve_pack(pack_id, grid, standards_root)
    if pack is None:
        raise ValueError("No standards pack available for BOM; pass pack_id or configure standards")
    if currency is None:
        currency = _default_currency(pack)
    return generate_bom(grid, pack, currency)

__all__ = ["open_grid", "save_grid", "load_flow", "short_circuit", "bom"]
