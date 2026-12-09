# VoltEngine Web IDE

The web app is a Vite/React single-line-diagram editor for VoltGrid v1.0 files.
It loads `examples/factory_substation.volt.json` on startup and edits the grid
in memory; use **Save** (or Ctrl+S) to download a `.volt.json` file.

## Run locally

```powershell
npm install
npm run dev
```

The optional FastAPI sidecar should be available at `http://127.0.0.1:8765`.
Start it from the repository root with `.venv\Scripts\voltengine-api`. The UI
shows **Solver offline** if the API is unavailable and remains usable for
diagram editing. Set `VITE_API_URL` before starting Vite to use a different
API URL.

Run studies with F5 (load flow) or F6 (short circuit). Use the palette to add
equipment, drag symbols onto the canvas, and edit selected elements in the
Inspector. Ctrl+Z/Ctrl+Y undo and redo diagram edits.

## Scripts

- `npm run lint` — strict TypeScript check
- `npm test` — Vitest unit tests
- `npm run build` — production build
- `npm run gen:types` — regenerate VoltGrid types from the frozen schema
