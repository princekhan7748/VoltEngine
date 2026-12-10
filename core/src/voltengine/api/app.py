"""Local FastAPI service for VoltGrid validation and electrical studies."""

from __future__ import annotations

import os
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandapower as pp
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from voltengine import __version__
from voltengine.benchmarks import list_benchmarks, load_benchmark
from voltengine.cgm.models import VoltGrid, json_schema
from voltengine.packs.loader import list_packs as _list_packs, load_pack
from voltengine.packs.loader import DEFAULT_STANDARDS
from voltengine.solvers.studies import run_load_flow, run_short_circuit
from voltengine.reporting import generate_bom, render_compliance_report, render_compliance_pdf
from voltengine.project.gitversion import (
    GitUnavailableError,
    NotARepoError,
    commit_snapshot,
    init_repo,
    log_entries,
    repo_status,
)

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


def _resolve_pack_for_bom(payload: dict[str, Any], grid: VoltGrid):
    """Resolve pack for BOM/report endpoints, using grid's pack or explicit pack_id."""
    explicit_pack_id = payload.get("pack_id")
    if explicit_pack_id is not None:
        return _cached_pack(explicit_pack_id)

    default_id = grid.standards_pack.id if grid.standards_pack else None
    available_ids = {item["id"] for item in _list_packs()}
    if default_id and default_id in available_ids:
        return _cached_pack(default_id)

    # Fallback: first available pack
    if available_ids:
        return _cached_pack(sorted(available_ids)[0])

    raise HTTPException(status_code=404, detail="No standards packs available")


def _default_currency(pack) -> str:
    """Determine default currency for a pack."""
    # Check grid_defaults for default_currency
    default = pack.grid_defaults.get("default_currency")
    if default and default in pack.rates:
        return default
    # Fallback: first available currency
    if pack.rates:
        return sorted(pack.rates.keys())[0]
    raise HTTPException(status_code=400, detail=f"Pack '{pack.id}' has no rate currencies defined")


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
        standard=payload.get("standard"),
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

        # Load resolved pack for sha256 and currencies
        try:
            pack = load_pack(item["id"], root)
            summary["sha256"] = pack.sha256
            summary["currencies"] = sorted(pack.rates.keys())
        except Exception:
            summary["sha256"] = None
            summary["currencies"] = []

        result.append(summary)
    return result


@app.post("/bom")
def bom(payload: dict) -> dict:
    """Generate a Bill of Materials for the given grid and pack."""
    try:
        grid = _grid(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        errors = exc.errors() if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        raise HTTPException(status_code=400, detail={"errors": errors})

    pack = _resolve_pack_for_bom(payload, grid)

    currency = payload.get("currency") or _default_currency(pack)

    try:
        result = generate_bom(grid, pack, currency)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return result


@app.post("/report/compliance")
def compliance_report(payload: dict) -> Response:
    """Generate an HTML compliance report for the given grid and pack."""
    try:
        grid = _grid(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        errors = exc.errors() if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        raise HTTPException(status_code=400, detail={"errors": errors})

    pack = _resolve_pack_for_bom(payload, grid)

    try:
        html = render_compliance_report(grid, pack)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {exc}")

    return Response(content=html, media_type="text/html")


@app.post("/report/compliance-pdf")
def compliance_report_pdf(payload: dict) -> Response:
    """Generate a PDF compliance report for the given grid and pack."""
    try:
        grid = _grid(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        errors = exc.errors() if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        raise HTTPException(status_code=400, detail={"errors": errors})

    pack = _resolve_pack_for_bom(payload, grid)

    try:
        pdf_bytes = render_compliance_pdf(grid, pack)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF report generation failed: {exc}") from exc

    return Response(content=pdf_bytes, media_type="application/pdf")


@app.get("/benchmarks/{name}")
def benchmark(name: str) -> dict:
    return load_benchmark(name).model_dump(mode="json")


# --- Project-folder Git versioning ---------------------------------------
# The sidecar is a local-only tool (127.0.0.1); ``folder`` is the directory
# of the project file the user opened/saved from the desktop dialog, i.e.
# the same trust boundary as the file Open/Save flow. Nothing here runs on
# a schedule or touches the network.


def _git_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (GitUnavailableError, NotARepoError)):
        status = 409
    elif isinstance(exc, NotADirectoryError):
        status = 404
    else:
        status = 400
    return HTTPException(status_code=status, detail=str(exc))


@app.post("/project/git-init")
def git_init(payload: dict) -> dict:
    folder = payload.get("folder")
    if not folder:
        raise HTTPException(status_code=400, detail="folder is required")
    try:
        return init_repo(folder)
    except (RuntimeError, NotADirectoryError) as exc:
        raise _git_error(exc) from exc


@app.get("/project/git-status")
def git_status(folder: str) -> dict:
    try:
        return repo_status(folder)
    except (RuntimeError, NotADirectoryError) as exc:
        raise _git_error(exc) from exc


@app.post("/project/git-commit")
def git_commit(payload: dict) -> dict:
    folder = payload.get("folder")
    if not folder:
        raise HTTPException(status_code=400, detail="folder is required")
    try:
        return commit_snapshot(folder, payload.get("message") or "VoltEngine snapshot")
    except (RuntimeError, NotADirectoryError) as exc:
        raise _git_error(exc) from exc


@app.get("/project/git-log")
def git_log(folder: str, limit: int = 20) -> list[dict]:
    try:
        return log_entries(folder, limit)
    except (RuntimeError, NotADirectoryError) as exc:
        raise _git_error(exc) from exc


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
