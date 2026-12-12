import { describe, expect, it } from "vitest";
import { applyCableProposal, type CableCandidate } from "./cable";
import type { Grid } from "./flow";
import { summarizeAnalysis } from "./studies";

const proposed: CableCandidate = {
  catalog_ref: "cbl-cu-240",
  size_mm2: 240,
  conductor: "CU",
  insulation: "XLPE",
  rated_kv: 1.0,
  r_ohm_per_km: 0.0981,
  x_ohm_per_km: 0.08,
  c_nf_per_km: 416.8,
  max_i_ka: 0.415,
};

const grid: Grid = {
  id: "g1",
  buses: [{ id: "b1", vn_kv: 0.4 }],
  lines: [
    {
      id: "l1",
      from_bus: "b1",
      to_bus: "b1",
      length_km: 0.1,
      r_ohm_per_km: 0.193,
      x_ohm_per_km: 0.08,
      max_i_ka: 0.23,
      catalog_ref: "cbl-cu-95",
    },
  ],
};

describe("applyCableProposal", () => {
  it("replaces line parameters with the proposal and leaves the input untouched", () => {
    const next = applyCableProposal(grid, "l1", proposed);
    const line = next.lines![0];
    expect(line.catalog_ref).toBe("cbl-cu-240");
    expect(line.r_ohm_per_km).toBe(0.0981);
    expect(line.max_i_ka).toBe(0.415);
    expect(grid.lines![0].catalog_ref).toBe("cbl-cu-95");
  });
});

describe("summarizeAnalysis cable_sizing", () => {
  it("names undersized lines and their proposals", () => {
    const lines = summarizeAnalysis("cable_sizing", {
      rows: [
        {
          line_id: "l1",
          status: "undersized",
          current_cable: { size_mm2: 95 },
          proposed_cable: { size_mm2: 240, catalog_ref: "cbl-cu-240" },
          reasons: ["Ampacity 460 A < load 800 A."],
        },
      ],
      undersized_count: 1,
      max_drop_percent: 2.5,
      clearing_s: 1.0,
    });
    expect(lines[0]).toContain("1 line(s) checked");
    expect(lines[1]).toContain("1 undersized");
    expect(lines[2]).toContain("l1");
    expect(lines[2]).toContain("240 mm²");
  });
});
