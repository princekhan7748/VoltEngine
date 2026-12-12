import { describe, expect, it } from "vitest";
import { FALLBACK_PACKS, gitStatusLine, mergePackInfos, projectFolderOf } from "./packs";

describe("pack list merging", () => {
  it("falls back to the built-in packs when the solver is offline", () => {
    expect(mergePackInfos(null)).toEqual(FALLBACK_PACKS);
    expect(mergePackInfos([])).toEqual(FALLBACK_PACKS);
    expect(mergePackInfos(undefined)).toEqual(FALLBACK_PACKS);
  });

  it("uses API packs with title, sha and currencies when available", () => {
    const merged = mergePackInfos([
      {
        id: "pack-iec-global",
        name: "IEC Global",
        version: "1.1.0",
        frequency_hz: 50,
        sha256: "abc123",
        currencies: ["EUR", "USD"],
      },
      { id: "pack-custom", version: "0.2.0" },
    ]);
    expect(merged[0]).toEqual({
      id: "pack-iec-global",
      title: "IEC Global (50 Hz)",
      version: "1.1.0",
      frequency_hz: 50,
      sha256: "abc123",
      currencies: ["EUR", "USD"],
    });
    expect(merged[1].title).toBe("pack-custom");
  });

  it("does not duplicate the frequency when the manifest name already carries it", () => {
    const merged = mergePackInfos([
      {
        id: "pack-iec-global",
        name: "IEC Global Baseline (50 Hz)",
        version: "1.1.0",
        frequency_hz: 50,
      },
    ]);
    expect(merged[0].title).toBe("IEC Global Baseline (50 Hz)");
  });
});

describe("projectFolderOf", () => {
  it("extracts the folder from Windows and POSIX paths", () => {
    expect(projectFolderOf("C:\\projects\\demo\\grid.volt.json")).toBe("C:\\projects\\demo");
    expect(projectFolderOf("/home/user/demo/grid.volt.json")).toBe("/home/user/demo");
  });

  it("returns null without a file path", () => {
    expect(projectFolderOf(null)).toBeNull();
    expect(projectFolderOf(undefined)).toBeNull();
    expect(projectFolderOf("grid.volt.json")).toBeNull();
  });
});

describe("gitStatusLine", () => {
  it("renders repo, clean and dirty states", () => {
    expect(gitStatusLine(null)).toBe("Git: not checked");
    expect(gitStatusLine({ is_repo: false })).toBe("Git: not initialised");
    expect(
      gitStatusLine({ is_repo: true, branch: "main", commit_count: 1, dirty_files: [] }),
    ).toBe("Git: main · 1 commit · 0 changed");
    expect(
      gitStatusLine({ is_repo: true, branch: "main", commit_count: 3, dirty_files: ["a", "b"] }),
    ).toBe("Git: main · 3 commits · 2 changed");
  });
});
