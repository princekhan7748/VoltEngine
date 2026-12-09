# PSS®E 36.7 feature benchmark for VoltEngine

> **Source:** the owner's licensed Siemens PSS®E 36.7 install (`C:\Program Files\PTI\PSSE36\36.7`), studied 2026-12-09 from the manual outlines (POM 1325 pp, PAG Vol. 1+2 1414 pp, GUI guide 635 pp, Model Library 1059 pp, Data Formats, Release Notes). Feature names below are factual capability labels; nothing is copied from the manuals' text. **Purpose:** decide what VoltEngine should learn from PSS/E. **Don't** clone PSS/E's UI, file formats beyond import/export, or naming.

## 1. What PSS/E is (and isn't) relative to VoltEngine

PSS/E is a **transmission-planning** tool: big meshed networks (tens of thousands of buses), area/zone/owner bookkeeping, N-1 contingency screening, transfer limits, dynamics/stability with a 1000-page model library, and an activity-based engine scripted from Python (`psspy`). Its GUI is a spreadsheet + a diagram + a tree on top of that engine; most power users script it.

VoltEngine targets **industrial / distribution / MEP / solar EPC** engineers (ETAP's market): smaller networks, equipment-level detail (cables, breakers, protection), standards compliance, BOM/costing. So: **copy PSS/E's analytical rigor and automation, not its transmission-planning bulk.**

## 2. Capability map

Legend — **Have**: in VoltEngine now · **Engine**: open-source engine already exists (pandapower module or ANDES), needs wiring + UI · **Build**: real new work · **Skip**: out of VoltEngine's market for now.

### 2.1 Power flow
| PSS/E capability | VoltEngine | Notes |
|---|---|---|
| Newton-Raphson (full/decoupled/fixed-slope), Gauss-Seidel, "robust" solution | Have (NR via pandapower); others Engine | pandapower has `nr`, `iwamoto_nr`, `bfsw`, `gs`, `fdbx/fdxb`. Expose an algorithm option + automatic fallback on non-convergence (PSS/E's "robust" idea). |
| Controls: tap changers, phase shifters, switched shunts, gen Q limits, area interchange | Partly (taps) | pandapower: `enforce_q_lims`, discrete tap control via `control` module. Switched-shunt control = Build. |
| Voltage droop control, inertial/governor dispatch of mismatch | Engine/Build | Useful for islanded microgrids/BESS. |
| Time-series power flow + load/gen profiles | **Engine** (`pandapower.timeseries`) | High value for solar/BESS sizing: 8760-h PV + load profile → violations over the year. |
| Unbalanced (3-phase) power flow | **Engine** (`runpp_3ph`) | PSS/E is positive-sequence only; this is a VoltEngine *advantage* for LV/distribution. |
| Data checking: islands without swing, branch-parameter sanity, controlled-bus voltage checks | Partly (validate) | Add a "Check model" command → Problems tab (isolated buses, no slack, suspicious R/X, X<0, tap ranges). Cheap and very useful. |

### 2.2 Contingency & security
| PSS/E capability | VoltEngine | Notes |
|---|---|---|
| AC contingency analysis (N-1, multi-level, N-1-1) + violation reports | **Engine** (`pandapower.contingency`) | Industrial version: "lose TR-1 / a feeder / a generator → does the plant still run?" Results as a matrix (contingency × violated element). |
| Corrective actions / security-constrained OPF | Build | Later; via PandaModels/PowerModels. |
| Probabilistic & substation reliability (SAIDI-like indices) | Build | Relevant for utilities/data centers; later. |
| Linear (DC) analysis: distribution factors (PTDF/LODF), transfer limits, MW-mile | Skip for now | Transmission-market features. |

### 2.3 Voltage stability
| PSS/E capability | VoltEngine | Notes |
|---|---|---|
| PV curves (transfer/load increase → nose point) | **Engine** (loop of runpp, or continuation PF) | Classic study; valuable for weak rural feeders / large PV export. |
| QV curves (reactive margin at a bus) | **Engine** | Capacitor bank sizing. |
| Sensitivity analysis (dV/dQ, dFlow/dP) | Engine | From the Jacobian. |

### 2.4 Short circuit
| PSS/E capability | VoltEngine | Notes |
|---|---|---|
| IEC 60909 3-phase | **Have** | Verified (13.122 kA hand calc). |
| Unbalanced faults: SLG, LL, LLG; sequence data (zero/negative) | **Engine** (`calc_sc(fault="1ph"/"2ph")`) | VoltEngine already stores r0/x0. Needs UI + zero-seq data in the packs' catalogs (already partly there). **Next SC priority** — earth-fault currents drive LV protection & earthing design. |
| ANSI/IEEE C37 fault calc + breaker interrupting duty | Build | Needed by `pack-ansi-us` (currently flagged as limitation). |
| Scanning (all-bus) short circuit + breaker duty report | Have (all buses) / partly (duty) | Add a printable breaker-duty table (CB, Ik'', Icu, margin %). |
| Fault contribution of inverter-based ("non-conventional") sources, MOV-protected series caps | Partly (PV k-factor) | Keep inverter current-source model per IEC 60909-0:2016. |
| Multiple simultaneous unbalances, open-conductor | Build | Later. |
| Fault results on the diagram | Have | |

### 2.5 Dynamics & stability
| PSS/E capability | VoltEngine | Notes |
|---|---|---|
| Time-domain transient stability; generator, exciter, governor, stabilizer models; generic wind WT1–4 and PV/BESS (REGC/REEC/REPC) models; relays; load models; FACTS/HVDC | **Engine: ANDES** (open-source, reads PSS/E RAW+DYR, has GENROU/GENCLS, EXST1/SEXS/IEEEX1, TGOV1/IEEEG1, WECC generic renewables REGCA1/REECA1/REPCA1…; verify the current model list before planning) | Big but strategic for a "PSS/E alternative" story. Phase it: (1) motor starting / voltage dip (industrial, high value), (2) generator + grid-forming BESS islanding, (3) full transient stability via ANDES. |
| Small-signal: eigenvalues, participation factors, frequency response | Engine (ANDES `EIG`) | Later; research/university users. |
| Plot package for channels | Build | Web charts of simulation channels; plays to VoltEngine's UI strength. |
| Event studies (scripted sequence: fault at t, clear at t+…, trip…) | Build | Make it a first-class, saved, diff-able "Scenario" object in the VoltGrid file. |

### 2.6 Other analyses
| PSS/E capability | VoltEngine | Notes |
|---|---|---|
| Harmonics (frequency scan, filters, distortion) | Build | Very relevant to VFD-heavy factories & PV inverters (IEEE 519 / IEC 61000 limits fit the Standards Pack model). Good mid-term differentiator. |
| Optimal power flow | Engine (pandapower `runopp`, PandaModels) | Later; e.g. "min losses with these capacitor banks". |
| Network reduction / equivalents | Engine-ish | Useful to import a utility's big model and reduce it to an equivalent at the plant's PCC. |
| Node-breaker topology + topology processor; isolate-by-breaker | Partly (switches) | VoltEngine's SLD *is* node-breaker. Add "isolate this element" (open the right breakers) and switching-sequence checks. |
| GIC (geomagnetic) | Skip | Transmission only. |
| Transmission pricing / open access | Skip | |
| Line constants calculator (tower geometry → R/X/B, mutual coupling) | Build (small) | Handy tool; also cable constants from geometry. |

### 2.7 Data, files, interoperability
| PSS/E capability | VoltEngine | Notes |
|---|---|---|
| RAW (v33/34/35/36) power flow data, SEQ (sequence), DYR (dynamics), SAV case | Build — **import** | **Highest-leverage interop feature**: utilities hand out PSS/E RAW models. Path: `pypowsybl` (pandapower has a `pypowsybl` converter and pypowsybl reads PSS/E RAW 33/35) or GridCal/VeraGrid's RAW parser; DYR via ANDES. Export RAW later. |
| IEEE common format export | Engine | pandapower/MATPOWER converters. |
| Case comparison (totals, element-by-element diff, diff shown on the diagram) | Build | VoltEngine already plans Git versioning → make "compare two versions / two scenarios" visual. Strong UX win over PSS/E. |
| Subsystems: area / zone / owner / kV-level selections; subsystem totals & interchange reports | Build (light) | Use for plant areas (MCC-1, PV block…) and loss/load summaries per area. |
| Load/gen scaling activity | Build (small) | "Scale all loads in area X by 120 %" — needed for growth & PV studies. |
| Bus join/split, tap a line, move equipment, renumber | Partly (canvas edits) | Add "tap a line" (insert a bus mid-cable) and "split bus" (bus coupler) as canvas commands. |

### 2.8 Reports & UX
| PSS/E capability | VoltEngine | Notes |
|---|---|---|
| Standard / wide-format PF reports, branch overload, out-of-limit voltages, machine reactive capability, regulated bus, controlling transformer reports | Partly (Results/Problems tabs) | Ship these as named report presets + export to Excel/PDF; the pack's compliance template covers the regulatory one. |
| Results and data shown on the diagram (flows, impedances, differences, fault, reliability, dynamics) | Partly | Add display modes: flows (P/Q arrows), impedance view, difference view. |
| Spreadsheet view (network, OPF, dynamics, models, events) with undo, export | **Build — high value** | Every element type as an editable, filterable table synced with the SLD. Engineers bulk-edit there. |
| Diagram auto-draw from data, templates, bus display | Build | Auto-layout of imported RAW cases is a must once RAW import exists (ELK/dagre layered layout). |
| Data selection tree | Partly (project panel) | Tree of element types → counts → elements. |
| Custom toolbars | Skip | Command palette (Ctrl+K) covers it. |

### 2.9 Automation & extensibility
| PSS/E capability | VoltEngine | Notes |
|---|---|---|
| Python API (`psspy`), batch/response files, recording user actions to a script, unattended runs | Partly (FastAPI) | Ship a **Python SDK** (`import voltengine as ve; g = ve.open("x.volt.json"); ve.load_flow(g)`) — core already is a Python package. "Record macro" → Python script is a great onboarding feature. |
| Result retrieval to arrays / Excel | Build | `StudyResults` → pandas DataFrames / xlsx export. |
| User-written models (DLLs), PCI customization interface | Later | VoltEngine equivalent: Standards Packs + plugin models in Python. |
| Study projects (bundle of cases, scenarios, events) | Build | Maps to VoltEngine's project folder + Git workspace (M2). |

## 3. Recommended additions to the roadmap (priority order)

1. **Model check command** (islands, no slack, bad impedances) → Problems tab. *Small, immediate.*
2. **Spreadsheet view** synced with the SLD (all element types, bulk edit, CSV/xlsx export). *M2–M3.*
3. **Unbalanced short circuit** (SLG/LL/LLG) + breaker-duty report; zero-sequence data in pack catalogs. *M3.*
4. **PSS/E RAW import** (+ auto-layout), later DYR via ANDES. *M3 — the "open my utility model" wedge.*
5. **N-1 contingency** with a contingency × violation matrix. *M3.*
6. **Time-series load flow** with PV/load profiles (solar/BESS EPC users). *M3–M4.*
7. **Case/scenario comparison** on the diagram, tied to Git versions. *M2–M3.*
8. **PV/QV curves**, load/gen scaling. *M4.*
9. **Motor starting / voltage dip**, then dynamics via ANDES, plot package, event studies. *M4+.*
10. **Harmonics** (frequency scan, filters, IEEE 519 checks via packs). *M5.*
11. **Python SDK** + script recording. *Ongoing; core is already Python.*

## 4. Cross-validation with PSS/E (owner has a licence)

The install includes PSS/E's Python API (`PSSPY313`/`PSSPY314`, for Python 3.13/3.14) and example cases (`EXAMPLE\bench.raw`, `bench.sav`, `bench.dyr`, fault and harmonic test cases). That makes PSS/E a **reference oracle**:
- Build `core/tests/validation/` cases that run the same network in PSS/E (via `psspy`, on this machine only) and in VoltEngine, and compare bus voltages/angles and IEC 60909 fault currents. Store PSS/E's results as JSON fixtures, so CI doesn't need PSS/E.
- Publish a "VoltEngine vs PSS/E" validation report — strong credibility for the product and directly useful for the paper/thesis topics in `docs/05_Business_and_Roadmap/`.
- Licence note: use PSS/E only on the owner's licensed machine to produce comparison numbers; don't redistribute PSS/E files, manuals or example cases in the repo (reference them by path).

## 5. Where PSS/E is weak (VoltEngine's openings)

- Positive-sequence only power flow; no LV/unbalanced distribution focus → VoltEngine's 3-phase LF + LV cable/breaker detail.
- Equipment-level design (cable sizing, breaker selection, BOM, costing, compliance reports) is absent → VoltEngine's Standards Packs.
- Activity-code / dialog-heavy workflow and a steep learning curve → modern SLD-first UI, command palette, AI copilot explaining results.
- Binary SAV cases, weak versioning → plain-JSON VoltGrid + Git diffs.
- Expensive, Windows-only, dongle/licence-server bound → free core, cross-platform desktop.
