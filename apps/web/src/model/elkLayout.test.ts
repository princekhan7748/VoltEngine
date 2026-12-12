import { describe, it, expect } from "vitest";
import { buildElkGraph, elkLayoutPositions } from "./elkLayout";
import { gridToFlow } from "./flow";

const fixture = {
  version: "1.0",
  buses: [{ id: "b1", name: "B1", vn_kv: 10 }, { id: "b2", name: "B2", vn_kv: 10 }],
  lines: [{ id: "l1", name: "L1", from_bus: "b1", to_bus: "b2" }],
  loads: [{ id: "load1", name: "Load1", bus: "b1", p_mw: 1 }],
};

describe("buildElkGraph", () => {
  it("creates one node per flow node and edges", () => {
    const graph = buildElkGraph(fixture as any);
    const flow = gridToFlow(fixture as any);
    expect(graph.children.length).toBe(flow.nodes.length);
    expect(graph.edges.length).toBe(flow.edges.length);
    const ids = new Set(graph.children.map((c) => c.id));
    for (const e of graph.edges) {
      for (const s of e.sources) expect(ids.has(s)).toBe(true);
      for (const t of e.targets) expect(ids.has(t)).toBe(true);
    }
  });
});

describe("elkLayoutPositions", () => {
  it("returns a position for every node", async () => {
    const positions = await elkLayoutPositions(fixture as any);
    const flow = gridToFlow(fixture as any);
    for (const n of flow.nodes) expect(positions.has(n.id)).toBe(true);
  });
});
