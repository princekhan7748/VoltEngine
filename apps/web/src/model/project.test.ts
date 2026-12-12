import { afterEach, describe, expect, it, vi } from "vitest";
import type { Grid } from "./flow";
import {
  checkoutGitBranch,
  createGitBranch,
  deleteProjectScenario,
  fetchGitBranches,
  fetchGitDiff,
  fetchProjectSummary,
  initProject,
  installPack,
  listPackBackups,
  loadProjectScenario,
  projectDirOf,
  rollbackPack,
  saveProjectScenario,
  scenarioSlug,
  searchProject,
  setActiveScenario,
} from "./project";

const BASE = "http://api.test";
const FOLDER = "C:\\jobs\\plant.volt";

type FetchCall = { url: string; init?: RequestInit };

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function stubFetch(response: () => Response): FetchCall[] {
  const calls: FetchCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url: String(url), init });
      return response();
    }),
  );
  return calls;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("projectDirOf", () => {
  it("returns the path up to the first .volt segment (Windows)", () => {
    expect(projectDirOf("C:\\jobs\\plant.volt\\scenarios\\main.volt.json")).toBe("C:\\jobs\\plant.volt");
  });

  it("returns the path up to the first .volt segment (POSIX)", () => {
    expect(projectDirOf("/home/u/plant.volt/scenarios/x.json")).toBe("/home/u/plant.volt");
  });

  it("handles relative paths and forward slashes on Windows-style paths", () => {
    expect(projectDirOf("plant.volt/scenarios/x.json")).toBe("plant.volt");
    expect(projectDirOf("C:/jobs/plant.volt/scenarios/main.volt.json")).toBe("C:/jobs/plant.volt");
  });

  it("matches .volt case-insensitively but preserves the original casing", () => {
    expect(projectDirOf("C:\\Jobs\\PLANT.VOLT\\scenarios\\x.json")).toBe("C:\\Jobs\\PLANT.VOLT");
  });

  it("stops at the first .volt segment", () => {
    expect(projectDirOf("C:\\a.volt\\b.volt\\scenarios\\x.json")).toBe("C:\\a.volt");
  });

  it("returns null when no segment ends with .volt", () => {
    expect(projectDirOf("C:\\a\\b.volt.json")).toBeNull();
    expect(projectDirOf("C:\\jobs\\plain\\main.volt.json")).toBeNull();
    expect(projectDirOf("C:\\jobs\\volt\\main.json")).toBeNull();
  });

  it("returns null without a file path", () => {
    expect(projectDirOf(null)).toBeNull();
    expect(projectDirOf(undefined)).toBeNull();
    expect(projectDirOf("")).toBeNull();
  });
});

describe("scenarioSlug", () => {
  it("lowercases and replaces runs of non-alphanumerics with a single dash", () => {
    expect(scenarioSlug("Main Scenario")).toBe("main-scenario");
    expect(scenarioSlug("N-1 contingency (peak!)")).toBe("n-1-contingency-peak");
    expect(scenarioSlug("  --Weird__Name-- ")).toBe("weird-name");
  });

  it("falls back to 'scenario' when nothing usable remains", () => {
    expect(scenarioSlug("")).toBe("scenario");
    expect(scenarioSlug("!!!")).toBe("scenario");
    expect(scenarioSlug("   ")).toBe("scenario");
  });

  it("treats non-ASCII letters as separators", () => {
    expect(scenarioSlug("Café_Müd")).toBe("caf-m-d");
  });
});

describe("project fetch wrappers", () => {
  it("fetchProjectSummary GETs the summary for the folder", async () => {
    const summary = { is_project: true, path: FOLDER, name: "plant" };
    const calls = stubFetch(() => jsonResponse(summary));
    await expect(fetchProjectSummary(BASE, FOLDER)).resolves.toEqual(summary);
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe(`${BASE}/project/summary?folder=${encodeURIComponent(FOLDER)}`);
    expect(calls[0].init?.method).toBeUndefined();
  });

  it("initProject POSTs folder, name and pack_id", async () => {
    const calls = stubFetch(() => jsonResponse({ is_project: true }));
    await initProject(BASE, FOLDER, "Plant 1", "pack-iec-global");
    expect(calls[0].url).toBe(`${BASE}/project/init`);
    expect(calls[0].init?.method).toBe("POST");
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({
      folder: FOLDER,
      name: "Plant 1",
      pack_id: "pack-iec-global",
    });
  });

  it("initProject omits name and pack_id when not given", async () => {
    const calls = stubFetch(() => jsonResponse({ is_project: true }));
    await initProject(BASE, FOLDER);
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ folder: FOLDER });
  });

  it("saveProjectScenario POSTs folder, scenario_id, grid and name", async () => {
    const grid = { id: "main-grid", buses: [] } as unknown as Grid;
    const calls = stubFetch(() => jsonResponse({ id: "peak", name: "Peak" }));
    await expect(saveProjectScenario(BASE, FOLDER, "peak", grid, "Peak")).resolves.toEqual({ id: "peak", name: "Peak" });
    expect(calls[0].url).toBe(`${BASE}/project/scenario/save`);
    expect(calls[0].init?.method).toBe("POST");
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({
      folder: FOLDER,
      scenario_id: "peak",
      grid: { id: "main-grid", buses: [] },
      name: "Peak",
    });
  });

  it("loadProjectScenario GETs the scenario grid", async () => {
    const grid = { id: "main-grid", buses: [] };
    const calls = stubFetch(() => jsonResponse(grid));
    await expect(loadProjectScenario(BASE, FOLDER, "main")).resolves.toEqual(grid);
    expect(calls[0].url).toBe(`${BASE}/project/scenario?folder=${encodeURIComponent(FOLDER)}&scenario_id=main`);
    expect(calls[0].init?.method).toBeUndefined();
  });

  it("setActiveScenario and deleteProjectScenario POST folder and scenario_id", async () => {
    const calls = stubFetch(() => jsonResponse({ is_project: true }));
    await setActiveScenario(BASE, FOLDER, "peak");
    await deleteProjectScenario(BASE, FOLDER, "peak");
    expect(calls[0].url).toBe(`${BASE}/project/scenario/active`);
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ folder: FOLDER, scenario_id: "peak" });
    expect(calls[1].url).toBe(`${BASE}/project/scenario/delete`);
    expect(JSON.parse(String(calls[1].init?.body))).toEqual({ folder: FOLDER, scenario_id: "peak" });
  });

  it("installPack POSTs source with optional root and force", async () => {
    const calls = stubFetch(() => jsonResponse([{ id: "pack-x", status: "installed" }]));
    await expect(installPack(BASE, "C:\\packs\\pack-x.zip", { root: FOLDER, force: true })).resolves.toEqual([
      { id: "pack-x", status: "installed" },
    ]);
    expect(calls[0].url).toBe(`${BASE}/packs/install`);
    expect(calls[0].init?.method).toBe("POST");
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({
      source: "C:\\packs\\pack-x.zip",
      root: FOLDER,
      force: true,
    });

    await installPack(BASE, "C:\\packs\\pack-x");
    expect(JSON.parse(String(calls[1].init?.body))).toEqual({ source: "C:\\packs\\pack-x" });
  });

  it("rollbackPack POSTs pack_id and root", async () => {
    const calls = stubFetch(() => jsonResponse({ id: "pack-x", version: "1.0.0", status: "rolled_back" }));
    await expect(rollbackPack(BASE, "pack-x", FOLDER)).resolves.toEqual({
      id: "pack-x",
      version: "1.0.0",
      status: "rolled_back",
    });
    expect(calls[0].url).toBe(`${BASE}/packs/rollback`);
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ pack_id: "pack-x", root: FOLDER });
  });

  it("listPackBackups GETs backups for the pack", async () => {
    const calls = stubFetch(() => jsonResponse([]));
    await expect(listPackBackups(BASE, "pack-x", FOLDER)).resolves.toEqual([]);
    expect(calls[0].url).toBe(
      `${BASE}/packs/backups?pack_id=pack-x&root=${encodeURIComponent(FOLDER)}`,
    );
  });

  it("throws Error(detail) on HTTP errors", async () => {
    stubFetch(() => jsonResponse({ detail: "Pack source does not exist: C:\\nope" }, 400));
    await expect(installPack(BASE, "C:\\nope")).rejects.toThrow("Pack source does not exist: C:\\nope");
  });

  it("falls back to the HTTP status when the error has no detail", async () => {
    stubFetch(() => jsonResponse({}, 404));
    await expect(fetchProjectSummary(BASE, FOLDER)).rejects.toThrow("HTTP 404");
  });

  it("fetchGitBranches GETs branches for the folder", async () => {
    const payload = { current: "main", branches: [{ name: "main", current: true, commit: "abc" }] };
    const calls = stubFetch(() => jsonResponse(payload));
    await expect(fetchGitBranches(BASE, FOLDER)).resolves.toEqual(payload);
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe(`${BASE}/project/git-branches?folder=${encodeURIComponent(FOLDER)}`);
    expect(calls[0].init?.method).toBeUndefined();
  });

  it("createGitBranch POSTs folder and name", async () => {
    const calls = stubFetch(() => jsonResponse({ current: "main", branches: [] }));
    await createGitBranch(BASE, FOLDER, "feature/x");
    expect(calls[0].url).toBe(`${BASE}/project/git-branch/create`);
    expect(calls[0].init?.method).toBe("POST");
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ folder: FOLDER, name: "feature/x" });
  });

  it("checkoutGitBranch POSTs folder and branch, omitting force when not given", async () => {
    const calls = stubFetch(() => jsonResponse({ current: "feature/x", branches: [] }));
    await checkoutGitBranch(BASE, FOLDER, "feature/x");
    expect(calls[0].url).toBe(`${BASE}/project/git-branch/checkout`);
    expect(calls[0].init?.method).toBe("POST");
    expect(JSON.parse(String(calls[0].init?.body))).toEqual({ folder: FOLDER, branch: "feature/x" });

    await checkoutGitBranch(BASE, FOLDER, "main", true);
    expect(JSON.parse(String(calls[1].init?.body))).toEqual({ folder: FOLDER, branch: "main", force: true });
  });

  it("checkoutGitBranch surfaces the uncommitted-changes detail on HTTP errors", async () => {
    stubFetch(() => jsonResponse({ detail: "Working tree has uncommitted changes" }, 400));
    await expect(checkoutGitBranch(BASE, FOLDER, "other")).rejects.toThrow("Working tree has uncommitted changes");
  });

  it("fetchGitDiff GETs the diff with ref defaulting to HEAD", async () => {
    const payload = { ref: "HEAD", files: [], new_files: ["new.json"] };
    const calls = stubFetch(() => jsonResponse(payload));
    await expect(fetchGitDiff(BASE, FOLDER)).resolves.toEqual(payload);
    expect(calls[0].url).toBe(`${BASE}/project/git-diff?folder=${encodeURIComponent(FOLDER)}&ref=HEAD`);
    expect(calls[0].init?.method).toBeUndefined();

    await fetchGitDiff(BASE, FOLDER, "main");
    expect(calls[1].url).toBe(`${BASE}/project/git-diff?folder=${encodeURIComponent(FOLDER)}&ref=main`);
  });

  it("searchProject GETs matches with query and default limit 50", async () => {
    const payload = { query: "bus", matches: [{ scenario_id: "main", list: "buses", id: "bus-1", name: "Bus 1" }], truncated: false };
    const calls = stubFetch(() => jsonResponse(payload));
    await expect(searchProject(BASE, FOLDER, "bus")).resolves.toEqual(payload);
    expect(calls[0].url).toBe(`${BASE}/project/search?folder=${encodeURIComponent(FOLDER)}&query=bus&limit=50`);
    expect(calls[0].init?.method).toBeUndefined();

    await searchProject(BASE, FOLDER, "a b", 10);
    expect(calls[1].url).toBe(`${BASE}/project/search?folder=${encodeURIComponent(FOLDER)}&query=a+b&limit=10`);
  });

  it("searchProject throws Error(detail) on HTTP errors", async () => {
    stubFetch(() => jsonResponse({ detail: "Folder does not exist" }, 400));
    await expect(searchProject(BASE, FOLDER, "bus")).rejects.toThrow("Folder does not exist");
  });
});
