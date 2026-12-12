import type { Grid } from "./flow";

export type ScenarioEntry = {
  id: string;
  name?: string;
  file?: string;
  modified_at?: string | null;
  size_bytes?: number;
  grid_id?: string;
  grid_name?: string | null;
  buses?: number;
  loads?: number;
  lines?: number;
  transformers?: number;
  error?: string | null;
};

export type ProjectReport = {
  name: string;
  size_bytes: number;
  modified_at?: string | null;
};

export type ProjectPackPin = {
  id?: string;
  version?: string;
  sha256?: string;
};

export type InstalledPack = {
  id: string;
  path: string;
};

export type ProjectSummary = {
  is_project: boolean;
  path: string;
  name: string;
  created_at?: string | null;
  updated_at?: string | null;
  pack: ProjectPackPin;
  active_scenario: string | null;
  scenarios: ScenarioEntry[];
  reports: ProjectReport[];
  installed_packs: InstalledPack[];
};

export type PackInstallResult = {
  id: string;
  version?: string;
  sha256?: string;
  path?: string;
  status?: string;
  backup?: string | null;
};

export type PackRollbackResult = {
  id: string;
  version?: string;
  sha256?: string;
  path?: string;
  status?: string;
  from_backup?: string;
};

export type PackBackup = {
  pack_id: string;
  version: string;
  path: string;
  name: string;
};

export type GitBranch = {
  name: string;
  current: boolean;
  commit?: string | null;
};

export type GitBranches = {
  current: string;
  branches: GitBranch[];
};

export type DiffValueChange = { old?: unknown; new?: unknown };

export type GridDiffAddedEntry = { list: string; id: string; name?: string | null };
export type GridDiffRemovedEntry = { list: string; id: string; name?: string | null };
export type GridDiffChangedEntry = {
  list: string;
  id: string;
  name?: string | null;
  changes?: Record<string, DiffValueChange>;
  moved?: boolean;
};

export type GridDiff = {
  grid_changes?: Record<string, DiffValueChange>;
  added?: GridDiffAddedEntry[];
  removed?: GridDiffRemovedEntry[];
  changed?: GridDiffChangedEntry[];
  summary?: string;
  has_changes?: boolean;
};

export type GitDiffFile = {
  file: string;
  deleted: boolean;
  diff: GridDiff | null;
};

export type GitDiff = {
  ref: string;
  files: GitDiffFile[];
  new_files: string[];
};

export type ProjectSearchMatch = {
  scenario_id: string | null;
  list: string;
  id: string;
  name?: string | null;
};

export type ProjectSearchResult = {
  query: string;
  matches: ProjectSearchMatch[];
  truncated: boolean;
};

export function projectDirOf(filePath: string | null | undefined): string | null {
  if (!filePath) return null;
  const parts = filePath.split(/[/\\]/).filter(Boolean);
  const index = parts.findIndex((part) => part.toLowerCase().endsWith(".volt"));
  if (index < 0) return null;
  const separator = filePath.includes("\\") ? "\\" : "/";
  const prefix = filePath.startsWith("/") || filePath.startsWith("\\") ? separator : "";
  return prefix + parts.slice(0, index + 1).join(separator);
}

export function scenarioSlug(name: string): string {
  const slug = name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80)
    .replace(/-+$/g, "");
  return slug || "scenario";
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  const payload: unknown = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = (payload as { detail?: unknown } | null)?.detail;
    throw new Error(
      typeof detail === "string" ? detail : detail != null ? JSON.stringify(detail) : `HTTP ${response.status}`,
    );
  }
  return payload as T;
}

function postJson<T>(url: string, body: Record<string, unknown>): Promise<T> {
  return requestJson<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function fetchProjectSummary(base: string, folder: string): Promise<ProjectSummary> {
  return requestJson<ProjectSummary>(`${base}/project/summary?folder=${encodeURIComponent(folder)}`);
}

export function initProject(base: string, folder: string, name?: string, packId?: string): Promise<ProjectSummary> {
  return postJson<ProjectSummary>(`${base}/project/init`, {
    folder,
    ...(name !== undefined ? { name } : {}),
    ...(packId !== undefined ? { pack_id: packId } : {}),
  });
}

export function saveProjectScenario(
  base: string,
  folder: string,
  scenarioId: string,
  grid: Grid,
  name?: string,
): Promise<ScenarioEntry> {
  return postJson<ScenarioEntry>(`${base}/project/scenario/save`, {
    folder,
    scenario_id: scenarioId,
    grid,
    ...(name !== undefined ? { name } : {}),
  });
}

export function loadProjectScenario(base: string, folder: string, scenarioId: string): Promise<Grid> {
  const query = new URLSearchParams({ folder, scenario_id: scenarioId });
  return requestJson<Grid>(`${base}/project/scenario?${query.toString()}`);
}

export function setActiveScenario(base: string, folder: string, scenarioId: string): Promise<ProjectSummary> {
  return postJson<ProjectSummary>(`${base}/project/scenario/active`, { folder, scenario_id: scenarioId });
}

export function deleteProjectScenario(base: string, folder: string, scenarioId: string): Promise<ProjectSummary> {
  return postJson<ProjectSummary>(`${base}/project/scenario/delete`, { folder, scenario_id: scenarioId });
}

export function installPack(
  base: string,
  source: string,
  opts?: { root?: string; force?: boolean },
): Promise<PackInstallResult[]> {
  return postJson<PackInstallResult[]>(`${base}/packs/install`, {
    source,
    ...(opts?.root !== undefined ? { root: opts.root } : {}),
    ...(opts?.force !== undefined ? { force: opts.force } : {}),
  });
}

export function rollbackPack(base: string, packId: string, root?: string): Promise<PackRollbackResult> {
  return postJson<PackRollbackResult>(`${base}/packs/rollback`, {
    pack_id: packId,
    ...(root !== undefined ? { root } : {}),
  });
}

export function listPackBackups(base: string, packId: string, root?: string): Promise<PackBackup[]> {
  const query = new URLSearchParams({ pack_id: packId, ...(root !== undefined ? { root } : {}) });
  return requestJson<PackBackup[]>(`${base}/packs/backups?${query.toString()}`);
}

export function fetchGitBranches(base: string, folder: string): Promise<GitBranches> {
  return requestJson<GitBranches>(`${base}/project/git-branches?folder=${encodeURIComponent(folder)}`);
}

export function createGitBranch(base: string, folder: string, name: string): Promise<GitBranches> {
  return postJson<GitBranches>(`${base}/project/git-branch/create`, { folder, name });
}

export function checkoutGitBranch(
  base: string,
  folder: string,
  branch: string,
  force?: boolean,
): Promise<GitBranches> {
  return postJson<GitBranches>(`${base}/project/git-branch/checkout`, {
    folder,
    branch,
    ...(force !== undefined ? { force } : {}),
  });
}

export function fetchGitDiff(base: string, folder: string, ref = "HEAD"): Promise<GitDiff> {
  const query = new URLSearchParams({ folder, ref });
  return requestJson<GitDiff>(`${base}/project/git-diff?${query.toString()}`);
}

export function searchProject(
  base: string,
  folder: string,
  query: string,
  limit = 50,
): Promise<ProjectSearchResult> {
  const params = new URLSearchParams({ folder, query, limit: String(limit) });
  return requestJson<ProjectSearchResult>(`${base}/project/search?${params.toString()}`);
}
