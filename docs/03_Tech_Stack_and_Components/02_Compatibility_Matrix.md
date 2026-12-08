# Compatibility & Integration Matrix

## 1\. Component Integration Table

| Component | Layer | Language | License | Input / Output Format | Talks to Other Layers? | Integration Method |
| :---- | :---: | :---- | :---- | :---- | :---- | :---- |
| **Tauri v2 \+ React** | 0 | Rust / TS | MIT / Apache-2.0 | JSON / IPC / WebSockets | Hosts Layers 1, 3, 4, 5 UI | Native desktop shell \+ local Python sidecar |
| **React Flow (`@xyflow/react`)** | 1 | TypeScript | MIT | Canonical `VoltGrid` JSON | Reads/writes Layer 0 state; triggers Layer 2 | Direct React state \+ JSON-RPC |
| **pandapower** | 2 | Python | BSD-3-Clause | Python dict / JSON / `.raw` / `.xlsx` | Consumes `VoltGrid` JSON; outputs results JSON | Direct Python library import in FastAPI |
| **OpenDSS (`opendssdirect.py`)** | 2 | C++ / Python | BSD-3-Clause | `.dss` script / Python API / CSV | Consumes `VoltGrid` JSON \-\> `.dss` compiler | Direct Python C-API wrapper |
| **PyPSA** | 2 | Python | MIT | Pandas DataFrames / NetCDF / CSV | Consumes `VoltGrid` JSON \+ solar profiles | Direct Python library import |
| **ANDES** | 2 | Python | GPL-3.0 | PSS/E `.raw` \+ `.dyr` / JSON | Runs dynamic RMS stability | Separate local REST/MCP microservice (isolates GPL) |
| **IEEE 1584 & TCC Engine** | 2 | Python | Proprietary / MIT | JSON (Fault kA \+ Relay curves) | Reads Short Circuit output; feeds Layer 3 | Internal Python module (`scipy`/`numpy`) |
| **WeasyPrint \+ Jinja2** | 3 | Python | BSD-3-Clause | HTML/CSS \+ JSON \-\> PDF/DOCX | Reads Layers 1, 2, 4 outputs | Python backend service |
| **SQLite \+ Pydantic** | 4 | Python / SQL | Public Domain / MIT | SQL / JSON | Provides equipment specs to Layers 1, 2, 3 | Shared Python data models |
| **LangGraph \+ MCP Server** | 5 | Python | MIT | JSON-RPC / Tool schemas | Controls Layers 1, 2, 3, 4 via MCP tools | FastAPI SSE / stdio MCP server |

---

## 2\. Eliminating "Export/Import Hell": The Canonical Grid Schema (`VoltGrid JSON`)

Instead of passing files between `pandapower`, `OpenDSS`, `PyPSA`, and the CAD canvas, VoltEngine uses a **Single Source of Truth**:

1. **Canonical Data Model (`VoltGrid v1.0`):** A unified Pydantic/TypeScript JSON schema representing Buses, Branches (Lines/Cables/Transformers), Shunts, Generators/DERs, Loads, Protection Devices, and 2D Canvas coordinates `(x, y)`.  
2. **Bidirectional Adapters (In-Memory Compilers):**  
   * `VoltGrid -> pandapower.pandapowerNet` (takes \<5 ms in memory)  
   * `VoltGrid -> OpenDSS` commands via `opendssdirect.py` (no temp files needed)  
   * `VoltGrid -> PyPSA.Network` (for 8,760-hour renewable optimization)  
   * `PSS/E .raw <-> VoltGrid` (using `pandapower.converter.from_ppc` / custom `.raw` parser \+ `ELK.js` auto-layout)  
3. **Result Overlay:** Solver outputs (`res_bus`, `res_line`, `res_sc`, `thd_results`) attach directly back onto the `VoltGrid` node/edge IDs, immediately updating the SLD canvas badges and AI context.

---

## 3\. Code & Architecture Reuse from Civil Engineering AI App (`SAEngine`)

If you already built **SAEngine** (soil parser, OpenSees solver, BOQ agent, report generator), **\~55% to 65% of your architectural skeleton and non-domain code is directly reusable**:

| SAEngine Module (Civil) | VoltEngine Equivalent (EEE) | Reusability % | What Changes vs. What Stays |
| :---- | :---- | :---: | :---- |
| **IDE Shell, Auth, Git/Project Tree** | Layer 0 IDE Shell | **\~90%** | Almost 100% reusable; swap file extensions (`.sa` \-\> `.volt`) and icons. |
| **2D Structural Canvas** | Layer 1 SLD Canvas | **\~60%** | Pan/zoom, snapping, property inspector, and undo/redo stay; replace beams/columns with IEC electrical symbols & bus-branch topology rules. |
| **OpenSees Solver Wrapper** | Layer 2 (`pandapower`/`OpenDSS`) | **\~25%** | The async job queue, worker architecture, and error-catching pattern stay; the physics equations and input/output schemas are 100% new. |
| **BOQ & Costing Agent** | Layer 3 BOM & Cost Estimator | **\~75%** | Quantity takeoff engine, rate-card DB schema, and currency formatting stay; swap concrete/rebar tables for cables/transformers/breakers. |
| **PDF/DOCX Report Generator** | Layer 3 Compliance Reports | **\~85%** | Jinja2 \+ WeasyPrint pipeline stays intact; replace BNBC structural templates with BNBC/PGCB/DPDC electrical templates. |
| **LangGraph \+ MCP AI Orchestrator** | Layer 5 AI Assistant | **\~80%** | Agent loop, tool-calling harness, Bangla/English prompt pipelines, and citation logic stay; swap tool definitions for electrical tools. |
| **Overall Weighted Reuse** | **Full Platform** | **\~60%** | Saves **3–4 months** of foundational engineering time. |

