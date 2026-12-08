# Recommended System Architecture & Tech Stack Decision

## 1\. Recommended Tech Stack (And Why)

* **Desktop & Web Shell: Tauri v2 (Rust) \+ React 19 \+ TypeScript**  
  * *Why not Electron?* Electron bundles a full Chromium \+ Node runtime (\~150–250 MB) and consumes heavy RAM. Tauri v2 produces a \~15 MB native binary for Windows/macOS/Linux while sharing the exact same React codebase as a cloud web app.  
  * *Why not Rust for CAD right now?* Writing a custom 2D CAD engine in Rust (`wgpu`/`egui`) takes 6+ months and isolates you from web ecosystems. Use **React Flow (`@xyflow/react`)** or **Konva.js** in TypeScript now; only move heavy rendering to Rust/WebGL if users load \>5,000 buses on screen.  
* **Computation & Backend Engine: Python 3.12 \+ FastAPI \+ Pydantic v2**  
  * *Why?* Power system open-source dominance (`pandapower`, `OpenDSS`, `PyPSA`, `NumPy`, `SciPy`) is 95% Python. Running FastAPI as a local sidecar process inside Tauri gives **zero-latency offline execution** (crucial for Bangladeshi factories/substations with unstable internet) while deploying identically to Docker/Cloud for team collaboration.  
* **Database & Versioning: SQLite (Local) \+ Git (`libgit2`) \+ PostgreSQL (Cloud Registry)**  
  * *Why?* Every `.volt` project is a folder containing `grid.volt.json`, `scenarios/`, and `reports/`. Engineers get real `git diff`, branching, and rollback without proprietary binary corruption.  
* **AI Orchestration: LangGraph \+ Model Context Protocol (MCP)**  
  * *Why?* Exposing Layer 1–4 functions as strict MCP tools guarantees that the LLM **never guesses math**—it must invoke `run_load_flow()`, `run_short_circuit()`, or `check_cable_ampacity()` and interpret the verified numerical outputs.

---

## 2\. System Architecture Diagram (Text Representation)

```
+-----------------------------------------------------------------------------------+
|                        LAYER 0: TAURI v2 / WEB IDE SHELL                          |
|  [Project Explorer]   [Git Diff/History]   [Multi-Tab Workspace]   [AI Panel]     |
+-----------------------------------------+-----------------------------------------+
                                          | JSON-RPC / WebSockets (Localhost/Cloud)
+-----------------------------------------v-----------------------------------------+
|                    CANONICAL STATE: VOLTGRID JSON + SQLITE DB                     |
|         (Buses, Lines, Transformers, DERs, Relays, 2D Coordinates, BOM)           |
+---------------+-------------------------+-------------------------+---------------+
                |                         |                         |
+---------------v---------------+ +-------v---------------+ +-------v---------------+
| LAYER 1: SLD / CAD ENGINE     | | LAYER 2: SOLVER HUB   | | LAYER 5: AI AGENT     |
| - React Flow / Konva Canvas   | | - pandapower (LF/SC)  | | - LangGraph Router    |
| - IEC/IEEE Symbol Library     | | - OpenDSS (Harm/3-ph) | | - MCP Tool Server     |
| - ELK.js Auto-Layout          | | - PyPSA (Solar/BESS)  | | - Bangla/EN Explainer |
| - ezdxf AutoCAD Export        | | - IEEE 1584 ArcFlash  | | - Topology Generator  |
+-------------------------------+ +-------+---------------+ +-----------------------+
                                          |
                        +-----------------v-----------------+
                        | LAYER 3 & 4: FIELD & ARSENAL      |
                        | - Equipment DB (BD/IN/IEC Specs)  |
                        | - Automated BOM & BDT Costing     |
                        | - WeasyPrint RAJUK/PGCB Reports   |
                        +-----------------------------------+
```

