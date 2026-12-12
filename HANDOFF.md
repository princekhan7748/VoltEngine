# VoltEngine — HANDOFF (read this first)

> **Purpose:** let any AI agent (Claude, Codex/ChatGPT, Gemini, Copilot…) pick up the build exactly where the last one stopped.
> **Rule for whoever works here:** update the *Status board* and *Log* sections before you stop, every time. Keep entries short and dated (Asia/Dhaka, UTC+6).
> **Last updated:** 2026-12-10, end of session 4 (Kilo lead + delegated units). All §7 items done and committed; desktop sidecar rebuilt with the new core (ANSI/BNBC/PDF) and smoke-tested; installer silent install/uninstall verified.

---

## 1. What VoltEngine is (30 seconds)

An open-source, local-first **power-systems IDE** (a modern open ETAP). The user draws a single-line diagram (SLD); the app runs deterministic **load flow** and **IEC 60909 short circuit** (pandapower), checks results against a regional **Standards Pack** (IEC global, ANSI US, Bangladesh BNBC), and later exports BOM + compliance report. Web UI = React 19 + React Flow (later wrapped in Tauri v2). Backend = Python 3.12 FastAPI sidecar on `127.0.0.1:8765`.

- Full product spec: `docs/VoltEngine_Execution_Plan_Features_UI-UX_Specification.md` (900 KB because of inline base64 images — skip them). Treat the **"Global"** version of the plan as current (Bangladesh = one pack among several).
- Pack spec: `docs/03_Tech_Stack_and_Components/04_Standards_Pack_Repository_Schema_Spec.md`
- Roadmap: `docs/05_Business_and_Roadmap/`
- **Competitor benchmark — PSS®E 36.7** (owner has it installed + licensed at `C:\Program Files\PTI\PSSE36\36.7`, manuals in `DOCS\`, Python API `PSSPY313/314`, example cases in `EXAMPLE\`): `docs/research/psse-feature-benchmark.md` — capability map, priority list, and a plan to use PSS/E as a validation oracle. Never commit PSS/E files/manuals into the repo.
- UI mockups: `docs/ui-mockups/*.jpg`
- Source of the docs: owner's Google Drive folder `1SSymtWJpKLxSdv3kXTIsBDbsnWWt4u3s` (already downloaded; no need to refetch).

## 2. Hard rules (from the owner)

1. **Claude is the "general"**: split work, delegate to other AIs, review, integrate. Playbook: `C:\Users\rashe\Documents\prompts\orchestration\PLAYBOOK.md`; log results in `SCORECARD.md` next to it.
2. **Coding routing:** Antigravity first (`ask_antigravity`, gemini-4-hydrogen for everyday code). It failed in session 1 ("agy not found") but **works again as of 2026-12-09** (ping OK). Fallbacks that built the current code: **ChatGPT (`ask_chatgpt`, Codex)** for Python/core, **Copilot (`ask_copilot`)** for the web app. Kimi/Mistral are manual relays only.
3. **The lead (not the delegate) commits.** Delegates are told "Do NOT git commit". Review every delegated diff and run the tests before committing.
4. **VoltGrid v1.0 is FROZEN**: `core/src/voltengine/cgm/models.py` + `standards/schemas/voltgrid.v1.schema.json`. Don't rename/remove fields; minimal bug fixes only, and list them in the commit message.
5. GitHub issues taken → assign `princekhan7748` (`gh issue edit <n> --add-assignee princekhan7748`).
6. Never send secrets to free models (OpenCode / OmniRoute free providers).

## 3. Environment

| Thing | Value |
|---|---|
| Repo | `C:\Users\rashe\Documents\voltengine` (git, branch `main`) → **private** GitHub https://github.com/princekhan7748/voltengine (`origin`) |
| Python | repo-root `.venv` (Python 3.12.10), core installed editable (`pip install -e core[dev]`), pandapower 3.5.6, pydantic 2, fastapi, httpx, pytest |
| Core tests | `.venv\Scripts\python -m pytest core -q -p no:cacheprovider` (the `-p no:cacheprovider` avoids a WinError 5 on `core/.pytest_cache`) |
| Pack CLI | `.venv\Scripts\volt-pack validate standards\packs\<id>` · `volt-pack lock` · `volt-pack list` |
| API | `.venv\Scripts\voltengine-api` → http://127.0.0.1:8765/docs (env `VOLTENGINE_PORT`) |
| Web | `cd apps\web` → `npm install`, `npm run dev` (5173), `npm test` (vitest), `npm run lint` (tsc), `npm run build`, `npm run gen:types` |
| Node / npm | 24 / 11 |

## 4. Repo map

```
core/src/voltengine/
  cgm/models.py            VoltGrid v1.0 pydantic models (FROZEN contract)
  solvers/pandapower_bridge.py   VoltGrid -> pandapower (to_pandapower, IdMap)
  solvers/import_pandapower.py   pandapower -> VoltGrid (from_pandapower)
  solvers/studies.py       run_load_flow / run_short_circuit -> StudyResults
  checks/rules.py          evaluate_load_flow / evaluate_short_circuit -> Violations
  benchmarks.py            ieee9/14/30/33bw as VoltGrid
  api/app.py               FastAPI sidecar
  packs/{models,loader,cli}.py   Standards Pack loader (extends, merge, sha256) + volt-pack CLI
core/tests/                pytest
standards/schemas/         voltgrid.v1, pack.volt, rules, catalog, rates JSON Schemas
standards/packs/           pack-iec-global, pack-ansi-us, pack-bd-bnbc (extends iec)
standards/registry.json    pack sha256s (regenerate with `volt-pack lock`, never by hand)
apps/web/src/              React app: model/flow.ts (grid<->React Flow), model/voltgrid.ts (generated types), diagram.tsx, store.ts
examples/factory_substation.volt.json   sample 11/0.415 kV substation
docs/handoff/unit-briefs.md   VERBATIM prompts sent to each delegated unit (scope + definition of done)
```

## 5. Work units (milestone 1–2 foundation)

The full scope and acceptance criteria for each unit is in `docs/handoff/unit-briefs.md` (Brief 6 = packs, Brief 7 = web, Brief 8 = core solver rework). Re-use those prompts when re-delegating; prepend the current review findings.

| Unit | Owner (delegate) | Brief | Definition of done |
|---|---|---|---|
| A. Core solver + rules + API | ChatGPT | 8 | `pytest core` passes; parity ≤1e-5 p.u. on ieee9/14/30/33bw; hand-calc SC 14.434 kA ±1e-3; API endpoints tested |
| B. Standards Packs | ChatGPT | 6 | `volt-pack validate` exits 0 for all 3 packs; `volt-pack lock` works; `test_packs.py` passes |
| C. Web IDE | Copilot | 7 | `npm install`, `npm run build`, `npm test` pass; dev server renders example without console errors |

## 6. Status board  ← UPDATE THIS

Milestone 1–2 foundation: **all three units done, reviewed, committed** (2026-12-09).

| Unit | State | Evidence |
|---|---|---|
| Foundation | ✅ `6db7467` | VoltGrid schema, example grid, docs |
| A. Core | ✅ `9399189`, `91263af` | `pytest core` → **19 passed**. Parity ieee9/14/30/33bw: Δ = 0 (exact). Example SC: bus-11kv 13.131, bus-04kv 27.013, bus-mcc 18.963 kA. API: `pack_id` in study body loads that pack's rules; `GET /packs`. |
| B. Packs | ✅ `7196081` | `volt-pack validate` exit 0 for all 3 packs; `volt-pack lock` leaves `registry.json` unchanged (hashes stable). Catalog spot-check OK (Cu 95 mm² 0.248 Ω/km @90 °C; Icm/Icu = 2.1). |
| C. Web | ✅ `a0bf8b4` | `npm run lint` ok, `npm test` 8 passed, `npm run build` ok. **Browser-verified** with API: canvas draws the example; LF badges 1.00/1.01/1.01 p.u., TR-1 60 %, cbl-mcc 39 %; SC badges 13.1/27.0/19.0 kA. |
| D. Desktop | ✅ committed (see log) | PyInstaller sidecar (`118.62 MB`) built + smoke-tested (8799); NSIS installer built (`120.57 MiB`); `voltengine.exe` + `tauri dev` verified (free port, LF converged, no orphan processes after close); pytest 19 passed; web 13 passed. |
| E. 33 kV cables | ✅ (uncommitted) | 12 records recomputed: C geometrically (26/35 kV, t=8.0 mm, εr 2.3 → 142.5–213.9 nF/km), X +0.012, ampacity ×0.95, R unchanged; `volt-pack validate` ×3 OK, `lock` stable, `test_packs` 7 passed. |
| F. Violation demo | ✅ (uncommitted) | `examples/overloaded_feeder.volt.json`: LF converges, TR-1 170.3 %, cbl-mcc 209.0 %, MCC 0.828 p.u., critical thermal violations → Problems tab. `test_overloaded_example.py` 2 passed. |
| G. Fonts | ✅ (uncommitted) | `@fontsource/inter` (400–800 latin) + `jetbrains-mono` (400/600/700 latin) bundled; no Google Fonts. Web lint/test (18)/build pass. |
| H. M3 core | ✅ (uncommitted) | `reporting/bom.py` (`POST /bom`), `reporting/compliance.py` (`POST /report/compliance`, Jinja2; ANSI template copied in), `mcp_server.py` (`volt-mcp`, tools: list_packs/run_load_flow/run_short_circuit/generate_bom/export_compliance_report), `GET /packs` +sha256/currencies, factory example catalog_refs. Factory BOM: USD 66,540 / BDT 8,117,880 grand. Live MCP stdio smoke OK. |
| I. M2 rest (lead) | ✅ committed (session 3) | Pack manager: dropdown now fed by `GET /packs` (+ offline fallback) with sidebar pack list (version/Hz/sha/currencies, click to activate, refresh). Project Git: `project/gitversion.py` + `/project/git-init|git-status|git-commit|git-log`, sidebar Git section (init/commit snapshot, saves first). BOM/Report top-bar buttons download JSON/HTML. Core suite **45 passed**, web **18 passed**. |
| J. Sidecar rebuild | ✅ (session 4) | PyInstaller exe rebuilt with jinja2 (`132.83 MiB`, was 118.92), NSIS installer `135.19 MiB`; bundled-exe smoke all PASS (packs sha/currencies, LF, BOM 66,540, HTML+PDF report, git-status); graceful app close → 0 orphans; silent install/uninstall PASS (per-user). |
| K. BNBC verified | ✅ (session 4) | Web-verified vs BNBC 2020 Part 8 (gazette mirror + Power Division PDF, spot-checked by lead): total voltage drop **2.5%** distribution-point→farthest load (Sec 1.3.9.2(a)), lighting 1%/30 m reference (Sec 1.3.4.3(m)), substation trigger **>50 kW** (Sec 1.3.18.1), earthing ~1 Ω documented (Sec 1.3.32.7). Pack + RAG summary updated, relocked. Caveat: secondary reports cite a later 80 kW notification — verify current DISCO notice. |
| L. ANSI C37 path | ✅ approx. (session 4) | `solvers/ansi_sc.py`: per-unit Ybus symmetrical duty (prefault = nominal), X/R crest peak; dispatch via pack rules `standard: ANSI_C37` or payload `standard`. Factory: HV 13.13 kA (=250 MVA hand calc), LV 27.0 kA. 3ph only; no decrement/ith — documented in code + pack limitation. 5 tests. |
| M. PDF report + MCP panel | ✅ (session 4) | `POST /report/compliance-pdf` (xhtml2pdf, pure-Python; bundle collects added). Web: PDF button + sidebar **MCP TOOLS** panel running the real `volt-mcp` catalogue against the local API. Core **52 passed**, web **20 passed**. **Final sidecar rebuilt again** with L+K+M: exe `132.83 MiB`, installer `135.19 MiB`, bundled smoke incl. ANSI (LV 27.0 kA), BD overloaded voltage-drop 14.7% vs 2.5%, PDF `%PDF-1.4` — all PASS; silent install/uninstall PASS. |
| N. Batch 1 engines | ✅ (session 5) | `4ef4fef` model check (`checks/model_check.py`), N-1 contingency (`solvers/contingency.py`, isolated-bus reporting), load/gen scaling + area summaries; `2a654c3` IEEE 1584 arc-flash estimate (2002 model, labelled) + breaker duty table; `3138ce6` PSS/E RAW import + auto-layout, unbalanced SC zero-sequence defaults. |
| O. Batch 2 engines | ✅ (session 5) | `7846896` classical transient stability (swing equations, fault events); `ea68774` time-series load flow, OPF dispatch, PV/QV curves; `3d3e8ee` harmonic frequency scan + motor-starting dip; `de97b06` Python SDK facade (`sdk.py`), case compare, XLSX results export (openpyxl). Core suite **133 passed** at this point. |
| P. API + MCP wiring | ✅ `c327d87` (session 5) | 16 new FastAPI endpoints (`/checks/model`, `/studies/{contingency,time-series,opf,pv-curve,qv-curve,dynamics}`, `/checks/{harmonics,motor-start,arc-flash}`, `/report/duty`, `/grid/{scale,areas,compare}`, `/import/raw`, `/results/export-xlsx`) + MCP server extended 5 → 16 tools (same names). `core/tests/test_new_endpoints.py` 11 passed. |
| Q. Web advanced studies | ✅ `94f62e1` (session 5) | Top-bar fault type (3ph/1ph/2ph) + max/min case selectors drive SC/duty/motor; left-panel **ADVANCED STUDIES** section (target bus + motor kVA controls, all Batch 1/2 actions, RAW import + compare-with-file pickers); new **Studies** drawer tab (summary lines + generic result table + raw JSON) and **Data** spreadsheet tab (bulk-edit buses/transformers/lines/loads/PV, commit on blur); XLSX export button; MCP panel now lists all 16 tools. Web lint + **28 passed** + build pass. |
| R. Sidecar + installer rebuild | ✅ (session 5) | Sidecar exe `132.92 MB`; bundled-exe smoke ALL PASS incl. new endpoints (model check 0 violations, contingency isolates `bus-04kv`, time-series worst step, OPF optimal, PV points, dynamics graceful, harmonics THD>0, motor dip, arc-flash rows, duty switches, scale total 1.2 MW, XLSX `PK` zip 8,977 B, RAW import 2 buses). NSIS installer `135.30 MiB` at `apps/desktop/src-tauri/target/release/bundle/nsis/VoltEngine_0.1.0_x64-setup.exe`. Full suites: core **144 passed**, web **28 passed**. |
| S. Light/dark redesign + frameless title bar + Home/Annotations | ✅ (session 6) | Replaced rejected warm-charcoal UI with reference-based design: light theme verbatim from owner mock (Inter, `#F7F9FB`/`#FFFFFF`, green `#2BB889` fills), dark theme derived on dark slate, toggle persisted in `localStorage` (light default), ≥12 px type floor, all token pairs verified WCAG AA (accent text uses AA-darkened `--accent-ink`, not raw `#2BB889`). Custom frameless title bar (`decorations:false`, drag regions, min/max/restore/close via `@tauri-apps/api/window`, hidden in browser), File/Edit/View/Help menus + centred Ctrl+K search + gear theme menu wired to real handlers; mode tabs (Home/SLD/Studies/Short Circuit/Standards/Annotations/Reports/Benchmarks), grouped toolbar (Tools/Equipment/Analysis/Export/Help), left stepper, canvas tabs, truthful status bar (no fake autosave). New **Home** dashboard view. **Annotations** got full core schema support (`annotations[]` on VoltGrid, additive — old files still parse; regenerated JSON schema + TS types; core tests `test_annotations.py`, web flow/store tests). Sidecar rebuilt (annotation-aware, smoke PASS incl. annotated grid load flow), NSIS installer `135.29 MiB` (`141,865,648` bytes), silent install/uninstall PASS. Core **147 passed**, web lint + **30 passed** + build. |
| T. Playwright E2E release gate (H4) | ✅ `f4e2f52` | `@playwright/test` 1.66 + headless Chromium; `apps/web/playwright.config.ts` starts the real API + built Vite preview (CORS origins for `:4173` added in `api/app.py`). `e2e/smoke.spec.ts`: sample grid, add-bus P0 regression, select/drag/delete/undo, annotations, load-flow converged + integer-ms + unsaved-state, Home benchmark load, theme persistence. **8 passed** (TCC test added in row U). Scripts: `npm run test:e2e`, `preview`. |
| U. Protection coordination TCC (A1/A2/B5) | ✅ (session 7) | `checks/tcc.py`: IEC 60255 SI/VI/EI + definitive-time, IEEE C37.112 MI/VI/EI curves; `POST /checks/tcc` runs internal 3ph SC when no fault currents given. Additive `Relay`/`CoordinationPair` schema on VoltGrid (regenerated JSON schema + TS types; unknown-bus relay refs rejected; old files load). Web **TCC drawer tab**: relay editor (bus/CT/pickup/curve/TMS + pickup/TMS sliders), pair editor, log-log SVG plot, per-pair CTI PASS/FAIL table. Documented simplification: downstream-bus fault current assumed through both relays (`checks/tcc.py`). Core `test_tcc.py` 9 + `test_tcc_endpoint.py` 1 passed (IEC SI M=10 TMS=0.5 ~= 1.485 s hand calc); web 35 passed; E2E TCC test PASS verdict renders. **Sidecar/installer NOT yet rebuilt with TCC — rebuild before release.** B5 remainder: Python/script terminal not done. |
| V. Automatic cable sizing (A5) | ✅ (session 7) | `checks/cable_sizing.py`: per line, smallest pack-catalogue cable (same conductor/insulation/voltage family as current `catalog_ref`) passing ampacity, voltage drop (default 2.5%) and adiabatic SC withstand (`S >= Ik*sqrt(t)/k`, k by conductor/insulation, t default 1.0 s). `POST /checks/cable-sizing` runs LF (branch I, cos phi from P/Q) + 3ph SC server-side; MCP `size_cables` tool (17 tools; web catalogue + test updated). Web: Advanced Studies action, Studies-tab table (load/current cable/checks/proposal/status) with **Apply** per undersized line (store undo; re-run to verify). `core/tests/test_cable_sizing.py` 6 passed (drop hand calc, ampacity upsizing 95->240, SC-binding 95->150, ok/no-load-data, endpoint factory ok). Core **163 passed**, web lint + **37 passed** + build, Playwright **9 passed**. Limitation in report notes: pack ampacity used as-is, no extra installation derating. **Sidecar/installer rebuild still pending (rows U+V).** |

### Engineering decisions / gotchas (don't re-litigate)
- **SC hand-calc:** at the infeed bus Ik'' = S''kQ / (√3·Un) — the c-factor cancels because Z_Q = c·Un²/S''kQ, and R/X only splits |Z_Q|. 250 MVA @ 11 kV → **13.122 kA**. The 14.434 kA (1.1·S/(√3·Un)) in Brief 8 was wrong; the test now asserts 13.122 ± 1e-3.
- pandapower 3: use keyword args for every `create_*`; `tap_changer_type="Ratio"` when taps exist; bus coords live in `net.bus["geo"]`.
- React Flow: `@xyflow/react/dist/style.css` must be imported, and `dimensions`/`select` node changes must NOT clear results (only ended drags and real edits do).
- First load flow after API start takes ~2.5 s (pandapower import); later runs are fast.
- **Smoke-testing the bundled sidecar from a script: drain or redirect stdout.** An undrained `subprocess.PIPE` fills (~64 KB of pandapower/pandas warnings) and then blocks the server thread mid-request — looks exactly like an endpoint hang (session 5: XLSX "hung" reproducibly until stdout was redirected to a file). Tauri/hosts must consume or null the sidecar's stdout.
- **Frameless title bar (session 6):** `decorations: false` in `tauri.conf.json`; window controls in `platform.ts` (`windowMinimize/ToggleMaximize/Close`, `onWindowMaximized` via `onResized`), rendered only when `isTauri()`. Drag via `data-tauri-drag-region` on brand/centre areas (+ double-click toggles maximise). Browser preview has no window buttons by design.
- **Installer/sidecar rebuild while previous binaries run:** a running `voltengine.exe`/`voltengine-api` (even a forgotten smoke-test sidecar) locks `target\release` and `binaries\*.exe` — silent install then appears to succeed without updating files, and sidecar `Copy-Item` fails "being used by another process". Kill stale processes (check `Win32_Process.ExecutablePath`) before rebuilding; verify installed file timestamps/sizes after.
- **Theme:** light/dark in zustand store (`theme`, persisted `localStorage` key `voltengine-theme`, light default), applied as `data-theme` on `<html>`; diagram colours are a per-theme map in `diagram.tsx` (CSS vars alone can't reach React Flow props). Mock green `#2BB889` fails AA as small text — use `--accent-ink` for text, green only as fill/busbar.
- **Windows icon embedding (session 6):** `tauri_build` does not watch icon files — an icon-only change silently keeps the old exe resource (`cargo clean -p voltengine` does NOT fix it; build-script output survives). `build.rs` now emits `cargo:rerun-if-changed` for `icons/icon.ico` + `icons/icon.png`; verify by extracting the exe icon (`[System.Drawing.Icon]::ExtractAssociatedIcon`) after rebuild. Also: NSIS reinstall reuses the last install dir from the uninstall registry entry — pass `/D=<path>` explicitly when the target dir matters, and clear the icon cache (`ie4uinit -ClearIconCache`) or Explorer/taskbar keeps showing the old icon for a replaced exe path.

### Known gaps / tech debt
- `pack-ansi-us` ANSI path is an approximation (symmetrical duty only; no C37.010 decrement/interrupting duty, motor contribution, taps/phase shift). IEC 60909 remains the validated path.
- BNBC values verified against public BNBC 2020 text (Unit K) — remaining owner check: confirm the currently-notified substation threshold (50 kW in BNBC text vs reported 80 kW notification) with the DISCO.
- Desktop: PyInstaller `--onefile` sidecar now 132.92 MB (openpyxl added for XLSX export), ~5–6 s cold start. Consider `--onedir` as a Tauri resource for faster start.
- Desktop: silent install/uninstall verified (session 4 build; session 6 rebuild verified too); still needs a human pass over the NSIS wizard screens, native Open/Save dialogs and the pack-manager/Git/MCP-panel/PDF controls **plus the session-5 Studies/Data tabs, spreadsheet cells, RAW/compare file pickers, and session-6 frameless title bar interactions (drag, double-click maximise, edge resize, min/max/close), light/dark toggle persistence, Home view and Annotations edit/drag** in the running app. Windows-only build so far (no macOS/Linux sidecar).
- Feature-gap closure status (session 5): Batch 1/2 landed model check, contingency, scaling/areas, arc flash (IEEE 1584-**2002** estimate, labelled — not 2018), breaker duty, RAW import, unbalanced SC (zero-seq defaults), time series, OPF, PV/QV, classical dynamics (swing equations only — no full RMS/EMT models), harmonics scan, motor starting, SDK, compare, XLSX. Remaining vs ETAP/PowerFactory/PSS®E: PSS/E oracle validation harness not built (owner has PSS/E 36.7 locally), chat-style AI copilot needs an LLM backend.
- Compliance PDF via xhtml2pdf (CSS subset; `border-collapse` ignored — tables render acceptably). MCP server minimal stdio (no auth/transport config); in-app panel runs tools locally — a chat-style AI copilot would need a configured LLM backend.
- Desktop build: `cd apps/desktop; npm run sidecar` (rebuild the exe after any core change!) then `npm run build`; installer → `apps/desktop/src-tauri/target/release/bundle/nsis/`. Dev: `npm run dev` (uses .venv python, no sidecar rebuild).
- Untracked and not ours: `.commandcode/` (another tool's folder) and an empty root `package-lock.json` — left alone; ask the owner before deleting.

## 7. Next steps (in order)

> **Product form (owner confirmed 2026-12-09):** VoltEngine is an **offline desktop app**: Tauri v2 shell wrapping the React UI, with the Python FastAPI solver as a local sidecar process. The browser is only a dev/test harness (and a possible later cloud edition). Don't build it as a hosted web app.

1. Human desktop pass: NSIS wizard, native Open/Save dialogs, pack manager / Git snapshot / MCP panel / PDF download / **Studies + Data (spreadsheet) tabs, RAW import, compare-with-file** in the running app; **frameless title bar (drag/resize/maximise-restore/close), theme toggle + persistence across restarts, Home view, Annotations (add/double-click edit/drag/delete, saved to file)**; sidecar-crash message.
2. Confirm current DISCO substation threshold notification (BNBC text 50 kW vs reported 80 kW).
3. ANSI C37.010 decrement + interrupting duty if ANSI compliance use is required (currently symmetrical-duty estimate only); validate against a worked C37.010 example.
4. `--onedir` sidecar packaging to cut the ~6 s cold start; macOS/Linux sidecar builds.
5. Chat-style AI copilot panel (needs LLM backend choice/config); PSS/E benchmark priorities in `docs/research/psse-feature-benchmark.md` (validation-oracle harness).

## 8. Log  ← APPEND HERE (newest last)

- **2026-12-08 18:18–18:37 (session 1, `71709eb2`)** Downloaded the 28 Drive docs → `docs/`. Scaffolded repo, VoltGrid v1.0 schema, example grid; commit `6db7467`. Antigravity MCP unusable (no `agy`). Dispatched units A (ChatGPT), B (ChatGPT), C (Copilot) in parallel. Unit A first pass rejected (transformer args positional/wrong, fake zero-seq defaults, shunt sign, no tests) → re-sent as Brief 8. Session hit the 5-hour usage limit at 18:37; delegates kept writing files until ~00:40 (Dec 9 local) but never reported back.
- **2026-12-09 (session 2)** Audited leftovers (see status board). Wrote this HANDOFF.md and `docs/handoff/unit-briefs.md`. Resuming units A–C.
- **2026-12-09 (Unit A)** Added parity, short-circuit, load-flow, rule and API tests. Full core suite: 18 passed. No solver physics changes; `/validate` accepts omitted `buses` because model defaults are valid, so API test uses `{"grid": {}}` as invalid input and route handling was tightened to require explicit buses.
- **2026-12-09 (review, Claude)** ChatGPT's claim that R/X explains 13.13 kA was wrong (see decisions); fixed the SC test. Committed A `9399189`, B `7196081`. Browser test of the web found a blank canvas (missing React Flow CSS) and lost results (dimension changes cleared them), and no pack was sent → Copilot fixed web, ChatGPT added `pack_id` + `GET /packs`. Re-verified in browser; committed `91263af`, `a0bf8b4`. Milestone 1–2 foundation complete.
- **2026-12-09** Created private repo https://github.com/princekhan7748/voltengine and pushed `main`.
- **2026-12-09 06:55 (Unit D, Antigravity)** Built `apps/desktop` Tauri v2 shell, PyInstaller `--onefile` sidecar (`118.62 MB`), icon set, and NSIS installer (`120.57 MiB`); integrated `apps/web/src/platform.ts` (Tauri dialog/fs, `api_base_url`, shortcuts, dirty title, sidecar status/events); added `__main__` guard in `app.py`. Verified both release exe and `tauri dev` end-to-end plus `tasklist` cleanup (no commit).
- **2026-12-09 (review, Claude)** Re-verified with a *graceful* window close (Antigravity had used taskkill): app + both sidecar processes exit, 0 left. Removed unneeded `shell:allow-execute` from the webview capability (Rust spawns the sidecar), untracked `tsconfig.tsbuildinfo`, rebuilt installer, re-tested SC via the bundled sidecar with pack-bd-bnbc. Committed Unit D. M2 desktop shell done.
- **2026-12-10 (session 3, Kilo lead)** Executed §7 in parallel units (Kilo subagents, disjoint files): E 33 kV cable recompute (C geometric 142.5–213.9 nF/km; delegate caught a ×1e6→×1e12 error in the brief), F overloaded example (TR-1 170 %, cbl-mcc 209 %), G fontsource bundling (latin subsets, Inter 800 added on review), H M3 core (BOM/compliance/MCP + ANSI template + factory catalog_refs). Lead: I pack manager + project Git versioning (`project/gitversion.py`, `/project/git-*`, sidebar UI, BOM/Report buttons), full verification core 45 passed / web 18 passed / pack validate+lock stable / MCP stdio smoke. All **uncommitted** pending owner review; sidecar rebuild still needed.
- **2026-12-10 (session 4, Kilo lead)** Committed session 3 (6 commits). Delegates: sidecar rebuild+installer+smoke (all PASS, silent install/uninstall too), BNBC web research (2.5 % / 50 kW / 1 Ω with gazette sources; lead spot-checked the two key values). Lead: applied BNBC pack changes (Unit K), implemented ANSI C37 symmetrical path (Unit L; hand-calc exact 13.122 kA, factory LV 27.0 kA ≈ IEC), PDF report via xhtml2pdf (Unit M; WeasyPrint rejected — native GTK dep), web MCP tools panel + PDF button. Final sidecar rebuild with all of it: exe 132.83 MiB, installer 135.19 MiB, bundled smoke incl. ANSI/BD-voltage-drop/PDF all PASS, graceful close 0 orphans. Core 52 passed, web 20 passed.
- **2026-12-10 (session 5, Kilo lead)** Closed the remaining feature gaps vs ETAP/PowerFactory/PSS®E/PowerWorld/MiPower. Batch 1 engines (`4ef4fef`, `2a654c3`, `3138ce6`): model check, N-1 contingency, scaling/areas, arc flash, breaker duty, RAW import+auto-layout, unbalanced SC. Batch 2 engines (`7846896`, `ea68774`, `3d3e8ee`, `de97b06`): dynamics, time series, OPF, PV/QV, harmonics, motor starting, SDK, compare, XLSX (core 133 passed). Lead wired 16 FastAPI endpoints + extended MCP server 5 → 16 tools (`c327d87`, 11 new endpoint tests), then web UI (`94f62e1`): fault/case selectors, Advanced Studies panel, Studies + Data/spreadsheet drawer tabs, RAW import, compare-with-file, XLSX button. Full verification: core **144 passed**, web lint + **28 passed** + build. Sidecar rebuilt (`132.92 MB`, openpyxl hook picked up automatically) + NSIS installer rebuilt (`135.30 MiB`; built via alternate `CARGO_TARGET_DIR` because the session-4 app window was still running with unsaved changes and locked `target\release` — left untouched, installer copied to the standard bundle path); bundled-exe smoke ALL PASS incl. XLSX/RAW/contingency/duty/arc/harmonics/motor. One red herring chased: XLSX "hang" in bundled smoke was the harness's undrained stdout PIPE blocking the server (see gotchas) — endpoint itself fine (2.8 s isolated).
- **2026-12-11 (session 6, Kilo)** Owner rejected the session-5 warm-charcoal UI draft ("worse and completely like out of date") and supplied an HTML/CSS reference mock. Implemented the agreed plan (`.kilo/plans/1796874331363-reference-light-dark-redesign-plan.md`): custom frameless title bar, light reference theme + derived dark theme with persisted toggle (light default, ≥12 px, all pairs AA-verified), mode tabs/grouped toolbar/stepper/status bar wired to existing handlers, new Home dashboard, and full-stack **Annotations** (additive `annotations[]` schema field → regenerated JSON schema/TS types → React Flow annotation nodes with drag/double-click edit, right-panel list editor). Verification: core **147 passed**, web lint/**30 passed**/build, contrast script all AA, sidecar rebuilt (old binary would have rejected annotated grids — `extra=forbid`) + bundled smoke PASS with annotated grid, NSIS installer `135.29 MiB` rebuilt and silent install/uninstall verified (fresh-dir). Red herring: silent install initially "succeeded" without updating files because a stale session-5 app instance locked the exe (see gotchas). Browser preview at http://localhost:4173 left running for owner visual pass (light; toggle for dark).
- **2026-12-12 (Kilo)** Repo transferred to `The-Studio-of-Sadiq/VoltEngine` (remote updated; history/tags preserved — releases from now on live there). Desktop-audit issue #1 fully closed (P0 React #185 crash + ErrorBoundary and P1 benchmark `pp_dir` fix in `1fc34e5`; P2 mini-map node dimensions, P3 frequency/elapsed/Saved-state fixes in `d278044`; web **32 passed**). **First pre-alpha release `v0.1.0-alpha.1`** published on the new repo as a GitHub prerelease with the NSIS installer attached (135.49 MiB): https://github.com/The-Studio-of-Sadiq/VoltEngine/releases/tag/v0.1.0-alpha.1

- **2026-12-12 (session 7, Kilo)** Executing `remaining_task.md` in §9 order. H4 Playwright E2E gate (`f4e2f52`, 7 tests then 8 with TCC). A2+A1+B5 TCC batch: protection model schema (relays/CT/curves/pairs, regenerated schema+TS, migration-safe), `checks/tcc.py` IEC/IEEE engine, `POST /checks/tcc`, web TCC tab (editors, sliders, log-log plot, CTI verdicts). Verification: core **157 passed**, web lint + **35 passed** + build, Playwright **8 passed**. Fixed along the way: vitest was collecting `e2e/smoke.spec.ts` (include restricted to `src/**`); `flow.nextId` now scans relay/pair ids. Sidecar/installer rebuild still pending for this batch.
- **2026-12-12 (session 7, Kilo)** A5 automatic cable sizing: engine (`checks/cable_sizing.py`, ampacity + 2.5% voltage drop + adiabatic SC withstand over pack catalogue families), `POST /checks/cable-sizing`, MCP `size_cables` (17th tool), web Studies action + Apply-with-undo table. Verification: core **163 passed**, web **37 passed**, Playwright **9 passed** (strict-mode locator fixed: MCP row also matches "Auto-size cables" text — filter by exact tool-name). Sidecar/installer rebuild still pending.

## 9. How to resume (for a new agent)

1. Read this file, then `docs/handoff/unit-briefs.md` for the unit you're taking.
2. `git status` + `git log --oneline` to see what's committed; the status board says what's verified.
3. Run the test commands in §3 to confirm the current state before changing anything.
4. Past Claude transcripts: `C:\Users\rashe\.claude\projects\C--Users-rashe-Documents-voltengine\*.jsonl` (session 1 = `71709eb2…`), archives in `~/.claude/session-archives/`.
5. Before stopping: update §6 and §8.
