import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

const webDir = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(webDir, "../..");

/**
 * E2E release gate (remaining_task.md H4): drives the real built web app
 * against the real solver API. Run with `npm run test:e2e` in apps/web.
 * The API and a production preview are started automatically.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:4173",
    viewport: { width: 1600, height: 950 },
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: `"${resolve(repoRoot, ".venv/Scripts/python.exe")}" -m voltengine.api.app`,
      cwd: repoRoot,
      url: "http://127.0.0.1:8765/health",
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        VOLTENGINE_PORT: "8765",
        VOLTENGINE_STANDARDS: "standards",
      },
    },
    {
      command: "npm run build && npm run preview -- --port 4173 --strictPort",
      cwd: webDir,
      url: "http://localhost:4173",
      timeout: 180_000,
      reuseExistingServer: false,
    },
  ],
});
