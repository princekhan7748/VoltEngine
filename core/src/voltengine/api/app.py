"""Local FastAPI service for VoltGrid validation and electrical studies."""

from __future__ import annotations

import os

import pandapower as pp
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from voltengine import __version__
from voltengine.benchmarks import list_benchmarks, load_benchmark
from voltengine.cgm.models import VoltGrid, json_schema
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
    options = payload.get("options", {})
    result = run_load_flow(
        grid,
        rules=payload.get("rules"),
        algorithm=options.get("algorithm", "nr"),
        enforce_q_lims=options.get("enforce_q_lims", False),
    )
    return result.model_dump()


@app.post("/studies/short-circuit")
def short_circuit(payload: dict) -> dict:
    try:
        grid = _grid(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        errors = exc.errors() if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        return {"study": "short_circuit", "converged": False, "messages": [str(errors)]}
    result = run_short_circuit(
        grid,
        rules=payload.get("rules"),
        fault=payload.get("fault", "3ph"),
        case=payload.get("case", "max"),
    )
    return result.model_dump()


@app.get("/benchmarks")
def benchmarks() -> list[str]:
    return list_benchmarks()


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
