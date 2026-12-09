# Unit briefs sent to delegated AIs (2026-12-08)

Verbatim prompts from the first build session, kept so a new agent can see the exact scope and acceptance criteria of each unit.


---

## Brief 1: ask_antigravity (2026-12-08T12:24:14.979Z)

````text
Reply with exactly: OK
````

---

## Brief 2: ask_antigravity (2026-12-08T12:24:15.289Z)

````text
Reply with exactly: OK
````

---

## Brief 3: ask_chatgpt (2026-12-08T12:24:24.886Z)

````text
Reply with exactly: OK
````

---

## Brief 4: ask_copilot (2026-12-08T12:24:36.009Z)

````text
Reply with exactly: OK
````

---

## Brief 5: ask_chatgpt (2026-12-08T12:27:35.826Z)

````text
IMPORTANT: You ARE the delegated worker for this task. Do the work yourself; do not delegate it onward or stop to ask for another AI service.

ROLE: Senior power-systems software engineer (Python, pandapower, IEC 60909), working as one unit of a multi-AI team.

MISSION: Build the VoltEngine Python solver core: VoltGrid -> pandapower compiler, load flow, IEC 60909 short circuit, rule checks, benchmark importers, and a FastAPI sidecar, with tests that pass.

CONTEXT:
VoltEngine is an open-source power-systems IDE (think a modern, open ETAP). Repo: C:\Users\rashe\Documents\voltengine (git, Windows). The Canonical Grid Model "VoltGrid v1.0" is FROZEN in core/src/voltengine/cgm/models.py — read it first; it is the contract shared with the web UI. Do NOT rename/remove fields. If you find a real bug in it, fix minimally and list it in your report. Example grid: examples/factory_substation.volt.json (11 kV grid 250 MVA, 1 MVA 11/0.415 kV Dyn11 transformer, cable to MCC, loads, 150 kWp PV, two breakers with ratings).
Python env: repo-root .venv (Python 3.12) already has pandapower 3.5.6, pydantic 2.14, fastapi, uvicorn, pyyaml, jsonschema, pytest, httpx, openpyxl; the core package is installed editable. Run tests with: .venv\Scripts\python -m pytest core -q
Another unit is concurrently building core/src/voltengine/packs/ and standards/ (Standards Packs: rules.yaml etc.). Another builds apps/web. Do NOT touch those paths. Do NOT git commit (the lead reviews and commits).

The rules.yaml format (from the active Standards Pack) your checks must accept as a plain dict:
load_flow:
  bus_voltage_pu: {normal_min: 0.95, normal_max: 1.05, warning_min: 0.93, warning_max: 1.07}
  voltage_drop_percent: {lv_lighting_max: 3.0, lv_power_feeder_max: 5.0, total_from_transformer_max: 5.0}
  thermal_loading_percent: {cable_warning: 80.0, cable_critical: 100.0, transformer_warning: 80.0, transformer_critical: 100.0}
short_circuit:
  standard: IEC_60909
  c_factor_max_lv: 1.05
  c_factor_max_hv: 1.10
  breaker_duty_safety_margin_percent: 10.0   # warning if Ik'' > 90% of Icu; critical if Ik'' > Icu
  require_peak_making_check: true            # check ip <= Icm

DELIVERABLES (create these):
1. core/src/voltengine/solvers/pandapower_bridge.py
   - to_pandapower(grid: VoltGrid) -> (net, IdMap) where IdMap maps VoltGrid ids <-> pandapower (table, index) both ways. Map every element type in models.py: buses, ext grids (incl. sc params), lines (parallel, zero-seq, endtemp), 2W transformers (shift_degree, vector_group, taps, zero-seq), loads, static gens (k_sc -> pandapower sgen k; generator_type for SC), generators (slack flag -> slack=True; xdss_pu/rdss_ohm/cos_phi for SC), storages, shunts, switches (element_type line/transformer/bus -> et l/t/b; closed). Respect in_service. Set net.f_hz from grid.frequency_hz and net.sn_mva.
   - from_pandapower(net, grid_id, name) -> VoltGrid: inverse converter for benchmark import (buses, ext_grid, line, trafo, load, sgen, gen, shunt, switch, storage). Generate ids like "bus-<idx>". If the pp net has bus_geodata/geo, use it for layout; otherwise lay buses out on a simple grid.
2. core/src/voltengine/solvers/studies.py
   - run_load_flow(grid, rules: dict|None=None, algorithm="nr", enforce_q_lims=False) -> StudyResults (from models.py), keyed by VoltGrid ids, with converged, solver="pandapower", solver_version, elapsed_ms, messages (non-convergence caught -> converged=False with a helpful message, never raise).
   - run_short_circuit(grid, rules=None, fault="3ph", case="max") -> StudyResults with short_circuit[bus_id] = ikss_ka, ip_ka, ith_ka, skss_mw (IEC 60909 via pandapower.shortcircuit.calc_sc with ip=True, ith=True). Grids lacking ext grid SC data -> converged=False + clear message.
   - Both may also write the results into grid.results[study] when a flag write_back=True.
3. core/src/voltengine/checks/rules.py
   - evaluate_load_flow(grid, results, rules) -> list[Violation]: bus voltage bands (warning vs critical), line/cable and transformer thermal loading, per-cable voltage drop % = |vm_from - vm_to| * 100 for LV (vn_kv <= 1) cables vs lv_power_feeder_max, and total drop from the nearest upstream transformer LV bus to each LV load bus vs total_from_transformer_max (use network graph traversal; pandapower.topology or networkx is fine).
   - evaluate_short_circuit(grid, results, rules) -> list[Violation]: for each CB switch with rated_breaking_ka, compare Ik'' at its bus (critical if Ik'' > Icu, warning if Ik'' > (1-margin)*Icu); if require_peak_making_check and rated_making_ka, compare ip.
   - Rule names are dotted paths like "load_flow.bus_voltage_pu", "short_circuit.breaker_duty". Missing rule sections are skipped, never crash.
   - studies.run_* should attach violations when rules are given.
4. core/src/voltengine/benchmarks.py: load_benchmark(name) for "ieee9", "ieee14", "ieee30", "ieee33bw" (pandapower.networks case9, case14, case30, case33bw) returned as VoltGrid via from_pandapower.
5. core/src/voltengine/api/app.py (FastAPI) + main() that serves uvicorn on 127.0.0.1:8765 (env VOLTENGINE_PORT override). Endpoints: GET /health {status, version, pandapower}; GET /schema/voltgrid (JSON Schema from cgm.json_schema()); POST /validate {grid} -> {valid, errors}; POST /studies/load-flow {grid, rules?, options?} -> StudyResults; POST /studies/short-circuit {grid, rules?, fault?, case?} -> StudyResults; GET /benchmarks and GET /benchmarks/{name} -> VoltGrid. CORS allow http://localhost:5173, http://127.0.0.1:5173 and tauri://localhost. Add __init__.py files.
6. Tests in core/tests/:
   - test_parity.py: for ieee9/14/30/33bw: pp net -> from_pandapower -> to_pandapower -> runpp, compare res_bus vm_pu and va_degree against runpp on the original net; max abs diff <= 1e-5 (the project's acceptance gate). Also line/trafo loading.
   - test_short_circuit.py: (a) hand-calculated case: single 11 kV bus + ext grid s_sc_max_mva=250, rx 0.1 -> Ik''max = 1.1*250/(sqrt(3)*11) = 14.434 kA (tolerance 1e-3 kA); (b) the example grid runs, LV bus Ik'' is plausible (roughly 15–25 kA for 1 MVA 5% transformer) and the 0.4 kV breaker checks produce no false violation when ratings exceed duty, and a critical violation when you lower rated_breaking_ka below Ik''.
   - test_rules.py: undervoltage/overload/voltage-drop violations on small synthetic grids.
   - test_api.py: FastAPI TestClient on all endpoints with the example grid.

CONSTRAINTS: Python 3.12, type hints, no new heavy deps (networkx is allowed if pandapower already pulls it). Keep modules small and readable; docstrings say the engineering meaning. Never compute physics yourself where pandapower does it. Deterministic. All tests must pass on Windows.

DEFINITION OF DONE: `.venv\Scripts\python -m pytest core -q` passes; parity <= 1e-5 p.u. on all 4 benchmarks; hand-calc SC within 1e-3 kA; API runs.
Your final message must be a SHORT report (<= 25 lines): files created, test summary line, any change to models.py, known limitations. Work steadily and keep the report short.
If anything is ambiguous, state your assumption and continue.
````

---

## Brief 6: ask_chatgpt (2026-12-08T12:28:01.825Z)

````text
IMPORTANT: You ARE the delegated worker for this task. Do the work yourself; do not delegate it onward or stop to ask for another AI service.

ROLE: Electrical design engineer + Python engineer, working as one unit of a multi-AI team.

MISSION: Build the VoltEngine Standards Pack repository (`standards/`) with three packs, their JSON Schemas, a registry, and the Python pack loader + `volt-pack` CLI in core, with tests.

CONTEXT:
VoltEngine is an open-source power-systems IDE. Core is country-agnostic; all regional rules, equipment catalogs, rate cards, report templates and AI RAG corpus live in "Standards Packs". Repo: C:\Users\rashe\Documents\voltengine (git, Windows). Read the spec first: docs/03_Tech_Stack_and_Components/04_Standards_Pack_Repository_Schema_Spec.md (manifest pack.volt.json, rules.yaml, catalog, rates, registry.json, extends inheritance, volt-pack validate/test/lock). Also read core/src/voltengine/cgm/models.py (VoltGrid v1.0, frozen — do not edit): catalog records must map onto its fields (cables -> Line: r_ohm_per_km, x_ohm_per_km, c_nf_per_km, max_i_ka, optional r0/x0; transformers -> Transformer2W: sn_mva, vn_hv_kv, vn_lv_kv, vk_percent, vkr_percent, pfe_kw, i0_percent, vector_group, shift_degree; breakers -> Switch: rated_breaking_ka, rated_making_ka, rated_current_a).
Python env: repo-root .venv (Python 3.12) has pydantic 2, pyyaml, jsonschema, pytest; core installed editable (pyproject already declares script `volt-pack = "voltengine.packs.cli:main"`). Run tests: .venv\Scripts\python -m pytest core\tests\test_packs.py -q
Another unit is concurrently writing core/src/voltengine/{solvers,checks,api,benchmarks.py} and other core/tests files; another writes apps/web. Do NOT touch those. Do NOT git commit. standards/schemas/voltgrid.v1.schema.json exists already; leave it.

DELIVERABLES:
1. standards/schemas/: pack.volt.schema.json, rules.schema.json, catalog.schema.json (cable, transformer, breaker, inverter record types; discriminated by a "type" field or by file), rates.schema.json. JSON Schema draft 2020-12.
2. standards/packs/pack-iec-global/ (50 Hz, IEC): pack.volt.json (as in spec), rules.yaml (exactly the spec's rules block), catalog/cables.json (Cu and Al XLPE 0.6/1 kV multicore, sizes 16..300 mm², plus 11 kV and 33 kV XLPE single-core sizes; typical IEC 60502 / IEC 60228 values: realistic R at 90°C AC, X at 50 Hz, C, ampacity in air or ground — state the installation basis in a field), catalog/transformers.json (11/0.415 kV 250–2500 kVA standard ratings with IEC 60076-5 typical uk%: 4% ≤630 kVA, 6% above; 33/11 kV 5–20 MVA; realistic losses), catalog/breakers.json (MCCB 100–630 A, ACB 800–4000 A with Icu/Icm per IEC 60947-2 ratios (Icm = n×Icu, n=2.1 for 50 kA etc.), 11 kV VCB 630/1250 A 25 kA), catalog/inverters.json (PV string/central inverters 50–250 kW), catalog/relays_tcc.json (IEC 60255 SI/VI/EI/LTI curve constants k, alpha: 0.14/0.02, 13.5/1, 80/2, 120/1). rates/usd.json and rates/eur.json covering every catalog id (clearly mark as indicative placeholder rates with source_note). templates/compliance_report.html.j2 (clean, printable HTML report skeleton: project, pack id+version+sha256 footer, load flow table, short-circuit table, violations; uses Jinja2 variables you document at the top), rag_corpus/ (2–3 short markdown summaries in your own words: IEC 60909 basics, IEC 60364-5-52 voltage drop, IEC 60947-2 breaker ratings), locales/en.json (UI strings for rule names/severity).
3. standards/packs/pack-ansi-us/ (60 Hz, ANSI/IEEE/NEC): same structure, imperial units noted, AWG/kcmil copper THHN/XHHW cables converted to ohm/km, 480 V and 12.47 kV transformers (ANSI C57 typical %Z), rules.yaml with ANSI C84.1 Range A (0.95–1.05) / Range B (0.917–1.058) bands and NEC informational voltage-drop guidance 3% feeder / 5% total, short_circuit.standard ANSI_C37 (note: core solver currently computes IEC 60909; record this in the pack as a limitation note).
4. standards/packs/pack-bd-bnbc/ (Bangladesh): "extends": "pack-iec-global@1.0.0"; overrides only: default_currency BDT, rates/bdt.json for the inherited catalog ids (indicative), locales/bn.json (Bangla UI strings), rules.yaml override with a note-referenced BNBC 2020 voltage drop limit and a conditional trigger for substations > 50 kW load; rag_corpus/bnbc_2020_electrical_summary.md (short, in your own words, flag anything uncertain as "verify").
5. standards/registry.json with sha256 per pack (computed by your lock command, not by hand), and standards/README.md (how packs work, how to add one).
6. core/src/voltengine/packs/__init__.py, models.py (Pydantic models for the manifest, catalog records, rate cards), loader.py: `load_pack(pack_id, root=default standards/packs path or env VOLTENGINE_STANDARDS)` resolving `extends` recursively (detect cycles), merge semantics per spec: rules = deep-merge (child overrides leaf values), catalog = concatenation by id (child overrides same id), rates/locales/templates = per-key override. Returns a ResolvedPack with .id, .version, .sha256, .grid_defaults, .rules (dict), .catalog (dict id->record), .rates (currency->dict), .templates (name->absolute path), .locales. Also `list_packs()`, `compute_pack_sha256(path)` (deterministic: sorted relative paths + file bytes, LF-normalised so Windows checkouts hash the same), and `lookup_rate(pack, item_id, currency)`.
7. core/src/voltengine/packs/cli.py: `volt-pack validate <path>` (schema-validate all files, check every rates id exists in catalog, extends resolves), `volt-pack lock [--root]` (recompute sha256s into registry.json), `volt-pack list`. Exit code non-zero on failure.
8. core/tests/test_packs.py: validate all three packs pass; bd pack inherits iec catalog and overrides currency; cycle detection; sha256 stable; every catalog cable/transformer can be turned into a valid VoltGrid Line/Transformer2W (construct the pydantic models).

CONSTRAINTS: Engineering values must be realistic typical values; if unsure of a figure, choose a conservative typical value and mark the record "data_quality": "typical" (vs "datasheet"). No copyrighted standard text copied — summaries in your own words. Keep files readable (pretty JSON, 2-space indent).

DEFINITION OF DONE: `.venv\Scripts\volt-pack validate standards\packs\pack-iec-global` (and the other two) exit 0; `.venv\Scripts\volt-pack lock` updates registry.json; test_packs.py passes.
Your final message must be a SHORT report (<= 25 lines): files created (by folder, counts), test result line, any figures you are unsure of. If anything is ambiguous, state your assumption and continue.
````

---

## Brief 7: ask_copilot (2026-12-08T12:28:26.049Z)

````text
ROLE: Senior frontend engineer (React 19, TypeScript, React Flow), working as one unit of a multi-AI team. Do the work yourself.

MISSION: Build the VoltEngine web IDE in apps/web: a single-line-diagram (SLD) editor on React Flow that edits a VoltGrid JSON model and shows load-flow / short-circuit results from a local Python API.

CONTEXT:
VoltEngine is an open-source power-systems IDE (a modern ETAP). Repo: C:\Users\rashe\Documents\voltengine (git, Windows, Node 24, npm 11). Later it gets wrapped in a Tauri v2 desktop shell, so keep it a plain Vite SPA with no server-side code.
- Data contract (frozen): JSON Schema at standards/schemas/voltgrid.v1.schema.json, generated from core/src/voltengine/cgm/models.py (read both). A grid has buses, external_grids, lines (cables/overhead, between from_bus/to_bus), transformers (hv_bus/lv_bus), loads, static_generators (PV), generators, storages (BESS), shunts, switches (breakers on a bus terminal of a line/transformer, or bus coupler), plus layout (NodeLayout x/y/rotation/width on node-like elements; EdgeLayout waypoints on lines) and results. Generate TS types from the schema (json-schema-to-typescript as a devDependency + an npm script `gen:types`, commit the generated file) .
- Sample grid: examples/factory_substation.volt.json — load it on startup (import it via Vite from ../../examples).
- Backend (being built in parallel by another unit, may not be running): FastAPI at http://127.0.0.1:8765 (override with VITE_API_URL). Endpoints: GET /health; POST /validate {grid}; POST /studies/load-flow {grid, rules?} and POST /studies/short-circuit {grid, rules?, fault?, case?} return StudyResults (see schema: buses{id:{vm_pu,va_degree,p_mw,q_mvar}}, lines/transformers{id:{loading_percent,i_ka,...}}, short_circuit{busId:{ikss_ka,ip_ka,ith_ka}}, violations[{rule,element,severity,value,limit,message}], converged, messages, elapsed_ms, solver_version). GET /benchmarks/{ieee9|ieee14|ieee30|ieee33bw} returns a VoltGrid. Handle the API being offline gracefully (status pill "Solver offline", no crash).
- UI reference images (look at them): docs/ui-mockups/VoltEngine_UI_Global_IDE_SLD_Copilot_Mockup.jpg and docs/ui-mockups/VoltEngine_UI_IDE_SLD_Copilot_Mockup.jpg. Spec: docs/VoltEngine_Execution_Plan_Features_UI-UX_Specification.md section 4/5 (skip embedded base64 images in that file).
Other units are concurrently editing core/ and standards/. Do NOT touch those. Do NOT git commit.

DELIVERABLES (apps/web):
1. Vite + React 19 + TypeScript (strict) + @xyflow/react. No UI kit needed; plain CSS modules or one CSS file with design tokens.
2. Layout (VS Code / Linear style, dark): top bar 48px (logo "VoltEngine", green "Run Load Flow" (F5) and "Short Circuit" (F6) buttons, Standards pack dropdown with "IEC Global (50 Hz)", "ANSI US (60 Hz)", "Bangladesh BNBC (50 Hz)" values stored in grid.standards_pack, solver status pill, Open/Save .volt.json buttons, benchmark loader menu); left sidebar 260px: project panel (grid name, element counts) + IEC 60617 symbol palette with drag-and-drop tiles (Busbar, External Grid, Transformer, Cable/Line tool, Load, Solar PV, Generator, Battery BESS, Capacitor bank, Circuit Breaker); center React Flow canvas with dot grid, minimap, zoom controls; right 340px Inspector: edit properties of the selected element with typed numeric inputs (units in labels), delete button; bottom drawer 220px with tabs: Results (sortable table buses/branches/SC), Problems (violations list, click selects element on canvas), Console (log lines with timestamps).
3. Canvas model: a pure, unit-tested converter module `src/model/flow.ts`: gridToFlow(grid) -> {nodes, edges} and applyFlowChange helpers that write positions back to grid layout. Buses render as horizontal bar nodes (width from layout.width, many connection handles along top and bottom). Single-terminal equipment (ext grid, load, PV, generator, BESS, shunt) are symbol nodes connected to their bus by a "connection" edge. Transformers are symbol nodes (two overlapping circles, IEC style) with HV handle on top and LV handle at bottom, connected to hv_bus/lv_bus. Lines/cables are edges between two buses (orthogonal/step edges), label shows name. Breakers: render a small square CB marker on the related edge (edge label or custom edge), clickable to toggle closed/open (open = hollow + dashed). Connecting a new edge from a bus to a bus creates a Line with sensible defaults; dropping a symbol near/onto the canvas creates the element; connecting a single-terminal symbol to a bus sets its bus field. Every new element gets a unique id (e.g., "load-3").
   Draw symbols as inline SVG React components (IEC 60617 style): ext grid (square with hatched grid), transformer (two circles), load (arrow), PV (panel with sun), generator (circle G), BESS (battery), capacitor (two plates), CB (square).
4. Result overlays: after a load flow, pill badges on buses "0.99 p.u." and on lines/transformers "72%"; after short circuit, "14.2 kA" on buses. Colors: normal #10B981 (0.95–1.05 p.u., loading < 80%), warning #F59E0B (80–100% or 0.93–0.95/1.05–1.07), critical #EF4444, focus/AI #38BDF8. Badges clear when the grid is edited.
5. Design tokens: bg #0F172A, panels #1E293B, borders #334155, text #E2E8F0, muted #94A3B8; fonts Inter for UI and JetBrains Mono (tabular-nums) for all numbers (load from Google Fonts in index.html). Keyboard: F5 load flow, F6 short circuit, Delete removes selection, R rotates selected symbol 90°, Ctrl+S saves, Ctrl+K opens a simple command palette listing actions.
6. State: one store (zustand is fine) holding grid, results, selection, logs; undo/redo (Ctrl+Z / Ctrl+Y) of grid edits.
7. Tests: vitest for src/model/flow.ts (round trip of the example grid, adding line, deleting a bus removes dependent elements) and for the result-color helper. Scripts: dev, build, test, gen:types, lint (tsc --noEmit).
8. apps/web/README.md: how to run with the backend.

DEFINITION OF DONE: `npm install`, `npm run build` and `npm test` all succeed in apps/web; dev server renders the example substation (11 kV bus, transformer, 0.4 kV bus, MCC bus, loads, PV, breakers) without console errors.
Your final message must be a SHORT report (<= 25 lines): what was built, commands run with their results, known gaps. If anything is ambiguous, state your assumption and continue.
````

---

## Brief 8: ask_chatgpt (2026-12-08T12:35:49.600Z)

````text
IMPORTANT: You ARE the delegated worker for this task. Do the work yourself; do not delegate it onward or stop to ask for another AI service. Keep working until the definition of done is met; do not stop early.

ROLE: Senior power-systems software engineer (Python, pandapower 3.5.6, IEC 60909).

MISSION: Finish and fix the VoltEngine solver core in C:\Users\rashe\Documents\voltengine\core. A first pass exists but was rejected in review. Rewrite it to production quality and complete every deliverable below.

REVIEW FINDINGS ON THE FIRST PASS (fix all):
1. BUG (critical): core/src/voltengine/solvers/pandapower_bridge.py passes transformer args positionally in the wrong order. pandapower 3.x signature is create_transformer_from_parameters(net, hv_bus, lv_bus, sn_mva, vn_hv_kv, vn_lv_kv, vkr_percent, vk_percent, pfe_kw, i0_percent, ...). The example transformer was built with vk=1.1 / vkr=5.0 -> load flow fails with "invalid value encountered in divide". Use KEYWORD arguments for every pandapower create_* call.
2. pandapower 3 needs tap_changer_type="Ratio" when a transformer has taps (tap_step_percent>0), else taps are ignored/NaN.
3. Fake zero-sequence defaults (r0/x0/c0 = 0.01, endtemp 20) are wrong: only pass zero-sequence/endtemp params when the VoltGrid value is set. For IEC 60909 3ph they are not needed.
4. from_pandapower: shunt sign is inverted (pandapower shunt q_mvar > 0 absorbs, same convention as VoltGrid — do NOT negate). Transformer taps (tap_side/neutral/min/max/pos/step_percent), line r0/x0/c0, ext grid x0x/r0x0, gen xdss/rdss/cos_phi/slack/limits are not imported. Generator p_mw clamped with max(0, ...) silently changes data. Geodata: pandapower 3 stores bus coordinates in net.bus["geo"] (GeoJSON strings), not net.bus_geodata — handle both, fall back to a grid layout.
5. Code style: statements are crammed onto single lines with semicolons. Rewrite readable: one call per statement, black-style formatting, docstrings explaining engineering meaning, type hints. Split from_pandapower into its own module (solvers/import_pandapower.py).
6. Missing deliverables: rules checks are a stub, parity/short-circuit/rules/API tests do not exist, API is minimal.
7. Your sandbox may block writing core/.pytest_cache; run pytest with `-p no:cacheprovider`.

CONTEXT: VoltEngine is an open-source power-systems IDE. The Canonical Grid Model "VoltGrid v1.0" is FROZEN in core/src/voltengine/cgm/models.py — read it; do not rename/remove fields. Example grid: examples/factory_substation.volt.json (11 kV grid 250 MVA, 1 MVA 11/0.415 kV Dyn11 transformer uk 5%, cable to MCC, loads, 120 kW PV, two breakers with ratings). Env: repo-root .venv (Python 3.12, pandapower 3.5.6, pydantic 2, fastapi, httpx, pytest, pyyaml). Test: .venv\Scripts\python -m pytest core -q -p no:cacheprovider
Other units are concurrently writing core/src/voltengine/packs/, core/tests/test_packs.py, standards/ and apps/web — do NOT touch those. Do NOT git commit.

rules.yaml section format your checks receive as a plain dict:
load_flow:
  bus_voltage_pu: {normal_min: 0.95, normal_max: 1.05, warning_min: 0.93, warning_max: 1.07}
  voltage_drop_percent: {lv_lighting_max: 3.0, lv_power_feeder_max: 5.0, total_from_transformer_max: 5.0}
  thermal_loading_percent: {cable_warning: 80.0, cable_critical: 100.0, transformer_warning: 80.0, transformer_critical: 100.0}
short_circuit: {standard: IEC_60909, c_factor_max_lv: 1.05, c_factor_max_hv: 1.10, breaker_duty_safety_margin_percent: 10.0, require_peak_making_check: true}
Semantics: bus voltage outside normal but inside warning band -> warning; outside warning band -> critical. Breaker: Ik'' > Icu -> critical; Ik'' > (1 - margin/100) * Icu -> warning; if require_peak_making_check and rated_making_ka set: ip > Icm -> critical.

DELIVERABLES:
1. solvers/pandapower_bridge.py: to_pandapower(grid) -> (net, IdMap) mapping all element types (buses, ext grids incl. SC data, lines incl. parallel, transformers incl. taps/shift/vector group, loads, static gens with k and generator_type="current_source", generators (slack -> pp gen with slack=True, not an ext_grid; SC params xdss_pu/rdss_ohm/cos_phi as columns), storages, shunts, switches et l/t/b). IdMap maps VoltGrid id <-> (table, index) both ways.
2. solvers/import_pandapower.py: from_pandapower(net, grid_id, name) -> VoltGrid (full inverse).
3. solvers/studies.py: run_load_flow(grid, rules=None, algorithm="nr", enforce_q_lims=False, write_back=False) and run_short_circuit(grid, rules=None, fault="3ph", case="max", write_back=False) -> StudyResults keyed by VoltGrid ids (buses, lines, transformers with loading_percent, i_ka (lines: max of from/to; trafos: hv side), p/q from/to, losses; SC: ikss_ka, ip_ka, ith_ka, skss_mw via pandapower.shortcircuit.calc_sc(ip=True, ith=True)). Never raise on solver failure: converged=False + clear message (e.g. "Load flow did not converge: check slack/ext grid, isolated buses: [...]"; SC without ext grid s_sc data -> message naming the ext grid). Attach violations when rules given. elapsed_ms, solver_version.
4. checks/rules.py: evaluate_load_flow (voltage bands; line/cable and transformer loading; per-cable voltage drop for LV cables (both buses vn_kv <= 1.0): |vm_from - vm_to|*100 vs lv_power_feeder_max; total drop from nearest upstream transformer LV bus to each LV bus with a load vs total_from_transformer_max, via graph traversal over closed switches/in-service branches) and evaluate_short_circuit (breaker duty as above). Rule names: "load_flow.bus_voltage_pu", "load_flow.thermal_loading_percent", "load_flow.voltage_drop_percent", "short_circuit.breaker_duty", "short_circuit.peak_making". Missing sections skipped.
5. benchmarks.py: load_benchmark(name) for ieee9, ieee14, ieee30, ieee33bw (pandapower.networks case9, case14, case30, case33bw); list_benchmarks().
6. api/app.py FastAPI + main() (uvicorn 127.0.0.1:8765, env VOLTENGINE_PORT): GET /health {status, version, pandapower}; GET /schema/voltgrid; POST /validate {grid} -> {valid, errors} (never 500 on bad input); POST /studies/load-flow {grid, rules?, options?{algorithm, enforce_q_lims}}; POST /studies/short-circuit {grid, rules?, fault?, case?}; GET /benchmarks; GET /benchmarks/{name}. CORS: http://localhost:5173, http://127.0.0.1:5173, tauri://localhost, http://tauri.localhost.
7. Tests (replace core/tests/test_core.py with these):
   - test_parity.py: for each benchmark, run pp.runpp on the original pandapower net, and on to_pandapower(from_pandapower(net)); assert max |Δvm_pu| <= 1e-5 and max |Δva_degree| <= 1e-4, and line/trafo loading match within 1e-4 %.
   - test_short_circuit.py: (a) single 11 kV bus + ext grid s_sc_max_mva=250, rx_max=0.1 -> Ik''max = 1.1*250/(sqrt(3)*11) = 14.434 kA within 1e-3; (b) example grid: 0.4 kV bus Ik'' between 15 and 30 kA, no breaker violations with the example's ratings; lowering cb-tr1-lv rated_breaking_ka below Ik'' gives a critical short_circuit.breaker_duty violation.
   - test_load_flow.py: example grid converges; bus-04kv vm_pu within 0.95–1.05; results keyed by VoltGrid ids; out-of-service/isolated cases give converged=False with a message and no exception.
   - test_rules.py: synthetic undervoltage, overload and LV voltage-drop violations detected with correct severity.
   - test_api.py: TestClient on every endpoint with the example grid, plus /validate on an invalid grid.

DEFINITION OF DONE: `.venv\Scripts\python -m pytest core -q -p no:cacheprovider` passes (test_packs.py may belong to the other unit; ignore it if it is in progress). Report SHORT (<= 25 lines): files, test summary line (paste it), parity max deviations observed, SC values observed for the example, any limitation. If anything is ambiguous, state your assumption and continue.
````

---

## Brief 9: ask_antigravity — Unit D, Tauri v2 desktop shell (2026-12-09)

````text
IMPORTANT: You ARE the delegated worker for this task. Do the work yourself; do not delegate onward. Keep working until the definition of done is met.

ROLE: Senior desktop engineer (Tauri v2, Rust, TypeScript/React 19, Python packaging with PyInstaller), on Windows 11.

MISSION: Turn VoltEngine into an OFFLINE DESKTOP APP. VoltEngine is an open-source power-systems IDE (a modern ETAP). Product decision: it ships as a Tauri v2 desktop app wrapping the existing React UI (apps/web), with the existing Python FastAPI solver running as a local sidecar process. No internet needed at runtime.

READ FIRST: HANDOFF.md (repo root) sections 3-6; apps/web/src/main.tsx (API base is `import.meta.env.VITE_API_URL || "http://127.0.0.1:8765"` at line ~29; Open/Save buttons, Ctrl+S); core/src/voltengine/api/app.py (`main()` runs uvicorn on 127.0.0.1, port from env VOLTENGINE_PORT); core/src/voltengine/packs/loader.py (pack root from env VOLTENGINE_STANDARDS, else repo standards/). Repo: C:\Users\rashe\Documents\voltengine. Toolchain: rustc 1.100 stable-msvc, VS Build Tools 2026, Node 24/npm 11, Python venv at .venv (3.12, core installed editable; pip install pyinstaller into it).

DELIVERABLES:
1. apps/desktop/ : package.json (devDependency @tauri-apps/cli v2; scripts "tauri", "dev" = tauri dev, "build" = tauri build, "sidecar" = build the Python sidecar) and src-tauri/ (Cargo.toml, tauri.conf.json, build.rs, src/main.rs + lib.rs, capabilities/default.json, icons/).
   - tauri.conf.json: productName "VoltEngine", identifier "org.voltengine.app", window 1440x900 min 1100x700, title "VoltEngine". build.devUrl http://localhost:5173, frontendDist ../../web/dist, beforeDevCommand / beforeBuildCommand run apps/web's dev/build. bundle targets ["nsis"], externalBin ["binaries/voltengine-api"], resources: the repo's standards/packs directory and standards/registry.json (bundled read-only). CSP that allows connect-src to http://127.0.0.1:* only.
   - Icons: make a simple original lightning-bolt-on-dark-square SVG (#0F172A bg, #10B981 bolt) and generate all sizes with `tauri icon`.
2. Sidecar lifecycle in Rust:
   - On setup, pick a free port (bind TcpListener to 127.0.0.1:0, read the port, drop it).
   - Release build: spawn the bundled sidecar `voltengine-api` via tauri-plugin-shell with env VOLTENGINE_PORT=<port> and VOLTENGINE_STANDARDS=<resource dir>/standards (or wherever resources land; verify the real path).
   - Debug build (`tauri dev`): spawn <repo>/.venv/Scripts/python.exe -m voltengine.api.app (add `if __name__ == "__main__": main()` to app.py if missing - the ONLY core change allowed) with the same env, so devs don't need to rebuild the sidecar.
   - Expose a command `api_base_url() -> String` ("http://127.0.0.1:<port>"). Log sidecar stdout/stderr to the Tauri log. Kill the child on app exit (RunEvent::Exit / ExitRequested) - no orphan python processes. If the sidecar dies, emit an event the UI shows in the Console tab.
3. Sidecar build: apps/desktop/scripts/build-sidecar.ps1 - PyInstaller --onefile from a small entry script (apps/desktop/sidecar/entry.py calling voltengine.api.app.main), collect pandapower/pandas/scipy/numpy data & hidden imports as needed (pandapower needs its package data and std_types), exclude matplotlib/IPython/tkinter if unused to keep size down. Output renamed to apps/desktop/src-tauri/binaries/voltengine-api-x86_64-pc-windows-msvc.exe (Tauri's target-triple naming; get the triple from `rustc -vV`). Add binaries/ and target/ to .gitignore (do not commit the exe). Smoke-test the exe: run it with VOLTENGINE_PORT=8799 and VOLTENGINE_STANDARDS, GET /health and POST /studies/load-flow with examples/factory_substation.volt.json and pack_id "pack-iec-global" must succeed.
4. Web app integration (apps/web, keep it working in a plain browser too):
   - src/platform.ts: isTauri() (window.__TAURI_INTERNALS__), getApiBase() (Tauri -> invoke("api_base_url"); browser -> VITE_API_URL or http://127.0.0.1:8765), openGridFile()/saveGridFile(grid, path?) using @tauri-apps/plugin-dialog + @tauri-apps/plugin-fs in Tauri (filters: VoltGrid *.volt.json / *.json), and the existing browser download/upload behaviour otherwise.
   - main.tsx: use getApiBase(); while the sidecar starts, poll /health and show status pill "Starting solver…", then "Solver ready". Ctrl+O open, Ctrl+S save (to current path, or Save As if none), Ctrl+Shift+S save as. Track current file path and dirty flag; window title "<file name>[*] — VoltEngine".
   - Keep `npm run lint`, `npm test`, `npm run build` green; add vitest for platform.ts browser fallbacks.
5. docs: apps/desktop/README.md (prereqs, `npm run sidecar`, `npm run dev`, `npm run build`, where the installer lands, troubleshooting) and update the root README quick start with the desktop section.

CONSTRAINTS: Don't touch standards/, core/ (except the one __main__ guard), examples/. Do NOT git commit. Tauri v2 APIs only (not v1). Minimal capability permissions (dialog open/save, fs read/write limited to user-chosen files, shell sidecar execute for voltengine-api only). No telemetry, no network at runtime besides 127.0.0.1.

DEFINITION OF DONE (paste the final lines of each):
- `npm run sidecar` builds the exe and its smoke test passes.
- `npm run build` in apps/desktop produces an NSIS installer (give its path and size, and the sidecar exe size).
- Launching the built app (the exe in src-tauri/target/release) starts the sidecar on a free port; the example grid loads; a load flow returns results; closing the app leaves no voltengine-api / python process running (check with tasklist).
- apps/web: lint, test, build pass. `.venv\Scripts\python -m pytest core -q -p no:cacheprovider` still passes.
FINAL MESSAGE (<= 30 lines): files created, the commands and their results, sizes, anything not verified, known limitations.
````
