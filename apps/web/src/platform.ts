import type { Grid } from "./model/flow";

export type OpenGridResult = {
  grid: Grid;
  filePath: string | null;
  fileName: string;
};

export type SaveGridResult = {
  filePath: string | null;
  fileName: string;
};

export type SidecarTerminatedPayload = {
  code: number | null;
  signal: number | null;
  message: string;
};

export function isTauri(): boolean {
  return (
    typeof window !== "undefined" &&
    "__TAURI_INTERNALS__" in window &&
    Boolean((window as unknown as Record<string, unknown>).__TAURI_INTERNALS__)
  );
}

export async function getApiBase(): Promise<string> {
  if (isTauri()) {
    const { invoke } = await import("@tauri-apps/api/core");
    return await invoke<string>("api_base_url");
  }
  return import.meta.env.VITE_API_URL || "http://127.0.0.1:8765";
}

export function fileBaseName(filePath: string): string {
  const parts = filePath.split(/[/\\]/).filter(Boolean);
  return parts[parts.length - 1] || filePath;
}

export function formatWindowTitle(
  fileName: string | null,
  gridId: string | undefined,
  dirty: boolean,
): string {
  const label = fileName || `${gridId || "untitled"}.volt.json`;
  return `${label}${dirty ? "*" : ""} — VoltEngine`;
}

export function parseVoltGridText(text: string): Grid {
  const parsed = JSON.parse(text) as Grid;
  if (!parsed || typeof parsed.id !== "string" || !Array.isArray(parsed.buses)) {
    throw new Error("Not a VoltGrid file: expected an id and buses array.");
  }
  return parsed;
}

export async function openGridFile(browserFile?: File): Promise<OpenGridResult | null> {
  if (isTauri() && !browserFile) {
    const { open } = await import("@tauri-apps/plugin-dialog");
    const selected = await open({
      multiple: false,
      directory: false,
      filters: [{ name: "VoltGrid", extensions: ["volt.json", "json"] }],
    });
    if (!selected || Array.isArray(selected)) return null;
    const { readTextFile } = await import("@tauri-apps/plugin-fs");
    const content = await readTextFile(selected);
    return {
      grid: parseVoltGridText(content),
      filePath: selected,
      fileName: fileBaseName(selected),
    };
  }

  if (browserFile) {
    const content = await browserFile.text();
    return {
      grid: parseVoltGridText(content),
      filePath: null,
      fileName: browserFile.name,
    };
  }

  return await new Promise<OpenGridResult | null>((resolve, reject) => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".volt.json,.json";
    let settled = false;

    const cleanup = () => {
      window.removeEventListener("focus", onFocus);
      input.remove();
    };

    const onFocus = () => {
      window.setTimeout(() => {
        if (!settled) {
          settled = true;
          cleanup();
          resolve(null);
        }
      }, 300);
    };

    input.addEventListener("change", async () => {
      settled = true;
      const file = input.files?.[0];
      cleanup();
      if (!file) {
        resolve(null);
        return;
      }
      try {
        const content = await file.text();
        resolve({
          grid: parseVoltGridText(content),
          filePath: null,
          fileName: file.name,
        });
      } catch (error) {
        reject(error);
      }
    });

    window.addEventListener("focus", onFocus, { once: true });
    input.click();
  });
}

export async function saveGridFile(
  grid: Grid,
  path?: string | null,
): Promise<SaveGridResult | null> {
  const serialized = JSON.stringify(grid, null, 2);

  if (isTauri()) {
    let targetPath = path ?? null;
    if (!targetPath) {
      const { save } = await import("@tauri-apps/plugin-dialog");
      const chosen = await save({
        defaultPath: `${grid.id || "voltgrid"}.volt.json`,
        filters: [{ name: "VoltGrid", extensions: ["volt.json", "json"] }],
      });
      if (!chosen) return null;
      targetPath = chosen;
    }
    const { writeTextFile } = await import("@tauri-apps/plugin-fs");
    await writeTextFile(targetPath, serialized);
    return {
      filePath: targetPath,
      fileName: fileBaseName(targetPath),
    };
  }

  const fileName = path ? fileBaseName(path) : `${grid.id || "voltgrid"}.volt.json`;
  const blob = new Blob([serialized], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  URL.revokeObjectURL(url);
  return { filePath: null, fileName };
}

export async function setWindowTitle(title: string): Promise<void> {
  if (typeof document !== "undefined") {
    document.title = title;
  }
  if (isTauri()) {
    const { getCurrentWindow } = await import("@tauri-apps/api/window");
    await getCurrentWindow().setTitle(title);
  }
}

export async function getSidecarError(): Promise<string | null> {
  if (!isTauri()) return null;
  const { invoke } = await import("@tauri-apps/api/core");
  return await invoke<string | null>("sidecar_error");
}

export async function onSidecarTerminated(
  handler: (payload: SidecarTerminatedPayload) => void,
): Promise<() => void> {
  if (!isTauri()) return () => {};
  const { listen } = await import("@tauri-apps/api/event");
  return await listen<SidecarTerminatedPayload>("sidecar-terminated", (event) => {
    handler(event.payload);
  });
}

/**
 * Frameless-window controls for the custom title bar. All are no-ops outside
 * Tauri (browser dev/preview keeps native browser chrome and hides the buttons).
 */
export async function windowMinimize(): Promise<void> {
  if (!isTauri()) return;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  await getCurrentWindow().minimize();
}

export async function windowToggleMaximize(): Promise<void> {
  if (!isTauri()) return;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  await getCurrentWindow().toggleMaximize();
}

export async function windowClose(): Promise<void> {
  if (!isTauri()) return;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  await getCurrentWindow().close();
}

export async function onWindowMaximized(
  handler: (maximized: boolean) => void,
): Promise<() => void> {
  if (!isTauri()) return () => {};
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  const win = getCurrentWindow();
  handler(await win.isMaximized());
  return await win.onResized(async () => {
    handler(await win.isMaximized());
  });
}
