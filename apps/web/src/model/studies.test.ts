import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import type { Grid } from "./flow";
import {
  buildLineConstantsPayload,
  buildStudyRequest,
  extractTable,
  LINE_CONSTANT_PRESETS,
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

  it("builds DC load flow and sensitivity requests with grid-only bodies", () => {
    const dc = buildStudyRequest("dc_load_flow", grid, "pack-iec-global", opts);
    expect(dc.endpoint).toBe("/studies/dc-load-flow");
    expect(dc.body).toEqual({ grid });
    const flow = buildStudyRequest("flow_sensitivities", grid, "pack-iec-global", opts);
    expect(flow.endpoint).toBe("/studies/sensitivities/flow");
    expect(flow.body).toEqual({ grid });
    const voltage = buildStudyRequest("voltage_sensitivities", grid, "pack-iec-global", opts);
    expect(voltage.endpoint).toBe("/studies/sensitivities/voltage");
    expect(voltage.body).toEqual({ grid });
    expect(voltage.body.bus_ids).toBeUndefined();
  });

  it("covers every advertised action exactly once", () => {
    const ids = STUDY_ACTIONS.map((a) => a.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(ids).toContain("arc_flash");
    expect(ids).toContain("dc_load_flow");
    expect(ids).toContain("flow_sensitivities");
    expect(ids).toContain("voltage_sensitivities");
    expect(ids).toContain("scale_loads");
    expect(ids).toContain("line_constants");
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

  it("summarises DC load flow and sensitivity payloads", () => {
    const dc = summarizeAnalysis("dc_load_flow", {
      study: "dc_load_flow",
      slack_bus: "bus-11kv",
      branch_flows: [
        { id: "cbl-mcc", kind: "line", from_bus: "bus-04kv", to_bus: "bus-mcc", flow_mw: 1.2 },
        { id: "tr-1", kind: "transformer", from_bus: "bus-11kv", to_bus: "bus-04kv", flow_mw: 3.4 },
      ],
      notes: [],
    });
    expect(dc[0]).toBe("DC load flow converged · slack bus-11kv · 2 branches");
    const dcTable = extractTable({
      branch_flows: [{ id: "cbl-mcc", kind: "line", from_bus: "bus-04kv", to_bus: "bus-mcc", flow_mw: 1.2 }],
    });
    expect(dcTable?.rows[0].id).toBe("cbl-mcc");

    const ptdf = summarizeAnalysis("flow_sensitivities", {
      ptdf: { "cbl-mcc": { "bus-mcc": 0.5 }, "tr-1": { "bus-mcc": -0.25 } },
      slack_bus: "bus-11kv",
      notes: [],
    });
    expect(ptdf[0]).toBe("PTDF computed for 2 branches (slack ref bus-11kv)");

    const voltage = summarizeAnalysis("voltage_sensitivities", {
      dv_dp_pu_per_pu: { "bus-mcc": { "bus-mcc": 0.01 } },
      dv_dq_pu_per_pu: { "bus-mcc": { "bus-mcc": 0.1234 } },
      base_voltages_pu: { "bus-mcc": 0.98 },
      injection_buses: ["bus-mcc"],
      notes: [],
    });
    expect(voltage[0]).toContain("dV/dQ at injection buses:");
    expect(voltage[0]).toContain("bus-mcc/bus-mcc 0.1234");
  });

  it("returns no table for scalar payloads", () => {
    expect(extractTable({ optimal: true })).toBeNull();
  });
});

describe("line constants", () => {
  it("builds the overhead payload with gmr and earth resistivity", () => {
    const body = buildLineConstantsPayload(LINE_CONSTANT_PRESETS.overhead);
    expect(body).toEqual({
      kind: "overhead",
      frequency_hz: 50,
      positions: [[-20, 0], [0, 20], [20, 0]],
      conductor_radius_m: 0.014,
      gmr_m: 0.0056,
      resistance_ohm_per_km: 0.19,
      temperature_c: 20,
      reference_temperature_c: 20,
      temp_coefficient_per_c: 0.00393,
      earth_resistivity_ohm_m: 100,
    });
  });

  it("omits optional gmr_m and earth_resistivity_ohm_m when null", () => {
    const form = { ...LINE_CONSTANT_PRESETS.overhead, gmr_m: null, earth_resistivity_ohm_m: null };
    const body = buildLineConstantsPayload(form);
    expect(body).not.toHaveProperty("gmr_m");
    expect(body).not.toHaveProperty("earth_resistivity_ohm_m");
  });

  it("builds the cable payload without overhead fields", () => {
    const body = buildLineConstantsPayload(LINE_CONSTANT_PRESETS.cable);
    expect(body).toEqual({
      kind: "cable",
      frequency_hz: 50,
      conductor_area_mm2: 95,
      insulation_thickness_m: 0.0034,
      relative_permittivity: 2.3,
      resistance_ohm_per_km_at_reference: 0.25,
      temperature_c: 20,
      reference_temperature_c: 20,
      temp_coefficient_per_c: 0.00393,
    });
  });

  it("routes line_constants through buildStudyRequest", () => {
    const request = buildStudyRequest("line_constants", grid, "pack-iec-global", { ...opts, lineConstants: LINE_CONSTANT_PRESETS.overhead });
    expect(request.endpoint).toBe("/studies/line-constants");
    expect(request.body).toMatchObject({ kind: "overhead", positions: [[-20, 0], [0, 20], [20, 0]] });
  });

  it("summarises overhead results including zero sequence and notes", () => {
    const lines = summarizeAnalysis("line_constants", {
      kind: "overhead",
      r_ohm_per_km: 0.19,
      x1_ohm_per_km: 0.41,
      c1_nf_per_km: 123.4,
      r0_ohm_per_km: 0.32,
      x0_ohm_per_km: 0.55,
      c0_nf_per_km: 98.7,
      notes: ["Zero sequence uses a simplified Carson earth return."],
    });
    expect(lines[0]).toContain("R1 0.19");
    expect(lines[0]).toContain("X1 0.41");
    expect(lines[0]).toContain("C1 123.4");
    expect(lines[0]).toContain("Z0 R0 0.32");
    expect(lines[1]).toContain("Carson earth return");
  });

  it("summarises cable results without zero sequence", () => {
    const lines = summarizeAnalysis("line_constants", {
      kind: "cable",
      r_ohm_per_km: 0.25,
      x1_ohm_per_km: 0.12,
      c1_nf_per_km: 500.5,
      r0_ohm_per_km: null,
      x0_ohm_per_km: null,
      c0_nf_per_km: null,
      notes: [],
    });
    expect(lines[0]).toContain("Cable line constants");
    expect(lines[0]).toContain("Z0 not modelled");
  });

  it("extracts line-constants flat payloads as a table", () => {
    const table = extractTable({
      kind: "overhead",
      r_ohm_per_km: 0.19,
      x1_ohm_per_km: 0.41,
      c1_nf_per_km: 123.4,
      r0_ohm_per_km: 0.32,
      x0_ohm_per_km: 0.55,
      c0_nf_per_km: 98.7,
    });
    expect(table?.columns).toEqual(["kind", "r_ohm_per_km", "x1_ohm_per_km", "c1_nf_per_km", "r0_ohm_per_km", "x0_ohm_per_km", "c0_nf_per_km"]);
    expect(table?.rows[0].kind).toBe("overhead");
    expect(table?.rows[0].c1_nf_per_km).toBe(123.4);
  });
});
