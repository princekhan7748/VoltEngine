# MCP & LangGraph Agent Architecture

## 1\. Architectural Principle: Deterministic Math, Agentic Orchestration

An LLM must **never** perform floating-point load flow, short-circuit, or cable sizing math inside its weights. Instead, VoltEngine exposes every layer as an **MCP (Model Context Protocol) Tool Server**, and **LangGraph** orchestrates multi-step engineering workflows with deterministic verification loops.

---

## 2\. MCP Tool Registry Exposed to the AI Agent

### Layer 1 Tools (Topology & CAD)

* `get_network_summary()` \-\> Returns bus count, voltage levels, total load (MW/MVAR), generation, and connectivity islands.  
* `add_components(spec_json)` \-\> Validates schema via Pydantic, inserts buses/lines/transformers/DERs, triggers `ELK.js` layout.  
* `import_psse_raw(file_path)` \-\> Parses `.raw` file into `VoltGrid JSON`.

### Layer 2 Tools (Physics Solvers)

* `run_load_flow(algorithm="nr", enforce_q_lims=True)` \-\> Executes `pandapower.runpp()`, returns overloaded lines/transformers (\>80%) and voltage violations (\<0.95 or \>1.05 p.u.).  
* `run_short_circuit(fault_type="3ph", standard="iec60909")` \-\> Executes `pandapower.shortcircuit`, returns \$I\_k''\$, \$i\_p\$, and flags breakers exceeding breaking capacity.  
* `run_harmonics(max_order=25)` \-\> Compiles to `OpenDSS`, injects inverter/VFD harmonic spectra, returns THD-V and IEEE 519 pass/fail per bus.  
* `optimize_solar_bess(load_profile_csv, solar_irradiance_csv)` \-\> Runs `PyPSA` 8,760-hr optimization, returns optimal kWp, kWh BESS, and LCOE.

### Layer 3 & 4 Tools (Library, BOM & Reporting)

* `search_equipment_library(category, rating_min, voltage_kv)` \-\> Queries SQLite equipment catalog.  
* `generate_bom(currency="BDT")` \-\> Calculates cable lengths, switchgear counts, and estimated market cost.  
* `export_compliance_report(template="BNBC_2020_AUDIT", lang="en+bn")` \-\> Compiles PDF/DOCX report.

---

## 3\. LangGraph Execution Loop (Self-Correcting Engineering Agent)

```
[User Prompt]
      │
      ▼
┌─────────────────┐
│  Intent Router  │ ──(Q&A / Concept)──> [RAG over IEEE/BNBC/PGCB Grid Code] ──> [Reply]
└────────┬────────┘
         │ (Design / Simulation / Audit)
         ▼
┌─────────────────┐
│ Topology / Tool │ ──> Calls MCP Tool (e.g., add_components / run_load_flow)
│     Planner     │
└────────┬────────┘
         │
         ▼
┌─────────────────┐     Yes (Non-convergence / Violation)
│ Physics Verifier│ ──────────────────────────────────────┐
└────────┬────────┘                                       │
         │ No (Converged & Compliant)                     ▼
         │                                       ┌─────────────────┐
         │                                       │ Diagnostic Node │ (Identifies root cause
         │                                       │  (Max 3 Loops)  │  & proposes fix)
         ▼                                       └────────┬────────┘
┌─────────────────┐                                       │
│ Bangla/English  │ <─────────────────────────────────────┘
│ Result Narrator │ ──> Updates SLD Canvas + Streams Explanation + Git Diff
└─────────────────┘
```

