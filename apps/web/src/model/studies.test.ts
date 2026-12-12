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
    expect(ids).toContain("opendss_lf");
    expect(ids).toContain("dynamics_andes");
    expect(ids).toContain("ieee519");
  });

  it("builds OpenDSS and ANDES requests with grid fault events", () => {
    const opendss = buildStudyRequest("opendss_lf", grid, "pack-iec-global", opts);
    expect(opendss.endpoint).toBe("/studies/opendss");
    expect(opendss.body).toEqual({ grid, phases: "ABC" });

    const andes = buildStudyRequest("dynamics_andes", grid, "pack-iec-global", opts);
    expect(andes.endpoint).toBe("/studies/dynamics-andes");
    expect(andes.body.grid).toBe(grid);
    expect(andes.body.events).toEqual([
      { type: "fault", bus: "bus-mcc", t_on: 1.0, t_off: 1.15, z: 0.05 },
    ]);
    expect(andes.body).toMatchObject({ tf: 10.0, dt: 0.01 });
  });

  it("derives IEEE 519 Isc/IL from short-circuit results and target-bus load", () => {
    // Factory grid: no SC results yet, so Isc defaults to 25 kA;
    // bus-mcc has a 0.25 MW load at 0.4 kV, pf 0.9.
    const derived = buildStudyRequest("ieee519", grid, "pack-iec-global", opts);
    expect(derived.endpoint).toBe("/studies/ieee519");
    expect(derived.body.isc_ka).toBe(25);
    expect(derived.body.il_ka).toBeCloseTo(0.25 / (Math.sqrt(3) * 0.4 * 0.9), 6);
    expect(derived.body.harmonic_currents_pct).toEqual({ "5": 4.0, "7": 2.5, "11": 1.5 });
  });

  it("uses stored short-circuit kA and falls back to total load for IEEE 519 IL", () => {
    const fakeGrid = {
      buses: [
        { id: "bus-a", vn_kv: 11 },
        { id: "bus-b", vn_kv: 0.4 },
      ],
      loads: [{ id: "load-a", bus: "bus-a", p_mw: 1.1, q_mvar: 0 }],
      results: {
        short_circuit: {
          study: "short_circuit",
          converged: true,
          solver: "pandapower",
          solver_version: "test",
          short_circuit: { "bus-a": { ikss_ka: 20 } },
        },
      },
    } as unknown as Grid;

    const atA = buildStudyRequest("ieee519", fakeGrid, "pack-iec-global", { ...opts, targetBusId: "bus-a" });
    expect(atA.body.isc_ka).toBe(20);
    expect(atA.body.il_ka).toBeCloseTo(1.1 / (Math.sqrt(3) * 11 * 0.9), 6);

    const atB = buildStudyRequest("ieee519", fakeGrid, "pack-iec-global", { ...opts, targetBusId: "bus-b" });
    expect(atB.body.isc_ka).toBe(25);
    expect(atB.body.il_ka).toBeCloseTo(1.1 / (Math.sqrt(3) * 0.4 * 0.9), 6);

    const noLoad = { ...fakeGrid, loads: [] } as unknown as Grid;
    const floored = buildStudyRequest("ieee519", noLoad, "pack-iec-global", { ...opts, targetBusId: "bus-a" });
    expect(floored.body.il_ka).toBe(0.05);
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

  it("summarises OpenDSS voltages per phase and guards empty payloads", () => {
    const lines = summarizeAnalysis("opendss_lf", {
      converged: true,
      losses_kw: 12.34,
      slack_bus: "bus-11kv",
      solver: "opendssdirect",
      iterations: 5,
      bus_voltages: {
        "bus-a": { vm_pu: { A: 1.0, B: 0.99, C: 1.01 }, va_degree: { A: 0, B: -1, C: 1 } },
        "bus-b": { vm_pu: { A: 0.95, B: 0.94, C: 0.96 } },
      },
    });
    expect(lines[0]).toContain("converged");
    expect(lines[0]).toContain("slack bus-11kv");
    expect(lines[1]).toContain("12.34 kW");
    expect(lines.join("\n")).toContain("Phase A V min 0.950 · max 1.000 p.u.");
    expect(lines.join("\n")).toContain("Phase C V min 0.960 · max 1.010 p.u.");

    const empty = summarizeAnalysis("opendss_lf", {});
    expect(empty.join("\n")).toContain("No per-phase bus voltages returned.");
  });

  it("summarises ANDES stability from the solver dict keys", () => {
    const stable = summarizeAnalysis("dynamics_andes", {
      converged: true,
      pflow_converged: true,
      tds_converged: true,
      stable: true,
      max_angle_separation_deg: 42.5,
      loss_of_synchronism: [],
      messages: [],
      solver: "andes-2.0.0",
    });
    expect(stable[0]).toContain("STABLE");
    expect(stable[1]).toContain("42.5");
    expect(stable.join("\n")).toContain("No loss of synchronism");

    const unstable = summarizeAnalysis("dynamics_andes", {
      converged: false,
      stable: false,
      max_angle_separation_deg: 260,
      loss_of_synchronism: ["gen-1"],
      messages: ["No in-service synchronous generators."],
    });
    expect(unstable[0]).toContain("UNSTABLE");
    expect(unstable.join("\n")).toContain("Loss of synchronism: gen-1");
    expect(unstable.join("\n")).toContain("No in-service synchronous generators.");

    expect(summarizeAnalysis("dynamics_andes", {})[0]).toContain("see table / JSON");
  });

  it("summarises IEEE 519 pass/fail and extracts per-order rows", () => {
    const payload = {
      isc_il_ratio: 62.3,
      tdd_actual_pct: 8.0,
      tdd_limit_pct: 12.0,
      overall_pass: true,
      per_order: {
        "11": { limit_pct: 3.5, actual_pct: 1.5, pass: true },
        "5": { limit_pct: 7.0, actual_pct: 4.0, pass: true },
        "7": { limit_pct: 7.0, actual_pct: 2.5, pass: true },
      },
    };
    const lines = summarizeAnalysis("ieee519", payload);
    expect(lines[0]).toContain("PASS");
    expect(lines[0]).toContain("Isc/IL 62.3");
    expect(lines[0]).toContain("TDD 8.00% (limit 12.00%)");
    expect(lines[1]).toContain("Order 5:");
    expect(lines[1]).toContain("4.00% (limit 7.00%) — PASS");

    const failing = summarizeAnalysis("ieee519", {
      isc_il_ratio: 10,
      tdd_actual_pct: 20,
      tdd_limit_pct: 5,
      overall_pass: false,
      per_order: { "5": { limit_pct: 4.0, actual_pct: 9.0, pass: false } },
    });
    expect(failing[0]).toContain("FAIL");
    expect(failing[1]).toContain("FAIL");

    const table = extractTable(payload);
    expect(table?.rows).toHaveLength(3);
    expect(table?.rows.find((row) => row.id === "5")?.actual_pct).toBe(4.0);
  });

  it("returns no table for scalar payloads", () => {
    expect(extractTable({ optimal: true })).toBeNull();
  });

  it("builds and summarises PyPSA DER + hosting-capacity requests", () => {
    const der = buildStudyRequest("pypsa_der", grid, "pack-iec-global", opts);
    expect(der.endpoint).toBe("/studies/pypsa-der");
    expect(der.body.hours).toBe(8760);

    const host = buildStudyRequest("hosting_capacity", grid, "pack-iec-global", {
      ...opts,
      targetBusId: "bus-04kv",
    });
    expect(host.endpoint).toBe("/studies/hosting-capacity");
    expect(host.body.bus_id).toBe("bus-04kv");

    const derLines = summarizeAnalysis("pypsa_der", {
      optimal: true,
      hours: 8760,
      objective_currency: 12345,
      load_mwh: 100,
      renewable_mwh: 40,
      curtailed_mwh: 2,
      peak_line_loading_percent: 55,
      storage: { bess1: { charge_mwh: 10, discharge_mwh: 9 } },
    });
    expect(derLines[0]).toContain("optimal");
    expect(derLines[1]).toContain("curtailed 2.0 MWh");
    expect(derLines.join(" ")).toContain("bess1");

    const hostLines = summarizeAnalysis("hosting_capacity", {
      bus_id: "bus-b",
      hosting_mw: 1.545,
      existing_pv_mw: 0.12,
      hours: 168,
      binding_element: null,
    });
    expect(hostLines[0]).toContain("1.545 MW additional PV");
    expect(hostLines[0]).toContain("bus-b");

    const dashLines = summarizeAnalysis("dashboard", {
      overall: "warning",
      summary: ["Compliance dashboard (pack-bd-bnbc): WARNING — 5 pass, 0 fail, 1 warning, 4 not evaluated."],
    });
    expect(dashLines[0]).toContain("WARNING");
    const dashTable = extractTable({
      checks: [{ id: "model.topology", status: "pass", label: "Topology" }],
    });
    expect(dashTable?.rows[0]?.status).toBe("pass");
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
