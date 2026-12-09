import { afterEach, describe, expect, it, vi } from "vitest";
import {
  fileBaseName,
  formatWindowTitle,
  getApiBase,
  isTauri,
  openGridFile,
  parseVoltGridText,
  saveGridFile,
} from "./platform";
import type { Grid } from "./model/flow";

const sampleGrid: Grid = {
  schema_version: "1.0",
  id: "demo-grid",
  name: "Demo Grid",
  frequency_hz: 50,
  buses: [{ id: "bus-1", name: "Bus 1", vn_kv: 11 }],
};

describe("platform browser fallbacks", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("reports non-Tauri in Node/browser without __TAURI_INTERNALS__", () => {
    expect(isTauri()).toBe(false);
    vi.stubGlobal("window", {});
    expect(isTauri()).toBe(false);
    vi.stubGlobal("window", { __TAURI_INTERNALS__: {} });
    expect(isTauri()).toBe(true);
  });

  it("returns default or VITE_API_URL in browser mode", async () => {
    expect(await getApiBase()).toBe("http://127.0.0.1:8765");
    vi.stubEnv("VITE_API_URL", "http://127.0.0.1:9999");
    expect(await getApiBase()).toBe("http://127.0.0.1:9999");
  });

  it("opens and validates a browser File object", async () => {
    const fakeFile = {
      name: "substation.volt.json",
      text: async () => JSON.stringify(sampleGrid),
    } as unknown as File;

    const opened = await openGridFile(fakeFile);
    expect(opened).toEqual({
      grid: sampleGrid,
      filePath: null,
      fileName: "substation.volt.json",
    });

    expect(() => parseVoltGridText('{"id":"broken"}')).toThrow(/Not a VoltGrid file/);
  });

  it("downloads a .volt.json blob in browser mode", async () => {
    const click = vi.fn();
    const fakeLink = { href: "", download: "", click };
    vi.stubGlobal("document", { createElement: vi.fn(() => fakeLink) });
    const createObjectURL = vi.fn(() => "blob:voltengine-test");
    const revokeObjectURL = vi.fn();
    vi.stubGlobal("URL", { createObjectURL, revokeObjectURL });

    const saved = await saveGridFile(sampleGrid);

    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(fakeLink.download).toBe("demo-grid.volt.json");
    expect(click).toHaveBeenCalledTimes(1);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:voltengine-test");
    expect(saved).toEqual({ filePath: null, fileName: "demo-grid.volt.json" });
  });

  it("formats window titles and basenames cleanly", () => {
    expect(fileBaseName("C:\\grids\\plant\\main.volt.json")).toBe("main.volt.json");
    expect(fileBaseName("/tmp/site.volt.json")).toBe("site.volt.json");
    expect(formatWindowTitle("main.volt.json", "demo", false)).toBe("main.volt.json — VoltEngine");
    expect(formatWindowTitle("main.volt.json", "demo", true)).toBe("main.volt.json* — VoltEngine");
    expect(formatWindowTitle(null, "demo", true)).toBe("demo.volt.json* — VoltEngine");
  });
});
