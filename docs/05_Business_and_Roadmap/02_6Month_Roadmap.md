# 6-Month MVP Roadmap (Realistic for a Student/Lean Engineering Team)

## Golden Rule for Months 1–6

**Do NOT build Arc Flash, Harmonics, EMT Stability, or Live CRDT Collab in the first 6 months.** Ship an ultra-fast, rock-solid **SLD \+ Load Flow \+ Short Circuit \+ AI Explainer \+ BOM** MVP that engineers actually use daily.

---

## Month 1: Canonical Schema & Core Solver Bridge

* **Deliverables:**  
  * Define `VoltGrid v1.0` JSON schema (Pydantic \+ TypeScript).  
  * Build in-memory compiler connecting `VoltGrid JSON` \<-\> `pandapower` (AC Load Flow \+ IEC 60909 Short Circuit).  
  * Import/validate standard IEEE 9-bus, 14-bus, 33-bus distribution networks, and PSS/E `.raw` files.  
* **Exit Criteria:** 100% numerical match with `pandapower` & ETAP benchmark cases.

## Month 2: IDE Shell & Single-Line Diagram (SLD) Canvas

* **Deliverables:**  
  * Wrap React frontend in Tauri v2 desktop shell with local project folder \+ Git versioning (`isomorphic-git` / `libgit2`).  
  * Build SLD canvas using React Flow (`@xyflow/react`) with IEC symbols (Bus, Ext Grid, Line/Cable, 2W Transformer, Load, Generator, Solar PV).  
  * Live canvas badges showing bus voltage (p.u.) and branch loading (%).  
* **Exit Criteria:** User can draw a 15-bus factory substation SLD and run Load Flow in under 5 minutes.

## Month 3: Equipment Arsenal (Layer 4\) & Cable/Breaker Sizing

* **Deliverables:**  
  * SQLite equipment database seeded with standard IEC/BD cables (XLPE/PVC), transformers (11/0.4kV, 33/11kV), and circuit breakers.  
  * Auto-check voltage drop (\<3% feeder, \<5% total per BNBC) and breaker short-circuit breaking rating (\$I\_{cu} \> I\_k''\$).

## Month 4: AI Assistant v1 ("Talk to Your Grid" via MCP)

* **Deliverables:**  
  * LangGraph \+ MCP server exposing `add_components`, `run_load_flow`, `run_short_circuit`, and `search_library`.  
  * Implement **Prompt \-\> SLD Topology** for standard radial/ring substations.  
  * Implement **Neuro-Symbolic Explainer** (diagnoses voltage collapse, overloads, and non-convergence in English \+ Bangla).

## Month 5: BOM, Cost Estimator & Compliance Report Generator

* **Deliverables:**  
  * Automated BOM table export (Excel/CSV) with editable BDT/INR unit rates.  
  * WeasyPrint HTML-to-PDF generator producing clean SLD \+ Load Flow \+ Short Circuit \+ Cable Schedule reports formatted for Bangladeshi industrial/utility submissions.

## Month 6: Closed Beta with 20 BUET/KUET Students & 5 Dhaka MEP/Solar Firms

* **Deliverables:**  
  * Field-test on real RMG factory audit SLDs and 500 kWp rooftop solar projects.  
  * Fix UX friction, publish open-source core on GitHub, and launch Pro tier beta.