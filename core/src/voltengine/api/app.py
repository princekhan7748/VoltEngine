"""Local FastAPI service for VoltGrid validation and electrical studies."""

from __future__ import annotations

import os
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandapower as pp
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from voltengine import __version__
from voltengine.benchmarks import list_benchmarks, load_benchmark
from voltengine.cgm.models import VoltGrid, json_schema
from voltengine.packs.loader import list_packs as _list_packs, load_pack
from voltengine.packs.loader import DEFAULT_STANDARDS
from voltengine.solvers.studies import run_load_flow, run_short_circuit

app = FastAPI(title="VoltEngine Solver API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "tauri://localhost",
        "http://tauri.localhost",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _grid(data) -> VoltGrid:
    """Accept either an embedded grid object or the object itself."""
    payload = data.get("grid", data) if isinstance(data, dict) else data
    return VoltGrid.model_validate(payload)


@lru_cache(maxsize=32)
def _cached_pack(pack_id: str):
    """Load and retain resolved packs for repeated API studies."""
    try:
        return load_pack(pack_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown standards pack: {pack_id}") from exc


def _study_pack(payload: dict[str, Any], grid: VoltGrid) -> tuple[Any, str | None, str | None]:
    """Resolve study rules and pack metadata according to request precedence."""
    explicit_pack_id = payload.get("pack_id")
    if explicit_pack_id is not None:
        pack = _cached_pack(explicit_pack_id)
    else:
        default_id = grid.standards_pack.id if grid.standards_pack else None
        available_ids = {item["id"] for item in _list_packs()}
        pack = _cached_pack(default_id) if default_id in available_ids else None
    rules = payload.get("rules") if "rules" in payload else (pack.rules if pack else None)
    return rules, (pack.id if pack else None), (pack.version if pack else None)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__, "pandapower": pp.__version__}


@app.get("/schema/voltgrid")
def schema() -> dict:
    return json_schema()


@app.post("/validate")
def validate(payload: dict) -> dict:
    try:
        if not isinstance(payload, dict) or "buses" not in payload.get("grid", {}):
            raise ValueError("Grid must explicitly include its buses collection.")
        _grid(payload)
        return {"valid": True, "errors": []}
    except (ValidationError, TypeError, ValueError) as exc:
        errors = exc.errors() if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        return {"valid": False, "errors": errors}


@app.post("/studies/load-flow")
def load_flow(payload: dict) -> dict:
    try:
        grid = _grid(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        errors = exc.errors() if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        return {"study": "load_flow", "converged": False, "messages": [str(errors)]}
    rules, pack_id, pack_version = _study_pack(payload, grid)
    options = payload.get("options", {})
    result = run_load_flow(
        grid,
        rules=rules,
        algorithm=options.get("algorithm", "nr"),
        enforce_q_lims=options.get("enforce_q_lims", False),
    )
    result.pack_id = pack_id
    result.pack_version = pack_version
    return result.model_dump()


@app.post("/studies/short-circuit")
def short_circuit(payload: dict) -> dict:
    try:
        grid = _grid(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        errors = exc.errors() if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        return {"study": "short_circuit", "converged": False, "messages": [str(errors)]}
    rules, pack_id, pack_version = _study_pack(payload, grid)
    result = run_short_circuit(
        grid,
        rules=rules,
        fault=payload.get("fault", "3ph"),
        case=payload.get("case", "max"),
    )
    result.pack_id = pack_id
    result.pack_version = pack_version
    return result.model_dump()


@app.get("/benchmarks")
def benchmarks() -> list[str]:
    return list_benchmarks()


@app.get("/packs")
def packs() -> list[dict[str, Any]]:
    """List available standards packs and their user-facing metadata."""
    result = []
    for item in _list_packs():
        root = Path(os.getenv("VOLTENGINE_STANDARDS", str(DEFAULT_STANDARDS)))
        packs_root = root if root.name == "packs" else root / "packs"
        manifest_path = packs_root / item["id"] / "pack.volt.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            manifest = {}
        summary: dict[str, Any] = {
            "id": item["id"],
            "version": item["version"],
            "name": manifest.get("name", item["id"]),
        }
        frequency = manifest.get("frequency_hz", manifest.get("grid_defaults", {}).get("frequency_hz"))
        if frequency is not None:
            summary["frequency_hz"] = frequency
        result.append(summary)
    return result


@app.get("/benchmarks/{name}")
def benchmark(name: str) -> dict:
    return load_benchmark(name).model_dump(mode="json")


def main() -> None:
    """Launch the local API used by the desktop application."""
    import uvicorn

    uvicorn.run(
        "voltengine.api.app:app",
        host="127.0.0.1",
        port=int(os.environ.get("VOLTENGINE_PORT", "8765")),
    )


if __name__ == "__main__":
    main()

