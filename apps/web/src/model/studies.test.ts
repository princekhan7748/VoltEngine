import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import type { Grid } from "./flow";
import {
  buildStudyRequest,
  extractTable,
  STUDY_ACTIONS,
  summarizeAnalysis,
} from "./studies";

const grid = JSON.parse(
  readFileSync(fileURLToPath(new URL("../../../../examples/factory_substation.volt.json", import.meta.url)), "utf8"),
) as Grid;
const opts = { fault: "1ph" as const, faultCase: "min" as const, targetBusId: "bus-mcc", motorKva: 250 };

describe("buildStudyRequest", () => {
  it("targets the Batch 1/2 endpoints with grid+pack bodies", () => {
    expect(buildStudyRequest("check_model", grid, "pack-iec-global", opts).endpoint).toBe("/checks/model");
    const contingency = buildStudyRequest("run_contingency", grid, "pack-iec-global", opts);
    expect(contingency.endpoint).toBe("/studies/contingency");
    expect(contingency.body.pack_id).toBe("pack-iec-global");
  });

  it("propagates fault and case into duty/motor payloads", () => {
    const duty = buildStudyRequest("breaker_duty", grid, "pack-iec-global", opts);
    expect(duty.endpoint).toBe("/report/duty");
    expect(duty.body).toMatchObject({ fault: "1ph", case: "min" });
    const motor = buildStudyRequest("motor_starting", grid, "pack-iec-global", opts);
    expect(motor.body).toMatchObject({ bus_id: "bus-mcc", motor_kva: 250, fault: "1ph", case: "min" });
  });

  it("builds time-series snapshots and harmonic injections", () => {
    const ts = buildStudyRequest("run_time_series", grid, "pack-iec-global", opts);
    expect(ts.body.snapshots).toEqual([
      { label: "Base ×1.0", load_scale: 1.0 },
      { label: "Peak ×1.5", load_scale: 1.5 },
      { label: "Stress ×2.0", load_scale: 2.0 },
    ]);
    const harmonics = buildStudyRequest("harmonic_scan", grid, "pack-iec-global", opts);
    expect(harmonics.body.injections).toEqual({ "bus-mcc": { "5": 50, "7": 30 } });
  });

  it("covers every advertised action exactly once", () => {
    const ids = STUDY_ACTIONS.map((a) => a.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toContain("arc_flash");
    expect(ids).toContain("scale_loads");
  });
});

describe("summarizeAnalysis / extractTable", () => {
  it("summarises model-check violations", () => {
    const lines = summarizeAnalysis("check_model", {
      violations: [{ severity: "critical", element: "load-mcc", message: "Overloaded" }],
    });
    expect(lines[0]).toContain("1 violation");
    expect(lines[1]).toContain("load-mcc");
  });

  it("summarises duty rows and extracts them as a table", () => {
    const payload = {
      solver: "pandapower",
      rows: [{ switch_id: "cb-mcc", ikss_ka: 27.0, ok: true }],
    };
    expect(summarizeAnalysis("breaker_duty", payload)[0]).toContain("1 switch");
    const table = extractTable(payload);
    expect(table?.columns).toEqual(["switch_id", "ikss_ka", "ok"]);
    expect(table?.rows[0].switch_id).toBe("cb-mcc");
  });

  it("extracts bus-map payloads (harmonics) as id rows", () => {
    const table = extractTable({ buses: { "bus-mcc": { thd_voltage_percent: 2.5 } } });
    expect(table?.rows).toEqual([{ id: "bus-mcc", thd_voltage_percent: 2.5 }]);
  });

  it("returns no table for scalar payloads", () => {
    expect(extractTable({ optimal: true })).toBeNull();
  });
});
