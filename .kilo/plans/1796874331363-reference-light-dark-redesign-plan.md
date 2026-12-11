# Plan: Reference-based light/dark redesign + custom frameless title bar + Home/Annotations views

## Goal
Replace the rejected warm-charcoal redesign (`apps/web/src/style.css`, uncommitted `main.tsx`/`diagram.tsx` edits) with a redesign matching the user-pasted HTML/CSS reference mock: Inter, clean/professional/minimal, light theme from the mock with a derived dark theme and toggle. Then finish the blocked Tauri installer rebuild and ship.

## Decisions locked with user
1. **Fully custom frameless title bar** replicating the mock (not native Windows chrome).
2. **Both themes, toggle in-app. Light is first-launch default; choice persists** in `localStorage`.
3. **Dark theme derived from the light reference** (same hue family, dark slate surfaces). Do not reuse warm-charcoal/copper tokens.
4. **Wire mock chrome to real actions AND build the missing views** (Home, Annotations). No placeholder/dead menu or tab items.
5. **Annotations get full core schema support** (JSON schema + Python models + generated TS types), even though `core/src/voltengine/cgm/models.py` was previously treated as frozen.
6. Accessibility floor overrides the mock where they conflict: **minimum 12px type, all text WCAG AA**. Mock green `#2BB889` on white (~2.9:1) is fill/large-element only; small text uses an AA-darkened green (`--accent-ink`, verify ≥4.5:1 on white and on green tint before use).

## Light tokens (from pasted reference, use verbatim)
Inter throughout. App bg `#F7F9FB`, surfaces `#FFFFFF`, canvas `#FCFDFE`, dot grid `#E8EDF0`, borders `#E1E6EA`, ink `#20262D`, muted `#68737D`, accent `#2BB889`, tint `#E6F7F1`, blue `#438DDB`, purple `#9B70D6`, teal `#148F96`, red `#D94C50`, amber `#E5A52F`. Radii 6–8px, pill chips. Wire colour `#53616D`, green busbars.

## Dark tokens (derive, then contrast-check)
Same hues on dark slate, e.g. app bg `#11171C`, panels `#182026`/`#1E2831`, canvas `#141C22`, borders `#2A3642`, ink `#E9EFF4`, muted `#9DB0C0`, accent-bright `#3CC491` for fills, `--accent-ink` lightened equivalent for text on dark (verify ≥4.5:1 on panel bg). Adjust values only to pass AA checks.

## Implementation steps (ordered)

### 1. Core schema: annotations (do first, everything depends on it)
- `standards/schemas/voltgrid.v1.schema.json`: add optional `annotations` array on Grid: `{id, text, x, y}` (x/y = canvas flow coordinates), default `[]` so existing files stay valid.
- `core/src/voltengine/cgm/models.py`: add `Annotation` model + `annotations` field on `Grid`; keep optional/default empty. Do not change any existing field semantics.
- Regenerate TS types: `npm --prefix apps/web run gen:types` → `apps/web/src/model/voltgrid.ts`.
- Add/extend core tests: old JSON without `annotations` still parses; file with annotations round-trips through API parse + save unchanged.
- Optionally add 1–2 annotations to `examples/factory_substation.volt.json` only if counts/caption logic unaffected.

### 2. Theme infrastructure (web)
- Theme state in `apps/web/src/store.ts` (zustand): `theme: "light"|"dark"`, init from `localStorage` (`voltengine-theme`), default `"light"`, setter persists. Apply via `data-theme` attribute on root element.
- `apps/web/src/style.css`: rewrite tokens — `:root` = light reference tokens, `[data-theme="dark"]` = derived dark tokens. Delete warm-charcoal palette/copper. Enforce ≥12px on all text (scale mock's 8–11px up). Keep existing class names where moving markup is cheaper than renaming; rename only where layout restructure requires.
- Restyle ReactFlow chrome in CSS per theme: Controls, MiniMap mask/border, edge labels, badges, scrollbars, selection, focus-visible outlines (visible in both themes).

### 3. Custom frameless title bar
- `apps/desktop/src-tauri/tauri.conf.json`: add `"decorations": false` to the `main` window (keep size/min-size/resizable). Keep CSP; no new permissions needed (`@tauri-apps/api` already a dependency).
- `apps/web/src/platform.ts`: add window-control helpers using `getCurrentWindow()` from `@tauri-apps/api/window`: `minimize`, `toggleMaximize`, `close`, `isMaximized` + `onResized` listener; all no-ops when `!isTauri()`.
- `apps/web/src/main.tsx`: new 42px title bar matching mock: logo mark + `VoltEngine` + `/ SLD Editor`, File/Edit/View/Help menus, centred search box (opens existing Ctrl+K command palette — reuse `commandOpen` state/handler, do not build a second palette), solver-ready pill (existing `solverStatus`), primary `Run Load Flow` (existing `runStudy("load-flow")`, with `F5` kbd), gear button (opens settings popover: theme toggle — real items only), window controls (min/max/restore/close, `data-tauri-drag-region` on empty areas, double-click drag region toggles maximise).
- Browser/dev fallback: when not Tauri, hide window-control buttons (native browser chrome present); title bar remains visual only.
- Menus wired only to existing handlers: File = Open/Save/Save As/Load benchmark…; Edit = Undo/Redo/Delete selected/Rotate; View = mode tabs, theme toggle, command palette; Help = keyboard-shortcuts popover (list shortcuts already implemented in the keydown handler). No dead items.

### 4. App frame restructure (mock layout, existing functionality)
- **Mode tabs row** (44px): Home, SLD Editor, Studies, Short Circuit, Standards, Annotations, Reports, Benchmarks. New `activeMode` state. SLD Editor = current workspace. Studies/Short Circuit/Standards/Reports/Benchmarks are accelerators to existing real surfaces (bottom Studies/Data tabs, fault-type/case selects + run short-circuit, pack manager, export actions, benchmark loader) — they must trigger those handlers, not render duplicate placeholder pages. Home and Annotations are the new views in steps 5–6. Annotations tab toggles annotation editing on the canvas (step 6).
- **Grouped toolbar** (Tools / Equipment / Analysis / Export / Help): reuse existing handlers — equipment buttons are the current palette items (keep click-add and drag-to-canvas behaviour/dataTransfer kind), Analysis = study actions from `STUDY_ACTIONS`, Export = BOM/report HTML/report PDF/XLSX, Help = shortcuts popover.
- **Left panel** (310px): Project card (existing counts) + stepper sections Setup/Model/Analysis/Outputs/Project Git/MCP Tools anchored to existing sections (packs, studies, palette/symbols, git, MCP) — reorder only, keep all existing controls working (pack select/refresh, fault selects, target bus/motor kVA, git init/commit, MCP tool Run buttons).
- **Centre**: canvas tabs row (Overview, current file name, Load Flow, Short Circuit, BOM, Data) mapped to existing bottom-tab/result state; SLD canvas via `SldCanvas`; caption under canvas computed from grid (`N buses · N branches · N model violations · 50 Hz` — violations from existing results/model-check state, no fabricated numbers).
- **Right panel** (330px): existing Properties editor restyled (header shows selected element name + kind pill, e.g. busbar config fields already in `specsFor`).
- **Status bar** (28px): solver status, active pack + frequency, saved state from real `dirty` flag (`Saved` / `Unsaved changes` — do **not** claim autosave; it does not exist), zoom % if obtainable from ReactFlow viewport else omit. No fabricated values.
- Remove/replace the old 52px `.topbar` contents (File/Open/Save/fault/pack/export controls move into title bar/menus/toolbar above; do not duplicate controls in two places where avoidable).

### 5. Home view (new, centre replaces canvas when active)
Frontend-only dashboard from existing store/API state, no new backend endpoints: project summary cards (bus/branch/load/source counts, frequency, base MVA), solver status + active standards pack, latest result summary if present (violations count, converged state), quick actions calling existing handlers (Open, Run Load Flow, Run Short Circuit, BOM, Compliance report/PDF), benchmark loader list (`ieee9/14/30/33bw`). Clicking SLD Editor tab returns to canvas.

### 6. Annotations (core schema from step 1 + web rendering)
- `apps/web/src/model/flow.ts`: convert `grid.annotations[]` to ReactFlow nodes (new node type `annotation`); position changes write back to `grid.annotations` x/y via existing `applyNodeChanges`/`updateGrid` path so undo/redo and save include them.
- `apps/web/src/diagram.tsx`: `AnnotationNode` — draggable text box, click to edit text inline (textarea/input, Enter/blur commits), delete via existing Delete-key/`removeSelected` flow; add-annotation button in Annotations mode/toolbar creates one at canvas centre (or drop point). Selection styling per theme.
- Annotations list/editor: when Annotations mode active, show list in right panel (or section) with edit/delete per item, bound to same grid field. Keep scope minimal: no per-annotation author/colour/target-linking fields beyond schema in step 1.

### 7. Diagram colours → theme tokens
- `apps/web/src/diagram.tsx`: replace hard-coded warm colours (`#d97c36` connection/MiniMap, `#33302a` dots, `rgba(18,16,13,.72)` mask) with values derived from active theme (export a small token map keyed by theme from store, or read CSS variables). Busbars green, wires `#53616D` light / lighter slate dark, dot grid per theme canvas tokens. Result badges keep tone colours but AA-checked per theme.

### 8. Verification (all must pass before installer step)
- Web: `npm --prefix apps/web run lint`, `npm --prefix apps/web run test` (existing 28 + new tests for annotation flow conversion and theme store persistence), `npm --prefix apps/web run build`.
- Core: `.\.venv\Scripts\python -m pytest core -q -p no:cacheprovider` (144 prior + new annotation schema tests).
- Contrast spot-check script/manual pass: every text token pair in both themes ≥4.5:1 (small text), ≥3:1 large/fills.
- Browser preview (vite preview + browser pane): both themes, Home view, Annotations create/edit/delete, mode tabs, menus, command palette, at minimum window width (1100px) — title bar hides window controls in browser as designed.
- Tauri dev/manual frameless checks: drag move, double-click maximise/restore + icon state sync, edge resize, min/max/close buttons, keyboard focus on controls, sidecar still starts (health pill ready). Fix before proceeding.

### 9. Installer rebuild (pre-existing blocker)
- Re-run `npm run build` in `apps/desktop` capturing **full log to a file** (previous failure log was truncated at `failed to build app`); diagnose and fix root cause, rebuild NSIS installer at `apps/desktop/src-tauri/target/release/bundle/nsis/VoltEngine_0.1.0_x64-setup.exe`.
- Smoke: silent install, launch installed app (sidecar health + one study), silent uninstall.
- Record actual installer size; replace `INSTALLER_SIZE` placeholder in `HANDOFF.md` and correct Session 5 entries claiming success prematurely.

### 10. Wrap-up
- Update `HANDOFF.md` (redesign scope, annotation schema addition, frameless title bar, known browser-fallback limitation).
- Full verification once more (core pytest + web lint/test/build) on final tree.
- Commit intended files only on `main` (redesign + schema + HANDOFF), leave `.commandcode/` and root `package-lock.json` untracked pending owner decision; push.

## Out of scope
- New backend study endpoints, LLM chat, autosave implementation (status bar must not claim it), macOS/Linux sidecars, `--onedir` sidecar switch, ANSI decrement/interrupting duty, PSS/E oracle harness.

## Risks / watchpoints
- Frameless window: maximised-state icon desync (listen `onResized`, don't poll); Windows edge-resize must still work with `decorations:false`; ensure interactive elements inside drag region have `data-tauri-drag-region="false"`/no-drag.
- Schema change: old `.volt.json` files without `annotations` must load everywhere (default `[]`); generated TS types must be regenerated, not hand-edited.
- Mock text sizes (8–11px) deliberately not copied — 12px floor changes density; check 1100px min width for overflow in title bar/toolbar/status bar.
- Green `#2BB889` text anywhere at small size is an AA failure — grep final CSS for `color: var(--accent)` on surface backgrounds and swap to `--accent-ink`.
