import type { Grid } from "./flow";
import { gridToFlow } from "./flow";
import ELK from "elkjs/lib/elk.bundled.js";

export function buildElkGraph(grid: Grid) {
  const flow = gridToFlow(grid);
  const children = flow.nodes.map((n) => ({
    id: n.id,
    width: n.width ?? 120,
    height: n.height ?? 48,
  }));
  const edges = flow.edges.map((e) => ({
    id: e.id,
    sources: [e.source],
    targets: [e.target],
  }));
  return { id: "root", children, edges };
}

export async function elkLayoutPositions(grid: Grid): Promise<Map<string, { x: number; y: number }>> {
  const graph = buildElkGraph(grid);
  const elk = new ELK();
  const result = await elk.layout(graph, {
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "RIGHT",
      "elk.spacing.nodeNode": "40",
      "elk.layered.spacing.nodeNodeBetweenLayers": "80",
    },
  });
  const positions = new Map<string, { x: number; y: number }>();
  for (const child of result.children ?? []) {
    positions.set(child.id, { x: child.x ?? 0, y: child.y ?? 0 });
  }
  return positions;
}

export function applyElkLayout(grid: Grid, positions: Map<string, { x: number; y: number }>): Grid {
  return {
    ...grid,
    buses: (grid.buses ?? []).map((item) =>
      positions.has(item.id) ? { ...item, layout: { ...item.layout, ...positions.get(item.id) } } : item,
    ),
    external_grids: update(grid.external_grids, positions),
    transformers: update(grid.transformers, positions),
    loads: update(grid.loads, positions),
    static_generators: update(grid.static_generators, positions),
    generators: update(grid.generators, positions),
    storages: update(grid.storages, positions),
    shunts: update(grid.shunts, positions),
    annotations: (grid.annotations ?? []).map((item) =>
      positions.has(item.id) ? { ...item, ...positions.get(item.id) } : item,
    ),
  };
}

function update<T extends { id: string; layout?: { x?: number; y?: number } }>(
  items: T[] | undefined,
  positions: Map<string, { x: number; y: number }>,
): T[] {
  return (items ?? []).map((item) =>
    positions.has(item.id) ? { ...item, layout: { ...item.layout, ...positions.get(item.id) } } : item,
  );
}
