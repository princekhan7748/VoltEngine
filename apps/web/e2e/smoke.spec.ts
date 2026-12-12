import { expect, test, type Page } from "@playwright/test";

/** E2E smoke gate: the interactions from the desktop audit (issue #1) plus
 *  core workflows. Each test would have caught the P0 white-screen crash. */

async function gotoApp(page: Page): Promise<void> {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.locator(".titlebar")).toBeVisible();
  await expect
    .poll(() => page.locator(".react-flow__node").count(), { timeout: 30_000 })
    .toBeGreaterThan(0);
  expect(errors, `page errors on load: ${errors.join("; ")}`).toEqual([]);
}

async function nodeCount(page: Page): Promise<number> {
  return page.locator(".react-flow__node").count();
}

test("loads the sample grid and stays mounted", async ({ page }) => {
  await gotoApp(page);
  await expect(page.locator(".react-flow__node")).toHaveCount(8);
  await expect(page.locator(".panel-title")).toContainText("Properties");
});

test("adding a busbar keeps the UI alive (P0 regression)", async ({ page }) => {
  await gotoApp(page);
  const before = await nodeCount(page);
  await page.locator('.toolbar-equip-item[title*="Busbar"]').click();
  await expect(page.locator(".react-flow__node")).toHaveCount(before + 1);
  // The reported failure mode was a fully blank window.
  await expect(page.locator(".titlebar")).toBeVisible();
  await expect(page.locator(".statusbar")).toContainText("Unsaved changes");
});

test("select, drag, delete and undo an element (P0 regression)", async ({ page }) => {
  await gotoApp(page);
  const before = await nodeCount(page);
  await page.locator('.toolbar-equip-item[title*="Busbar"]').click();
  await expect(page.locator(".react-flow__node")).toHaveCount(before + 1);

  // Select the newly added (last) node from the canvas.
  const newNode = page.locator(".react-flow__node").last();
  const transformBefore = await newNode.getAttribute("style");
  await newNode.click();
  await expect(page.locator(".selected-card")).toBeVisible();

  // Drag it: the transform must change and persist.
  const box = await newNode.boundingBox();
  expect(box).not.toBeNull();
  await page.mouse.move(box!.x + box!.width / 2, box!.y + box!.height / 2);
  await page.mouse.down();
  await page.mouse.move(box!.x + box!.width / 2 + 160, box!.y + box!.height / 2 + 90, { steps: 12 });
  await page.mouse.up();
  await expect
    .poll(async () => newNode.getAttribute("style"))
    .not.toBe(transformBefore);

  // Delete, then undo restores it.
  await page.keyboard.press("Delete");
  await expect(page.locator(".react-flow__node")).toHaveCount(before);
  await page.keyboard.press("Control+z");
  await expect(page.locator(".react-flow__node")).toHaveCount(before + 1);
});

test("annotation: add, edit inline, and keep the UI mounted", async ({ page }) => {
  await gotoApp(page);
  await page.locator(".mode-tab", { hasText: "Annotations" }).click();
  await expect(page.locator(".annotation-hint")).toBeVisible();
  await page.locator(".annotation-hint button").click();
  await expect(page.locator(".annotation-node")).toHaveCount(1);
  await page.locator(".annotation-node").dblclick();
  const editor = page.locator(".annotation-node textarea");
  await expect(editor).toBeVisible();
  await editor.fill("Check cooler duty");
  await page.locator(".react-flow__pane").click({ position: { x: 30, y: 30 } });
  await expect(page.locator(".annotation-node")).toContainText("Check cooler duty");
  await expect(page.locator(".titlebar")).toBeVisible();
});

test("load flow runs to convergence and marks the document unsaved (P3 regression)", async ({ page }) => {
  await gotoApp(page);
  await page.locator(".primary-button").click();
  await expect(page.locator(".study-status")).toContainText("converged", { timeout: 60_000 });
  // Rounded integer ms, never a raw float such as 149.32970000015445.
  await expect(page.locator(".study-status")).toHaveText(/· \d+ ms/);
  await expect(page.locator(".statusbar")).toContainText("Unsaved changes");
});

test("home view loads a benchmark (P1 regression path)", async ({ page }) => {
  await gotoApp(page);
  await page.locator(".mode-tab", { hasText: "Home" }).click();
  await expect(page.locator(".home-view")).toBeVisible();
  const row = page.locator(".home-row", { hasText: "ieee9" }).first();
  await row.locator("button").click();
  await expect(page.locator(".home-head h1")).toContainText("ieee9", { timeout: 30_000 });
  await page.locator(".mode-tab", { hasText: "SLD Editor" }).click();
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
});

test("TCC tab: add relays + pair, run coordination, PASS verdict renders", async ({ page }) => {
  await gotoApp(page);
  await page.locator(".drawer-tabs button", { hasText: "TCC" }).click();
  await expect(page.locator(".tcc-wrap")).toBeVisible();

  const form = page.locator(".tcc-form").first();
  // Downstream (fast, sensitive) then upstream (slow, secure).
  await form.getByLabel(/Pickup/).fill("100");
  await form.getByLabel(/TMS/).fill("0.2");
  await form.locator("button", { hasText: "Add relay" }).click();
  await expect(page.locator(".tcc-relay-row")).toHaveCount(1);
  await form.getByLabel(/Pickup/).fill("200");
  await form.getByLabel(/TMS/).fill("1");
  await form.locator("button", { hasText: "Add relay" }).click();
  await expect(page.locator(".tcc-relay-row")).toHaveCount(2);

  await page.locator(".tcc-form").nth(1).locator("button", { hasText: "Add pair" }).click();
  await expect(page.locator(".tcc-pair-chip")).toContainText("relay-1 → relay-2");

  await page.locator(".tcc-head button", { hasText: "Run coordination" }).click();
  await expect(page.locator(".tcc-plot path")).toHaveCount(2, { timeout: 60_000 });
  await expect(page.locator(".tcc-table-wrap")).toContainText("PASS");
});

test("auto-size cables: factory feeder passes all criteria", async ({ page }) => {
  await gotoApp(page);
  const row = page.locator(".tool-row").filter({ has: page.getByText("Auto-size cables", { exact: true }) });
  await row.locator("button").first().click();
  await expect(page.locator(".cable-table-wrap")).toContainText("cbl-mcc", { timeout: 60_000 });
  await expect(page.locator(".cable-table-wrap")).toContainText("ok");
  await expect(page.locator(".titlebar")).toBeVisible();
});

test("BOM export: pick GBP, download XLSX workbook", async ({ page }) => {
  await gotoApp(page);
  await page.locator("#sec-outputs select").selectOption("GBP");
  const downloadPromise = page.waitForEvent("download");
  await page.locator("#sec-outputs button", { hasText: "BOM (XLSX)" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toContain("gbp");
  expect(download.suggestedFilename()).toMatch(/\.xlsx$/);
});

test("arc flash study runs the IEEE 1584-2018 model", async ({ page }) => {
  await gotoApp(page);
  const row = page.locator(".tool-row").filter({ has: page.getByText("Arc flash", { exact: true }) });
  await row.locator("button").first().click();
  await expect(page.locator(".analysis-wrap")).toContainText("IEEE 1584-2018", { timeout: 60_000 });
  await expect(page.locator(".analysis-wrap")).toContainText("PPE category");
  await expect(page.locator(".titlebar")).toBeVisible();

  const downloadPromise = page.waitForEvent("download");
  await page.locator(".analysis-wrap button", { hasText: "NFPA 70E labels" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("voltengine-arc-flash-labels.pdf");
});

test("SLD export downloads SVG", async ({ page }) => {
  await gotoApp(page);
  const downloadPromise = page.waitForEvent("download");
  await page.locator(".grouped-toolbar button", { hasText: "SLD SVG" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("voltengine-sld.svg");
});

test("theme toggle persists to dark mode", async ({ page }) => {
  await gotoApp(page);
  await page.locator(".statusbar .mini-button").click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  const stored = await page.evaluate(() => window.localStorage.getItem("voltengine-theme"));
  expect(stored).toBe("dark");
});

test("save/open round-trip: saved JSON reopens to the same node count", async ({ page }, testInfo) => {
  await gotoApp(page);
  await expect(page.locator(".react-flow__node")).toHaveCount(8);

  // Save downloads the grid JSON; capture it to a temp file.
  const downloadPromise = page.waitForEvent("download");
  await page.locator(".grouped-toolbar button", { hasText: "Save" }).first().click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/\.volt\.json$/);
  await expect(page.locator(".statusbar")).toContainText("Saved");
  const savedPath = testInfo.outputPath("roundtrip.volt.json");
  await download.saveAs(savedPath);

  // Mutate the canvas, then reopen the saved file: count must return to 8.
  await page.locator('.toolbar-equip-item[title*="Busbar"]').click();
  await expect(page.locator(".react-flow__node")).toHaveCount(9);
  await page.locator('input[type="file"][accept=".json,.volt.json"]').first().setInputFiles(savedPath);
  await expect(page.locator(".react-flow__node")).toHaveCount(8, { timeout: 30_000 });
  await expect(page.locator(".titlebar")).toBeVisible();
});

test("short-circuit study runs via F6 and reports converged", async ({ page }) => {
  await gotoApp(page);
  await page.keyboard.press("F6");
  await expect(page.locator(".study-status")).toContainText("Short circuit converged", { timeout: 60_000 });
  await expect(page.locator(".titlebar")).toBeVisible();
});

test("SLD PDF export downloads a PDF", async ({ page }) => {
  await gotoApp(page);
  const downloadPromise = page.waitForEvent("download");
  await page.locator(".grouped-toolbar button", { hasText: "SLD PDF" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("voltengine-sld.pdf");
});

test("PSS/E RAW export downloads voltengine.raw", async ({ page }) => {
  await gotoApp(page);
  const downloadPromise = page.waitForEvent("download");
  await page.locator(".grouped-toolbar button", { hasText: "RAW" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("voltengine.raw");
});

test("DOCX report export downloads voltengine-report.docx", async ({ page }) => {
  await gotoApp(page);
  const downloadPromise = page.waitForEvent("download");
  await page.locator(".grouped-toolbar button", { hasText: "DOCX" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("voltengine-report.docx");
});

test("pack rate editor enables Update rate once pack dir and item id are set", async ({ page }) => {
  await gotoApp(page);
  const outputs = page.locator("#sec-outputs");
  await outputs.getByLabel(/Pack dir/).fill("standards/packs/pack-iec-global");
  await outputs.getByLabel(/Rate item id/).fill("cable-240mm2");
  await expect(outputs.locator("button", { hasText: "Update rate" })).toBeEnabled();
});

test("new studies are listed and IEEE 519 / OpenDSS / ANDES run", async ({ page }) => {
  await gotoApp(page);
  for (const label of ["OpenDSS unbalanced LF", "ANDES stability", "IEEE 519 check"]) {
    await expect(page.locator(".tool-row").filter({ has: page.getByText(label, { exact: true }) })).toHaveCount(1);
  }

  const ieeeRow = page.locator(".tool-row").filter({ has: page.getByText("IEEE 519 check", { exact: true }) });
  await ieeeRow.locator("button").first().click();
  await expect(page.locator(".analysis-wrap")).toContainText("IEEE 519: PASS", { timeout: 60_000 });

  const opendssRow = page.locator(".tool-row").filter({ has: page.getByText("OpenDSS unbalanced LF", { exact: true }) });
  await opendssRow.locator("button").first().click();
  await expect(page.locator(".analysis-wrap")).toContainText("OpenDSS unbalanced LF", { timeout: 60_000 });
  await expect(page.locator(".analysis-wrap")).toContainText("Losses");

  const andesRow = page.locator(".tool-row").filter({ has: page.getByText("ANDES stability", { exact: true }) });
  await andesRow.locator("button").first().click();
  // The sample grid has no synchronous generators, so ANDES returns its
  // early-exit message deterministically instead of integrating a TDS.
  await expect(page.locator(".analysis-wrap")).toContainText("ANDES stability:", { timeout: 60_000 });
  await expect(page.locator(".titlebar")).toBeVisible();
});

// ============================================================================
// Task 1 — per-study E2E sweep (H4 remainder)
// ============================================================================

test("advanced studies sweep", async ({ page }) => {
  await gotoApp(page);

  // Studies already covered in other tests (do not duplicate):
  // - "IEEE 519 check" (ieee519)
  // - "OpenDSS unbalanced LF" (opendss_lf)
  // - "ANDES stability" (dynamics_andes)
  // - "Auto-size cables" (cable_sizing)
  // - "Arc flash" (arc_flash)
  // Excluded as too slow on sample grid:
  // - "DER/BESS dispatch (8760 h)" (pypsa_der)
  // - "PV hosting capacity" (hosting_capacity)

  const studiesToRun = [
    { label: "Model check", id: "check_model" },
    { label: "Contingency N-1", id: "run_contingency" },
    { label: "Time series", id: "run_time_series" },
    { label: "OPF dispatch", id: "run_opf" },
    { label: "DC load flow", id: "dc_load_flow" },
    { label: "Flow sensitivities (PTDF)", id: "flow_sensitivities" },
    { label: "Voltage sensitivities", id: "voltage_sensitivities" },
    { label: "PV curve", id: "pv_curve" },
    { label: "QV curve", id: "qv_curve" },
    { label: "Dynamics", id: "run_dynamics" },
    { label: "Harmonic scan", id: "harmonic_scan" },
    { label: "Motor starting", id: "motor_starting" },
    { label: "Area summary", id: "areas" },
    { label: "Breaker duty", id: "breaker_duty" },
    { label: "Line constants", id: "line_constants" },
  ];

  const excludedStudies = [
    { label: "DER/BESS dispatch (8760 h)", id: "pypsa_der", reason: "8760-hour solve too slow for E2E gate" },
    { label: "PV hosting capacity", id: "hosting_capacity", reason: "12 bisection solves too slow for E2E gate" },
  ];

  // Verify excluded studies are listed but don't click them
  for (const study of excludedStudies) {
    await expect(page.locator(".tool-row").filter({ has: page.getByText(study.label, { exact: true }) })).toHaveCount(1);
  }

  // Ensure we start on the Studies tab (left panel section #sec-analysis)
  // The studies list is always visible in the left sidebar.

  for (const study of studiesToRun) {
    const row = page.locator(".tool-row").filter({ has: page.getByText(study.label, { exact: true }) });
    await expect(row).toHaveCount(1);

    // Click Run button for this study
    await row.locator("button").first().click();

    // Wait for analysis to appear in Studies tab (right drawer, Studies tab)
    // The analysis title should match the study label (or a close variant)
    await expect
      .poll(
        async () => {
          const analysisWrap = page.locator(".analysis-wrap");
          if (await analysisWrap.count() === 0) return null;
          const title = await analysisWrap.locator(".analysis-head b").textContent();
          return title;
        },
        { timeout: 90_000, intervals: [1000, 2000, 5000] }
      )
      .not.toBeNull();

    // Verify no "failed" error log for this action in Console tab
    await page.locator(".drawer-tabs button", { hasText: "Console" }).click();
    const consoleErrors = page.locator(".console-line.error");
    const errorCount = await consoleErrors.count();
    // Filter errors that mention this study's id or label
    const studyErrors = await consoleErrors.filter({ hasText: study.id }).count();
    const labelErrors = await consoleErrors.filter({ hasText: study.label }).count();
    expect(studyErrors + labelErrors, `Console errors for ${study.label} (${study.id})`).toBe(0);
    await page.locator(".drawer-tabs button", { hasText: "Studies" }).click();

    // Record the analysis title for reporting
    const analysisTitle = await page.locator(".analysis-head b").textContent();
    console.log(`[SWEEP] ${study.label} (${study.id}) → ${analysisTitle}`);
  }

  // Final sanity: app still alive
  await expect(page.locator(".titlebar")).toBeVisible();
});

test("Dashboard button opens compliance dashboard with PASS/WARNING/FAIL counts", async ({ page }) => {
  await gotoApp(page);

  // Click Dashboard in Outputs section (does NOT trigger a download; only populates Studies tab)
  await page.locator("#sec-outputs button", { hasText: "Dashboard" }).click();

  // Verify Studies tab shows "Compliance dashboard" title
  await expect(page.locator(".analysis-head b")).toContainText("Compliance dashboard", { timeout: 30_000 });

  // Verify summary mentions PASS/WARNING/FAIL counts line
  const summaryText = await page.locator(".analysis-summary").textContent();
  expect(summaryText).toMatch(/pass|PASS/);
  expect(summaryText).toMatch(/fail|FAIL/);
  expect(summaryText).toMatch(/warning|WARNING/);
  console.log(`[DASHBOARD] Summary: ${summaryText}`);
});

test("Compliance report HTML export downloads compliance-report.html", async ({ page }) => {
  await gotoApp(page);

  const downloadPromise = page.waitForEvent("download");
  await page.locator("#sec-outputs button", { hasText: "Report (HTML)" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("compliance-report.html");
  await expect(page.locator(".titlebar")).toBeVisible();
});

// ============================================================================
// Task 2 — C7 large-canvas measurement
// ============================================================================

test("C7 large-canvas measurement: 1000-bus radial grid load & render performance", async ({ page }) => {
  test.setTimeout(240_000);

  // Generate 1000-bus radial grid JSON in Node (temp file)
  const gridJson = generate1000BusGrid();
  const fs = await import("node:fs");
  const os = await import("node:os");
  const path = await import("node:path");
  const tmpPath = path.join(os.tmpdir(), `voltgrid-1000bus-${Date.now()}.volt.json`);
  fs.writeFileSync(tmpPath, JSON.stringify(gridJson));

  try {
    await page.goto("/");
    await expect(page.locator(".titlebar")).toBeVisible();

    // Measure (a) ms from file set to first .react-flow__node attached
    const t0 = Date.now();
    await page.locator('input[type="file"][accept=".json,.volt.json"]').first().setInputFiles(tmpPath);

    // Wait for first node to appear
    await expect
      .poll(() => page.locator(".react-flow__node").count(), { timeout: 60_000 })
      .toBeGreaterThan(0);
    const tFirstNode = Date.now();
    const firstNodeMs = tFirstNode - t0;

    // Measure (b) ms until node count stable (>0) and canvas viewport visible
    let prevCount = 0;
    let stableCount = 0;
    let tStable = 0;
    for (let i = 0; i < 30; i++) {
      const count = await page.locator(".react-flow__node").count();
      if (count > 0 && count === prevCount) {
        stableCount++;
        if (stableCount >= 3) {
          tStable = Date.now();
          break;
        }
      } else {
        stableCount = 0;
        prevCount = count;
      }
      await page.waitForTimeout(200);
    }
    const stableMs = tStable ? tStable - t0 : 0;

    // Also check canvas viewport visible
    await expect(page.locator(".react-flow__viewport")).toBeVisible({ timeout: 10_000 });

    // Measure (c) average rAF frame time + fps over 3 s idle after load
    const perfMetrics = await page.evaluate(async () => {
      const samples: number[] = [];
      let frame = 0;
      let lastTime = performance.now();
      let resolveFn: (value: { avgFrameMs: number; fps: number }) => void;
      const promise = new Promise<{ avgFrameMs: number; fps: number }>((resolve) => {
        resolveFn = resolve;
      });

      function tick(now: number) {
        const dt = now - lastTime;
        samples.push(dt);
        lastTime = now;
        frame++;
        if (now - performance.timeOrigin > 3000 || samples.length >= 180) {
          const avg = samples.reduce((a, b) => a + b, 0) / samples.length;
          resolveFn({ avgFrameMs: avg, fps: 1000 / avg });
        } else {
          requestAnimationFrame(tick);
        }
      }
      requestAnimationFrame(tick);
      return promise;
    });

    // Measure (d) count of rendered .react-flow__node elements (onlyRenderVisibleElements culls)
    const renderedNodeCount = await page.locator(".react-flow__node").count();

    // Assertions: generous anti-flake bounds
    expect(firstNodeMs, "first node attached").toBeLessThan(60_000);
    expect(perfMetrics.fps, "average fps over 3s idle").toBeGreaterThan(5);
    expect(renderedNodeCount, "rendered node count").toBeGreaterThan(0);

    // Log all numbers with prefix "C7-PERF"
    console.log(`C7-PERF firstNodeMs=${firstNodeMs}`);
    console.log(`C7-PERF stableMs=${stableMs}`);
    console.log(`C7-PERF avgFrameMs=${perfMetrics.avgFrameMs.toFixed(2)}`);
    console.log(`C7-PERF fps=${perfMetrics.fps.toFixed(2)}`);
    console.log(`C7-PERF renderedNodeCount=${renderedNodeCount}`);
  } finally {
    // Cleanup temp file
    fs.unlinkSync(tmpPath);
  }
});

function generate1000BusGrid(): object {
  const buses = [];
  const lines = [];
  const loads = [];
  const extGrids = [];

  for (let i = 1; i <= 1000; i++) {
    const id = `bus-${String(i).padStart(4, "0")}`;
    buses.push({
      id,
      name: id,
      vn_kv: 11.0,
      type: "pq",
      in_service: true,
      x: i * 50,
      y: 0,
    });
  }

  // External grid at bus-0001
  extGrids.push({
    id: "ext-grid-1",
    bus: "bus-0001",
    vm_pu: 1.0,
    va_deg: 0.0,
    s_sc_max_mva: 1000,
    s_sc_min_mva: 500,
    rx_max: 0.1,
    rx_min: 0.1,
    in_service: true,
  });

  // Lines between consecutive buses
  for (let i = 1; i < 1000; i++) {
    const from = `bus-${String(i).padStart(4, "0")}`;
    const to = `bus-${String(i + 1).padStart(4, "0")}`;
    lines.push({
      id: `line-${String(i).padStart(4, "0")}`,
      name: `line-${String(i).padStart(4, "0")}`,
      from_bus: from,
      to_bus: to,
      r_ohm_per_km: 0.1,
      x_ohm_per_km: 0.08,
      c_nf_per_km: 0,
      length_km: 1.0,
      max_i_ka: 0.2,
      in_service: true,
      std_type: "NAYY 4x150 SE",
    });
  }

  // Loads 0.05 MW at every 10th bus (starting from bus-0010)
  for (let i = 10; i <= 1000; i += 10) {
    const busId = `bus-${String(i).padStart(4, "0")}`;
    loads.push({
      id: `load-${String(i / 10).padStart(3, "0")}`,
      name: `load-${String(i / 10).padStart(3, "0")}`,
      bus: busId,
      p_mw: 0.05,
      q_mvar: 0.02,
      scaling: 1.0,
      in_service: true,
    });
  }

  return {
    id: "grid-1000bus",
    name: "1000-bus radial test grid",
    version: "1.0",
    standards_pack: { id: "pack-iec-global", version: "1.0" },
    buses,
    lines,
    loads,
    ext_grids: extGrids,
    transformers: [],
    switches: [],
    capacitors: [],
    generators: [],
    motors: [],
    dlines: [],
    measurements: [],
    annotations: [],
    studies: {},
    results: {},
  };
}
