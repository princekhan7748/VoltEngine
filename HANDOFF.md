# VoltEngine — HANDOFF (read this first)

> **Purpose:** let any AI agent (Claude, Codex/ChatGPT, Gemini, Copilot…) pick up the build exactly where the last one stopped.
> **Rule for whoever works here:** update the *Status board* and *Log* sections before you stop, every time. Keep entries short and dated (Asia/Dhaka, UTC+6).
> **Last updated:** 2026-12-10, end of session 3 (Kilo lead + delegated units). §7 items 1, 2, 4 and the M3 core (BOM/report/MCP) are implemented and tested, **uncommitted** — review then commit per unit. Desktop sidecar must be rebuilt before release (new core deps: jinja2).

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
| I. M2 rest (lead) | ✅ (uncommitted) | Pack manager: dropdown now fed by `GET /packs` (+ offline fallback) with sidebar pack list (version/Hz/sha/currencies, click to activate, refresh). Project Git: `project/gitversion.py` + `/project/git-init|git-status|git-commit|git-log`, sidebar Git section (init/commit snapshot, saves first). BOM/Report top-bar buttons download JSON/HTML. Core suite **45 passed**, web **18 passed**. |

### Engineering decisions / gotchas (don't re-litigate)
- **SC hand-calc:** at the infeed bus Ik'' = S''kQ / (√3·Un) — the c-factor cancels because Z_Q = c·Un²/S''kQ, and R/X only splits |Z_Q|. 250 MVA @ 11 kV → **13.122 kA**. The 14.434 kA (1.1·S/(√3·Un)) in Brief 8 was wrong; the test now asserts 13.122 ± 1e-3.
- pandapower 3: use keyword args for every `create_*`; `tap_changer_type="Ratio"` when taps exist; bus coords live in `net.bus["geo"]`.
- React Flow: `@xyflow/react/dist/style.css` must be imported, and `dimensions`/`select` node changes must NOT clear results (only ended drags and real edits do).
- First load flow after API start takes ~2.5 s (pandapower import); later runs are fast.

### Known gaps / tech debt
- `pack-ansi-us` declares ANSI_C37, but the solver only computes IEC 60909 (recorded as a limitation in the pack).
- BNBC rules are marked "verify" — owner should confirm the clauses.
- ~~33 kV cables copied 11 kV values~~ ✅ fixed (Unit E). ~~Rule checks never fire on the example~~ ✅ demo added (Unit F). ~~Fonts not bundled~~ ✅ bundled (Unit G, latin subsets).
- Desktop: PyInstaller `--onefile` sidecar = 119 MB and ~5–6 s cold start (unpacks to temp each launch). Consider `--onedir` as a Tauri resource for faster start. Installer 121 MB.
- **Sidecar rebuild required**: core gained jinja2 + `reporting/`, `project/`, `mcp_server` modules after the Unit D build — run `cd apps/desktop; npm run sidecar` then `npm run build` before any release; smoke-test `/bom` + `/report/compliance` through the bundled exe.
- Desktop: not yet exercised by a human: the NSIS install wizard, native Open/Save dialogs, sidecar-crash message in the UI, new pack-manager/Git/BOM/Report controls. Windows-only build so far (no macOS/Linux sidecar).
- Compliance report is HTML only (no PDF via WeasyPrint yet); MCP server is minimal stdio (no auth/transport config, not bundled in desktop).
- Desktop build: `cd apps/desktop; npm run sidecar` (rebuild the exe after any core change!) then `npm run build`; installer → `apps/desktop/src-tauri/target/release/bundle/nsis/`. Dev: `npm run dev` (uses .venv python, no sidecar rebuild).
- Untracked and not ours: `.commandcode/` (another tool's folder) and an empty root `package-lock.json` — left alone; ask the owner before deleting.

## 7. Next steps (in order)

> **Product form (owner confirmed 2026-12-09):** VoltEngine is an **offline desktop app**: Tauri v2 shell wrapping the React UI, with the Python FastAPI solver as a local sidecar process. The browser is only a dev/test harness (and a possible later cloud edition). Don't build it as a hosted web app.

1. ~~Rest of M2: Git versioning of the project folder, Standards Pack switcher/manager.~~ ✅ done (Unit I, uncommitted): `/project/git-*` API + sidebar Git section; pack dropdown fed by `GET /packs` + sidebar pack manager.
2. ~~End-to-end violation demo~~ ✅ done (Unit F): `examples/overloaded_feeder.volt.json` + API/core tests; open it in the app and Run Load Flow → Problems tab lists critical thermal violations.
3. Milestone 3: ~~BOM + multi-currency costing~~ ✅ (`POST /bom`, USD/BDT/EUR from pack rates) · ~~compliance report~~ ✅ HTML (`POST /report/compliance`; PDF via WeasyPrint still open) · ~~MCP server~~ ✅ (`volt-mcp` stdio, 5 tools; in-app AI copilot panel still open).
4. ~~Fix the 33 kV cable data in pack-iec-global.~~ ✅ done (Unit E).
5. Rebuild the desktop sidecar + installer with the new core (jinja2, reporting/, project/) and human-test the desktop app (NSIS wizard, native dialogs, pack manager, Git snapshot, BOM/Report downloads).

## 8. Log  ← APPEND HERE (newest last)

- **2026-12-08 18:18–18:37 (session 1, `71709eb2`)** Downloaded the 28 Drive docs → `docs/`. Scaffolded repo, VoltGrid v1.0 schema, example grid; commit `6db7467`. Antigravity MCP unusable (no `agy`). Dispatched units A (ChatGPT), B (ChatGPT), C (Copilot) in parallel. Unit A first pass rejected (transformer args positional/wrong, fake zero-seq defaults, shunt sign, no tests) → re-sent as Brief 8. Session hit the 5-hour usage limit at 18:37; delegates kept writing files until ~00:40 (Dec 9 local) but never reported back.
- **2026-12-09 (session 2)** Audited leftovers (see status board). Wrote this HANDOFF.md and `docs/handoff/unit-briefs.md`. Resuming units A–C.
- **2026-12-09 (Unit A)** Added parity, short-circuit, load-flow, rule and API tests. Full core suite: 18 passed. No solver physics changes; `/validate` accepts omitted `buses` because model defaults are valid, so API test uses `{"grid": {}}` as invalid input and route handling was tightened to require explicit buses.
- **2026-12-09 (review, Claude)** ChatGPT's claim that R/X explains 13.13 kA was wrong (see decisions); fixed the SC test. Committed A `9399189`, B `7196081`. Browser test of the web found a blank canvas (missing React Flow CSS) and lost results (dimension changes cleared them), and no pack was sent → Copilot fixed web, ChatGPT added `pack_id` + `GET /packs`. Re-verified in browser; committed `91263af`, `a0bf8b4`. Milestone 1–2 foundation complete.
- **2026-12-09** Created private repo https://github.com/princekhan7748/voltengine and pushed `main`.
- **2026-12-09 06:55 (Unit D, Antigravity)** Built `apps/desktop` Tauri v2 shell, PyInstaller `--onefile` sidecar (`118.62 MB`), icon set, and NSIS installer (`120.57 MiB`); integrated `apps/web/src/platform.ts` (Tauri dialog/fs, `api_base_url`, shortcuts, dirty title, sidecar status/events); added `__main__` guard in `app.py`. Verified both release exe and `tauri dev` end-to-end plus `tasklist` cleanup (no commit).
- **2026-12-09 (review, Claude)** Re-verified with a *graceful* window close (Antigravity had used taskkill): app + both sidecar processes exit, 0 left. Removed unneeded `shell:allow-execute` from the webview capability (Rust spawns the sidecar), untracked `tsconfig.tsbuildinfo`, rebuilt installer, re-tested SC via the bundled sidecar with pack-bd-bnbc. Committed Unit D. M2 desktop shell done.
- **2026-12-10 (session 3, Kilo lead)** Executed §7 in parallel units (Kilo subagents, disjoint files): E 33 kV cable recompute (C geometric 142.5–213.9 nF/km; delegate caught a ×1e6→×1e12 error in the brief), F overloaded example (TR-1 170 %, cbl-mcc 209 %), G fontsource bundling (latin subsets, Inter 800 added on review), H M3 core (BOM/compliance/MCP + ANSI template + factory catalog_refs). Lead: I pack manager + project Git versioning (`project/gitversion.py`, `/project/git-*`, sidebar UI, BOM/Report buttons), full verification core 45 passed / web 18 passed / pack validate+lock stable / MCP stdio smoke. All **uncommitted** pending owner review; sidecar rebuild still needed.

## 9. How to resume (for a new agent)

1. Read this file, then `docs/handoff/unit-briefs.md` for the unit you're taking.
2. `git status` + `git log --oneline` to see what's committed; the status board says what's verified.
3. Run the test commands in §3 to confirm the current state before changing anything.
4. Past Claude transcripts: `C:\Users\rashe\.claude\projects\C--Users-rashe-Documents-voltengine\*.jsonl` (session 1 = `71709eb2…`), archives in `~/.claude/session-archives/`.
5. Before stopping: update §6 and §8.
