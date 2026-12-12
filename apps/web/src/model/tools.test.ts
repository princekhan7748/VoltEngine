import { describe, expect, it } from "vitest";
import { MCP_TOOLS } from "./tools";

describe("MCP_TOOLS catalogue", () => {
  it("mirrors the core volt-mcp tool names in order", () => {
    expect(MCP_TOOLS.map((tool) => tool.name)).toEqual([
      "list_packs",
      "run_load_flow",
      "run_short_circuit",
      "generate_bom",
      "export_compliance_report",
      "check_model",
      "run_contingency",
      "run_time_series",
      "run_opf",
      "pv_curve",
      "qv_curve",
      "run_dynamics",
      "harmonic_scan",
      "motor_starting",
      "arc_flash",
      "breaker_duty",
      "size_cables",
    ]);
  });

  it("has unique names and descriptions", () => {
    expect(new Set(MCP_TOOLS.map((tool) => tool.name)).size).toBe(MCP_TOOLS.length);
    for (const tool of MCP_TOOLS) expect(tool.description.length).toBeGreaterThan(10);
  });
});
