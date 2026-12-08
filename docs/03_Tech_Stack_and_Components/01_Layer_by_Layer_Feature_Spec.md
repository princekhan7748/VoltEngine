# Layer-by-Layer Feature Specification & Component Mapping

## Layer 0: IDE Shell (Project Tree, Git Versioning, Live Collab, AI Panel)

* **Best Open-Source Components:**  
  * Desktop/Web Shell: **Tauri v2** (Rust \+ Webview, \<15 MB binary, offline-first) or **Electron** \+ **React/TypeScript**.  
  * Versioning: **libgit2 / isomorphic-git** storing human-readable JSON/YAML grid schemas (`network.volt.json`) so `git diff` shows exact parameter changes.  
  * Live Collab: **Yjs** (CRDT) over WebSockets for multi-user SLD editing.  
* **Strict Layer 0 Feature Checklist:**  
  - [ ] Multi-file project explorer (`.volt` workspace, scenarios, libraries, reports)  
  - [ ] Built-in Git commit, branch, diff viewer (visualizing changed bus/line parameters)  
  - [ ] Multi-tab workspace (SLD Canvas, Data Table Grid, TCC Plotter, Code/Script Console)  
  - [ ] Dockable AI Assistant side-panel & command palette (`Ctrl+K`)  
* **Effort Estimate:** **Medium** (4–6 weeks for single-user IDE \+ Git; \+4 weeks for live CRDT collab).

---

## Layer 1: Single-Line Diagram (SLD) & CAD Canvas

* **Best Open-Source Components:**  
  * **React Flow (`@xyflow/react`)** or **Konva.js (`react-konva`)** for high-performance 2D node-edge electrical diagrams with custom IEC/IEEE symbols (buses, 2/3-winding transformers, breakers, CTs/PTs, PV inverters, BESS, motors).  
  * **ELK.js (`elkjs`)** for automatic orthogonal/hierarchical SLD layout when importing headless `.raw` or `.py` networks.  
  * **ezdxf** (Python) for AutoCAD `.dxf` export/import.  
* **Strict Layer 1 Feature Checklist:**  
  - [ ] Drag-and-drop IEC 60617 & IEEE Std 315 electrical symbol palette  
  - [ ] Bus-branch and node-breaker topology snapping with live connectivity validation  
  - [ ] Live overlay badges on canvas (bus voltage p.u., line % loading, fault kA, breaker open/close toggle)  
  - [ ] Auto-layout engine for imported PSS/E `.raw` / `pandapower` models  
  - [ ] Export SLD to SVG, high-res PDF, and AutoCAD `.dxf`  
* **Effort Estimate:** **Medium–Hard** (6–8 weeks for a crisp, fast electrical SLD editor).

---

## Layer 2: Power System Analysis Engines

* **Best Open-Source Components (DO NOT build solvers from scratch):**  
  * **Load Flow & Optimal Power Flow:** `pandapower` (balanced) \+ `OpenDSS` (`opendssdirect.py` for unbalanced 3-phase distribution).  
  * **Short Circuit:** `pandapower.shortcircuit` (IEC 60909: 3-phase, line-to-ground, peak, thermal current) \+ `OpenDSS` (unbalanced faults).  
  * **Harmonics:** `OpenDSS` (frequency scan mode, THD, IEEE 519 compliance checks).  
  * **Renewables & Microgrid Sizing:** `PyPSA` (multi-period solar \+ BESS \+ grid dispatch optimization).  
  * **Protection Coordination (TCC):** Custom Python module using `scipy` \+ `Plotly`/`ECharts` log-log plotting over standard IEC 60255 / IEEE C37.112 relay curves \+ manufacturer fuse/MCCB curves.  
  * **Arc Flash:** Custom Python implementation of **IEEE 1584-2018** empirical equations (open-source Python implementations exist on GitHub; takes \~500 lines of verified math using fault current from `pandapower` and clearing time from Layer 2 Protection).  
  * **Dynamic Stability (Phase 2):** `ANDES` (Python RMS transient stability; note GPLv3 isolation via microservice) or `OpenDSS` dynamic mode.  
* **Strict Layer 2 Feature Checklist:**  
  - [ ] AC/DC Load Flow (Newton-Raphson) with voltage/thermal violation highlighting  
  - [ ] IEC 60909 Short Circuit (\$I\_k''\$, \$i\_p\$, \$I\_{th}\$) & breaker interrupting duty check  
  - [ ] Time-Current Characteristic (TCC) curve plotter & relay pickup/TMS coordination  
  - [ ] IEEE 1584-2018 Arc Flash incident energy (\$\\text{cal/cm}^2\$), boundary, and PPE category  
  - [ ] Harmonic distortion (THD-V, THD-I) analysis for VFD/solar inverter loads  
  - [ ] Solar \+ BESS hosting capacity & 24-hour quasi-dynamic profile simulation  
* **Effort Estimate:** **Hard** (6 weeks for Load Flow \+ Short Circuit \+ TCC; \+6 weeks for Arc Flash \+ Harmonics \+ PyPSA renewables).

---

## Layer 3: Manufacturing, Field, BOM & Regulatory Reporting

* **Best Open-Source Components:**  
  * **WeasyPrint** (HTML/CSS \-\> crisp engineering PDF reports) \+ **python-docx** (editable Word reports) \+ **openpyxl** (Excel BOM schedules).  
  * **Jinja2** templates pre-formatted for **RAJUK, DPDC, DESCO, BREB, PGCB, and BNBC 2020** electrical submission standards.  
* **Strict Layer 3 Feature Checklist:**  
  - [ ] Automated Bill of Materials (BOM) extraction from SLD (cables by length/size, transformers, ACB/MCCB/MCB, CT/PT, PFI capacitor banks)  
  - [ ] Localized Cost Estimator (BDT / INR / USD unit rate database for Bangladeshi & Indian markets)  
  - [ ] One-click Compliance Report Generator (SLD \+ Load Flow \+ Short Circuit \+ Cable Sizing \+ Arc Flash Labels)  
  - [ ] Printable switchgear Arc Flash warning sticker generator  
* **Effort Estimate:** **Easy–Medium** (3–4 weeks).

---

## Layer 4: Component Library & Arsenal

* **Best Open-Source Components:**  
  * **SQLite** (local-first embedded DB) \+ **PostgreSQL** (cloud community registry) \+ **Pydantic** strict electrical parameter schemas.  
* **Strict Layer 4 Feature Checklist:**  
  - [ ] Pre-loaded standard IEC/IEEE cables (XLPE/PVC Cu & Al), transformers (11/0.4kV, 33/11kV, 132/33kV), circuit breakers, and relays  
  - [ ] South Asian manufacturer presets (Energypac, Adex, Walton, ABB, Schneider, Siemens, Havells, Sungrow, Huawei inverters)  
  - [ ] Personal & team custom component library with JSON/CSV import  
* **Effort Estimate:** **Easy** (2–3 weeks).

---

## Layer 5: AI Layer ("Talk to Your Grid")

* **Best Open-Source Components:**  
  * **LangGraph** (Python stateful agent orchestration) \+ **MCP (Model Context Protocol)** server exposing deterministic Layer 1–4 tools.  
  * **LiteLLM** (supports Claude, Gemini, GPT-4o, and local Ollama models like Qwen/Llama for offline air-gapped utility use).  
* **Strict Layer 5 Feature Checklist:**  
  - [ ] Prompt \-\> Topology Generator (e.g., *"Design a 2x1500 kVA 11/0.4kV RMG factory substation with 500 kWp rooftop solar"*)  
  - [ ] Neuro-Symbolic Fault & Convergence Debugger (reads solver logs \+ network graph, explains root cause in Bangla or English)  
  - [ ] Auto-Sizing & Auto-Fix Agent (flags overloaded cables/transformers and proposes compliant upgrades)  
  - [ ] Natural Language Report Narrator (writes executive summaries in English or formal Bangla)  
* **Effort Estimate:** **Medium** (4–6 weeks).