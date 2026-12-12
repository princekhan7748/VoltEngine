import { describe, expect, it } from "vitest";
import { buildSldSvg } from "./sldExport";
import type { Grid } from "./flow";

const grid: Grid = {
  id: "g1",
  name: "Test SLD",
  buses: [
    { id: "bus-hv", name: "11 kV Bus", vn_kv: 11, layout: { x: 100, y: 80 } },
    { id: "bus-lv", name: "415 V Bus", vn_kv: 0.415, layout: { x: 100, y: 420 } },
  ],
  transformers: [
    {
      id: "tr-1",
      name: "TR-1",
      hv_bus: "bus-hv",
      lv_bus: "bus-lv",
      sn_mva: 1,
      vn_hv_kv: 11,
      vn_lv_kv: 0.415,
      vk_percent: 5,
      vkr_percent: 1,
      pfe_kw: 0,
      i0_percent: 0,
      layout: { x: 130, y: 240 },
    },
  ],
  lines: [],
  external_grids: [{ id: "ext-1", name: "Utility", bus: "bus-hv", layout: { x: 140, y: 180 } }],
};

describe("buildSldSvg", () => {
  it("emits bus bars, transformer circles and equipment symbols with labels", () => {
    const { svg, width, height } = buildSldSvg(grid);
    expect(svg).toContain("<svg");
    expect(svg).toContain("415 V Bus");
    expect(svg).toContain("TR-1");
    expect(svg).toContain("EXT");
    // Two overlapping circles for the transformer symbol.
    expect(svg.match(/<circle/g)!.length).toBeGreaterThanOrEqual(3);
    expect(width).toBeGreaterThan(0);
    expect(height).toBeGreaterThan(0);
  });

  it("escapes XML-sensitive characters in labels", () => {
    const { svg } = buildSldSvg({ ...grid, name: "A < B & C" });
    expect(svg).toContain("A &lt; B &amp; C");
    expect(svg).not.toContain("A < B");
  });
});
