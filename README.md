# VoltEngine

An open-core, AI-native, local-first **power systems IDE**. Draw a single-line diagram, run
deterministic load flow and IEC 60909 short circuit, check the results against a pluggable
regional **Standards Pack**, and export a multi-currency BOM and a compliance report.

> Status: **Milestone 1–2 foundation** (December 2026). See `docs/` for the full product spec.

## Repository layout

| Path | What it is |
|---|---|
| `core/` | Python 3.12 package `voltengine`: VoltGrid v1.0 Canonical Grid Model, pandapower solver bridge, rule checks, FastAPI sidecar |
| `standards/` | `voltengine-standards`: pack schemas, `pack-iec-global`, `pack-ansi-us`, registry |
| `apps/web/` | React 19 + React Flow IDE (SLD canvas, inspector, results). Tauri v2 desktop shell wraps it later |
| `examples/` | Sample `.volt.json` grids |
| `docs/` | Product spec, market research, architecture, UI mockups |

## Architecture in one paragraph

Everything is stored in one **VoltGrid JSON** file (`core/src/voltengine/cgm/models.py`): buses,
branches, equipment ratings, canvas layout and the last study results, keyed by stable ids.
Solvers never own the data: an in-memory compiler turns VoltGrid into a `pandapowerNet`,
runs the study, and maps results back onto the same ids. Country rules (voltage bands,
voltage-drop limits, breaker duty margins) live in Standards Packs, never in core.

## Quick start (core)

```bash
py -3.12 -m venv .venv
.venv/Scripts/pip install -e core[dev]
.venv/Scripts/pytest core
.venv/Scripts/voltengine-api          # http://127.0.0.1:8765/docs
```

## License

Apache-2.0. See `LICENSE`.
