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
