import type { Edge, Node, NodeChange } from "@xyflow/react";
import type {
  Annotation,
  Bus,
  EdgeLayout,
  ExternalGrid,
  Generator,
  Line,
  Load,
  Shunt,
  StaticGenerator,
  Storage,
  Switch,
  Transformer2W,
  VoltGridV10,
} from "./voltgrid";

export type Grid = VoltGridV10;
export type ElementKind =
  | "bus"
  | "external_grid"
  | "transformer"
  | "line"
  | "load"
  | "pv"
  | "generator"
  | "storage"
  | "shunt"
  | "switch";

export interface FlowNodeData extends Record<string, unknown> {
  elementId: string;
  elementKind: ElementKind | "annotation";
  label: string;
  subtype?: string;
  text?: string;
  width?: number;
  rotation?: 0 | 90 | 180 | 270;
  voltage?: number;
  shortCircuit?: number;
}

export interface FlowEdgeData extends Record<string, unknown> {
  elementId: string;
  elementKind: "line" | "connection";
  label: string;
  loading?: number;
  switchId?: string;
  switchClosed?: boolean;
  subtype?: string;
}

export type FlowNode = Node<FlowNodeData>;
export type FlowEdge = Edge<FlowEdgeData>;

const equipmentLayout = (layout: { x?: number; y?: number } | undefined, index: number) => ({
  x: layout?.x ?? 250 + (index % 4) * 150,
  y: layout?.y ?? 100 + Math.floor(index / 4) * 110,
});

function node(
  id: string,
  elementKind: ElementKind,
  label: string,
  position: { x: number; y: number },
  extra: Partial<FlowNodeData> = {},
): FlowNode {
  const width = elementKind === "bus" ? extra.width ?? 180 : 116;
  const height = elementKind === "bus" ? 64 : 86;
  return {
    id,
    type: "sld",
    position,
    // Top-level dimensions in addition to style: MiniMap reads node.width/height
    // (falling back to measured), so style-only sizing left the mini-map empty.
    width,
    height,
    style: { width, height },
    data: { elementId: id, elementKind, label, ...extra },
  };
}

function relevantSwitch(grid: Grid, elementId: string, busId?: string): Switch | undefined {
  return (grid.switches ?? []).find(
    (item) =>
      item.element === elementId &&
      (item.element_type === "bus" || busId === undefined || item.bus === busId),
  );
}

export function gridToFlow(grid: Grid): { nodes: FlowNode[]; edges: FlowEdge[] } {
  const nodes: FlowNode[] = (grid.buses ?? []).map((bus: Bus) =>
    node(bus.id, "bus", bus.name || bus.id, {
      x: bus.layout?.x ?? 100,
      y: bus.layout?.y ?? 100,
    }, { width: bus.layout?.width ?? undefined, rotation: bus.layout?.rotation, subtype: bus.kind ?? undefined }),
  );
  const edges: FlowEdge[] = [];

  const terminalNodes: Array<{
    id: string;
    kind: ElementKind;
    name: string;
    bus: string;
    layout: { x?: number; y?: number } | undefined;
    rotation?: 0 | 90 | 180 | 270;
    subtype?: string;
  }> = [];
  (grid.external_grids ?? []).forEach((item: ExternalGrid) =>
    terminalNodes.push({ id: item.id, kind: "external_grid", name: item.name || item.id, bus: item.bus, layout: item.layout, rotation: item.layout?.rotation }),
  );
  (grid.loads ?? []).forEach((item: Load) =>
    terminalNodes.push({ id: item.id, kind: "load", name: item.name || item.id, bus: item.bus, layout: item.layout, rotation: item.layout?.rotation, subtype: item.kind }),
  );
  (grid.static_generators ?? []).forEach((item: StaticGenerator) =>
    terminalNodes.push({ id: item.id, kind: "pv", name: item.name || item.id, bus: item.bus, layout: item.layout, rotation: item.layout?.rotation, subtype: item.kind }),
  );
  (grid.generators ?? []).forEach((item: Generator) =>
    terminalNodes.push({ id: item.id, kind: "generator", name: item.name || item.id, bus: item.bus, layout: item.layout, rotation: item.layout?.rotation }),
  );
  (grid.storages ?? []).forEach((item: Storage) =>
    terminalNodes.push({ id: item.id, kind: "storage", name: item.name || item.id, bus: item.bus, layout: item.layout, rotation: item.layout?.rotation }),
  );
  (grid.shunts ?? []).forEach((item: Shunt) =>
    terminalNodes.push({ id: item.id, kind: "shunt", name: item.name || item.id, bus: item.bus, layout: item.layout, rotation: item.layout?.rotation }),
  );

  terminalNodes.forEach((item, index) => {
    nodes.push(node(item.id, item.kind, item.name, equipmentLayout(item.layout, index), { rotation: item.rotation, subtype: item.subtype }));
    const sw = relevantSwitch(grid, item.id, item.bus);
    edges.push({
      id: `connection-${item.id}`,
      type: "sld",
      source: item.bus,
      target: item.id,
      sourceHandle: "bus-bottom",
      targetHandle: "equipment",
      data: {
        elementId: item.id,
        elementKind: "connection",
        label: "",
        switchId: sw?.id,
        switchClosed: sw?.closed,
        subtype: sw?.kind,
      },
    });
  });

  (grid.transformers ?? []).forEach((item: Transformer2W, index) => {
    nodes.push(node(item.id, "transformer", item.name || item.id, equipmentLayout(item.layout, index), { rotation: item.layout?.rotation, subtype: "2w" }));
    const hv = relevantSwitch(grid, item.id, item.hv_bus);
    const lv = relevantSwitch(grid, item.id, item.lv_bus);
    edges.push({
      id: `connection-${item.id}-hv`,
      type: "sld",
      source: item.hv_bus,
      target: item.id,
      sourceHandle: "bus-bottom",
      targetHandle: "hv",
      data: { elementId: item.id, elementKind: "connection", label: "", switchId: hv?.id, switchClosed: hv?.closed, subtype: hv?.kind },
    });
    edges.push({
      id: `connection-${item.id}-lv`,
      type: "sld",
      source: item.lv_bus,
      target: item.id,
      sourceHandle: "bus-top",
      targetHandle: "lv",
      data: { elementId: item.id, elementKind: "connection", label: "", switchId: lv?.id, switchClosed: lv?.closed, subtype: lv?.kind },
    });
  });

  (grid.lines ?? []).forEach((item: Line) => {
    const sw = relevantSwitch(grid, item.id);
    const layout: EdgeLayout | undefined = item.layout;
    edges.push({
      id: item.id,
      type: "sld",
      source: item.from_bus,
      target: item.to_bus,
      sourceHandle: "bus-bottom",
      targetHandle: "bus-top",
      data: {
        elementId: item.id,
        elementKind: "line",
        label: item.name || item.id,
        switchId: sw?.id,
        switchClosed: sw?.closed,
        subtype: sw?.kind,
      },
      label: layout?.waypoints?.length ? undefined : item.name || item.id,
    });
  });

  (grid.switches ?? [])
    .filter((item) => item.element_type === "bus")
    .forEach((item) => {
      edges.push({
        id: item.id,
        type: "sld",
        source: item.bus,
        target: item.element,
        data: {
          elementId: item.id,
          elementKind: "connection",
          label: item.name || "",
          switchId: item.id,
          switchClosed: item.closed,
          subtype: item.kind,
        },
      });
    });

  (grid.annotations ?? []).forEach((item: Annotation) => {
    nodes.push({
      id: item.id,
      type: "annotation",
      position: { x: item.x ?? 0, y: item.y ?? 0 },
      width: 190,
      height: 64,
      data: { elementId: item.id, elementKind: "annotation", label: item.text ?? "", text: item.text ?? "" },
    });
  });

  return { nodes, edges };
}

export function applyFlowNodeChanges(grid: Grid, changes: NodeChange<FlowNode>[]): Grid {
  const currentPositions = new Map(
    gridToFlow(grid).nodes.map((item) => [item.id, item.position] as const),
  );
  const positions = new Map(
    changes.flatMap((change) => {
      if (change.type !== "position" || !change.position || change.dragging === true) return [];
      const current = currentPositions.get(change.id);
      if (current?.x === change.position.x && current.y === change.position.y) return [];
      return [[change.id, change.position] as const];
    }),
  );
  if (!positions.size) return grid;
  return {
    ...grid,
    buses: (grid.buses ?? []).map((item) =>
      positions.has(item.id)
        ? { ...item, layout: { ...item.layout, ...positions.get(item.id) } }
        : item,
    ),
    external_grids: updateNodeLayouts(grid.external_grids, positions),
    transformers: updateNodeLayouts(grid.transformers, positions),
    loads: updateNodeLayouts(grid.loads, positions),
    static_generators: updateNodeLayouts(grid.static_generators, positions),
    generators: updateNodeLayouts(grid.generators, positions),
    storages: updateNodeLayouts(grid.storages, positions),
    shunts: updateNodeLayouts(grid.shunts, positions),
    annotations: (grid.annotations ?? []).map((item) =>
      positions.has(item.id)
        ? { ...item, ...positions.get(item.id) }
        : item,
    ),
  };
}

function updateNodeLayouts<T extends { id: string; layout?: { x?: number; y?: number; rotation?: 0 | 90 | 180 | 270; width?: number | null } }>(
  items: T[] | undefined,
  positions: Map<string, { x: number; y: number }>,
): T[] {
  return (items ?? []).map((item) =>
    positions.has(item.id)
      ? { ...item, layout: { ...item.layout, ...positions.get(item.id) } }
      : item,
  );
}

export function addLine(grid: Grid, fromBus: string, toBus: string): Grid {
  if (fromBus === toBus || !(grid.buses ?? []).some((bus) => bus.id === fromBus) || !(grid.buses ?? []).some((bus) => bus.id === toBus)) {
    return grid;
  }
  const id = nextId(grid, "line");
  const line: Line = {
    id,
    name: `Line ${id.slice(5)}`,
    kind: "cable",
    from_bus: fromBus,
    to_bus: toBus,
    length_km: 0.1,
    r_ohm_per_km: 0.1,
    x_ohm_per_km: 0.08,
    c_nf_per_km: 0,
    max_i_ka: 0.4,
    parallel: 1,
    layout: { waypoints: [] },
  };
  return { ...grid, lines: [...(grid.lines ?? []), line], results: {} };
}

export function deleteElement(grid: Grid, elementId: string): Grid {
  const bus = (grid.buses ?? []).some((item) => item.id === elementId);
  const result: Grid = {
    ...grid,
    annotations: (grid.annotations ?? []).filter((item) => item.id !== elementId),
    buses: (grid.buses ?? []).filter((item) => item.id !== elementId),
    external_grids: (grid.external_grids ?? []).filter((item) => item.id !== elementId && (!bus || item.bus !== elementId)),
    lines: (grid.lines ?? []).filter((item) => item.id !== elementId && (!bus || (item.from_bus !== elementId && item.to_bus !== elementId))),
    transformers: (grid.transformers ?? []).filter((item) => item.id !== elementId && (!bus || (item.hv_bus !== elementId && item.lv_bus !== elementId))),
    loads: (grid.loads ?? []).filter((item) => item.id !== elementId && (!bus || item.bus !== elementId)),
    static_generators: (grid.static_generators ?? []).filter((item) => item.id !== elementId && (!bus || item.bus !== elementId)),
    generators: (grid.generators ?? []).filter((item) => item.id !== elementId && (!bus || item.bus !== elementId)),
    storages: (grid.storages ?? []).filter((item) => item.id !== elementId && (!bus || item.bus !== elementId)),
    shunts: (grid.shunts ?? []).filter((item) => item.id !== elementId && (!bus || item.bus !== elementId)),
    switches: (grid.switches ?? []).filter((item) =>
      item.id !== elementId && (!bus || (item.bus !== elementId && item.element !== elementId)),
    ),
    results: {},
  };
  result.switches = (result.switches ?? []).filter((item) =>
    item.element_type === "bus"
      ? result.buses?.some((busItem) => busItem.id === item.element)
      : item.element_type === "line"
        ? result.lines?.some((lineItem) => lineItem.id === item.element)
        : result.transformers?.some((transformer) => transformer.id === item.element),
  );
  return result;
}

export function nextId(grid: Grid, prefix: string): string {
  const ids = [
    ...(grid.buses ?? []),
    ...(grid.external_grids ?? []),
    ...(grid.lines ?? []),
    ...(grid.transformers ?? []),
    ...(grid.loads ?? []),
    ...(grid.static_generators ?? []),
    ...(grid.generators ?? []),
    ...(grid.storages ?? []),
    ...(grid.shunts ?? []),
    ...(grid.switches ?? []),
    ...(grid.annotations ?? []),
    ...(grid.relays ?? []),
    ...(grid.coordination_pairs ?? []),
  ].map((item) => item.id);
  let index = 1;
  while (ids.includes(`${prefix}-${index}`)) index += 1;
  return `${prefix}-${index}`;
}

export function addAnnotation(grid: Grid, position?: { x: number; y: number }, text = "New note", id?: string): Grid {
  const annotationId = id ?? nextId(grid, "note");
  const existing = grid.annotations ?? [];
  const x = position?.x ?? 220 + (existing.length % 4) * 40;
  const y = position?.y ?? 200 + existing.length * 36;
  const annotation: Annotation = { id: annotationId, text, x, y };
  return { ...grid, annotations: [...existing, annotation], results: grid.results };
}

export function setAnnotationText(grid: Grid, annotationId: string, text: string): Grid {
  return {
    ...grid,
    annotations: (grid.annotations ?? []).map((item) => (item.id === annotationId ? { ...item, text } : item)),
  };
}

