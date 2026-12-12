/** Standards Pack metadata shown by the pack switcher/manager.

 * The list normally comes from the solver API (`GET /packs`); when the
 * solver is offline the built-in fallback below keeps the dropdown and
 * manager usable with the three shipped packs.
 */

export type PackInfo = {
  id: string;
  title: string;
  version?: string;
  frequency_hz?: number;
  sha256?: string;
  currencies?: string[];
};

export const FALLBACK_PACKS: PackInfo[] = [
  { id: "pack-iec-global", title: "IEC Global (50 Hz)", version: "1.0.0", frequency_hz: 50 },
  { id: "pack-ansi-us", title: "ANSI US (60 Hz)", version: "1.0.0", frequency_hz: 60 },
  { id: "pack-bd-bnbc", title: "Bangladesh BNBC (50 Hz)", version: "1.0.0", frequency_hz: 50 },
];

type ApiPack = {
  id: string;
  name?: string;
  version?: string;
  frequency_hz?: number;
  sha256?: string;
  currencies?: string[];
};

/** Merge the API pack list with the offline fallback. */
export function mergePackInfos(fetched: ApiPack[] | null | undefined): PackInfo[] {
  if (!fetched?.length) return FALLBACK_PACKS;
  return fetched.map((pack) => {
    // Several manifest names already carry their frequency, e.g.
    // "IEC Global Baseline (50 Hz)" — only append it when missing, otherwise
    // the UI ends up showing "(50 Hz) (50 Hz)".
    const nameHasFrequency = pack.name ? /\(\d+\s*Hz\)\s*$/.test(pack.name) : false;
    return {
      id: pack.id,
      title: pack.name
        ? `${pack.name}${pack.frequency_hz && !nameHasFrequency ? ` (${pack.frequency_hz} Hz)` : ""}`
        : pack.id,
      version: pack.version,
      frequency_hz: pack.frequency_hz,
      sha256: pack.sha256,
      currencies: pack.currencies,
    };
  });
}

/** Folder containing a project file path, or null when unknown (browser mode). */
export function projectFolderOf(filePath: string | null | undefined): string | null {
  if (!filePath) return null;
  const parts = filePath.split(/[/\\]/).filter(Boolean);
  if (parts.length < 2) return null;
  const separator = filePath.includes("\\") ? "\\" : "/";
  const prefix = filePath.startsWith("/") || filePath.startsWith("\\") ? separator : "";
  return prefix + parts.slice(0, -1).join(separator);
}

/** Short human status line for a Git repo status payload (or absence). */
export function gitStatusLine(
  status: { is_repo?: boolean; branch?: string; commit_count?: number; dirty_files?: string[] } | null,
): string {
  if (!status) return "Git: not checked";
  if (!status.is_repo) return "Git: not initialised";
  const commits = status.commit_count ?? 0;
  const dirty = status.dirty_files?.length ?? 0;
  return `Git: ${status.branch || "repo"} · ${commits} commit${commits === 1 ? "" : "s"} · ${dirty} changed`;
}
