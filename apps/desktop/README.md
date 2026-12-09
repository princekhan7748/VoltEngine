# VoltEngine Desktop (Tauri v2)

Offline Windows desktop shell for VoltEngine, wrapping the React IDE (`apps/web`) and bundling the Python FastAPI solver (`core/`) as a PyInstaller sidecar process.

## Prerequisites

- **Windows 11** with **Visual Studio Build Tools** (MSVC C++ workload) and **WebView2 Runtime** (preinstalled on Windows 11)
- **Rust** toolchain (`rustc` + `cargo`, tested with `1.100.0` `x86_64-pc-windows-msvc`)
- **Node.js 24 / npm 11** (`apps/web` dependencies installed via `npm install`)
- **Python 3.12** venv at repo root `.venv` with `core[dev]` and `pyinstaller` installed:
  ```powershell
  .\.venv\Scripts\pip install -e core[dev] pyinstaller
  ```

## Scripts

Run from `apps/desktop/`:

1. **Build & smoke-test the Python sidecar** (required before `npm run build`, not needed for `npm run dev`):
   ```powershell
   npm run sidecar
   ```
   Builds `apps/desktop/sidecar/entry.py` into a single-file binary at `src-tauri/binaries/voltengine-api-x86_64-pc-windows-msvc.exe` and runs an automated `/health` + `/studies/load-flow` smoke test on port `8799`.

2. **Run in development mode** (`tauri dev`):
   ```powershell
   npm run dev
   ```
   Starts Vite (`apps/web`) on `http://localhost:5173` and launches `.venv\Scripts\python.exe -m voltengine.api.app` directly on a random localhost port (`VOLTENGINE_PORT`) with `VOLTENGINE_STANDARDS=<repo>\standards`.

3. **Build the release app & Windows NSIS installer**:
   ```powershell
   npm run build
   ```
   Builds `apps/web`, compiles the Tauri release binary (`src-tauri/target/release/voltengine.exe`), bundles the sidecar and read-only `standards/` packs, and produces the NSIS installer under:
   `apps/desktop/src-tauri/target/release/bundle/nsis/VoltEngine_0.1.0_x64-setup.exe`

## Troubleshooting

- **Missing sidecar binary during `npm run build`:** Run `npm run sidecar` first so `src-tauri/binaries/voltengine-api-x86_64-pc-windows-msvc.exe` exists.
- **Port conflicts in dev:** `tauri dev` uses Vite port `5173`; ensure no previous Vite server is bound to `5173`. The Python sidecar itself binds an ephemeral `127.0.0.1:0` port picked at startup.
- **Slow first study / startup:** The PyInstaller `--onefile` sidecar unpacks NumPy/SciPy/pandapower to `%TEMP%` on launch (several seconds on first run); the status pill displays `Starting solver…` until `/health` responds with `Solver ready`.
- **Logs:** Sidecar stdout/stderr and Tauri lifecycle events are written to the OS Tauri log directory (`%LOCALAPPDATA%\org.voltengine.app\logs`).
