import {
  Background,
  BackgroundVariant,
  Controls,
  EdgeLabelRenderer,
  Handle,
  MiniMap,
  Position,
  ReactFlow,
  getSmoothStepPath,
  useReactFlow,
  type Connection,
  type EdgeProps,
  type NodeProps,
  type NodeChange,
} from "@xyflow/react";
import { useCallback, useMemo, useState } from "react";
import { addLine, gridToFlow, setAnnotationText, type ElementKind, type FlowEdge, type FlowNode } from "./model/flow";
import { loadingTone, voltageTone } from "./model/results";
import { useEditor, type SymbolStyle } from "./store";

const CANVAS_THEMES = {
  light: { accent: "#2BB889", dots: "#DCE4E9", wire: "#53616D", minimapNode: "#2BB889", minimapOther: "#9AA8B5", mask: "rgba(32,38,45,.12)" },
  dark: { accent: "#35C48F", dots: "#2A3B49", wire: "#93A7B8", minimapNode: "#35C48F", minimapOther: "#64798B", mask: "rgba(0,0,0,.5)" },
} as const;

const equipmentSymbols: Record<ElementKind, string> = {
  bus: "bus",
  external_grid: "grid",
  transformer: "transformer",
  line: "line",
  load: "load",
  pv: "pv",
  generator: "generator",
  storage: "battery",
  shunt: "capacitor",
  switch: "breaker",
};

export function SymbolIcon({ kind, size = 38, symbolStyle, subtype }: { kind: ElementKind; size?: number; symbolStyle?: SymbolStyle; subtype?: string }) {
  const storeStyle = useEditor((state) => state.symbolStyle);
  const style = symbolStyle ?? storeStyle;
  const common = { fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  const symbol = equipmentSymbols[kind];
  const isMotor = subtype === "motor";
  const sw = subtype?.toUpperCase();
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 48 48" {...common}>
      {symbol === "bus" && <path d="M5 24h38M8 19v10M40 19v10" strokeWidth="3" />}
      {symbol === "grid" && <><rect x="10" y="9" width="28" height="28" rx="2" /><path d="m11 18 10-8m-8 17 20-16m-9 25 13-11M18 37l20-17" /><path d="M24 37v6" /></>}
      {symbol === "transformer" && (style === "ieee"
        ? <><circle cx="18" cy="24" r="11" /><circle cx="30" cy="24" r="11" /><path d="M7 24H2m39 0h5" /></>
        : <><circle cx="24" cy="17" r="11" /><circle cx="24" cy="31" r="11" /><path d="M24 3V0M24 48v-3" /></>)}
      {symbol === "load" && (isMotor
        ? <><circle cx="24" cy="24" r="16" /><text x="24" y="30" textAnchor="middle" fill="currentColor" stroke="none" fontSize="14" fontWeight="700">M</text></>
        : style === "ieee"
          ? <path d="M24 6v32m-8-8 8 8 8-8" />
          : <><path d="M24 5v25m-8-8 8 8 8-8" /><path d="M24 30 12 42h24L24 30Z" /></>)}
      {symbol === "pv" && <><circle cx="35" cy="11" r="5" /><path d="M35 2v3m0 12v3m-9-9h3m12 0h3m-6-6 2-2m-11 16 2-2" /><path d="m7 25 30-3-7 18-29 3 6-18Zm0 0 24-2m-27 9 29-3m-31 9 28-3M15 24l-5 18m14-20-5 19m13-21-5 20" /></>}
      {symbol === "generator" && <><circle cx="24" cy="24" r="18" /><path d="M32 17a10 10 0 1 0 1 14M30 14v7h7" /><text x="24" y="29" textAnchor="middle" fill="currentColor" stroke="none" fontSize="12">G</text></>}
      {symbol === "battery" && <><rect x="7" y="13" width="34" height="25" rx="2" /><path d="M17 13V9h14v4M23 18l-4 8h6l-2 7 7-10h-6l3-5" /></>}
      {symbol === "capacitor" && <><path d="M24 3v15m-14 0h28M10 23h28M24 23v22" /><path d="M10 18v5m28-5v5" /></>}
      {symbol === "breaker" && (sw === "LBS"
        ? <><path d="M24 4v6m0 28v6" /><rect x="15" y="14" width="18" height="20" rx="2" />{style === "ieee" ? <path d="M24 31V19" /> : <path d="M18 30 29 16" />}</>
        : sw === "DS"
          ? <><path d="M24 40V22" /><path d="M24 22 34 8" />{style === "ieee" && <path d="M29 8h10M19 40h10" />}</>
          : style === "ieee"
            ? <><path d="M24 4v7m0 26v7" /><rect x="15" y="14" width="18" height="20" rx="2" /><path d="M19 18l10 12m0-12-10 12" /></>
            : <><path d="M24 4v7m0 26v7" /><rect x="15" y="14" width="18" height="20" rx="2" fill="currentColor" stroke="none" /><path d="m19 29 10-10" stroke="var(--panel,#fff)" /></>)}
    </svg>
  );
}

function ResultBadge({ value, tone, className = "" }: { value: string; tone: string; className?: string }) {
  return <span className={`result-badge ${tone} ${className}`}>{value}</span>;
}

function SldNode({ data, selected }: NodeProps<FlowNode>) {
  const symbolStyle = useEditor((state) => state.symbolStyle);
  const rotationStyle = data.rotation ? { transform: `rotate(${data.rotation}deg)` } : undefined;
  const isBus = data.elementKind === "bus";
  const isBusNode = isBus && data.subtype === "node";
  const isTransformer = data.elementKind === "transformer";
  const result = data.voltage !== undefined
    ? <ResultBadge value={`${data.voltage.toFixed(2)} p.u.`} tone={voltageTone(data.voltage)} />
    : data.shortCircuit !== undefined
      ? <ResultBadge value={`${data.shortCircuit.toFixed(1)} kA`} tone="critical" />
      : null;
  if (isBus) {
    return (
      <div className={`bus-node ${selected ? "selected" : ""}`} style={{ ...rotationStyle, ...(data.width ? { width: data.width } : {}) }}>
        <Handle type="target" position={Position.Top} id="bus-top" />
        <Handle type="source" position={Position.Bottom} id="bus-bottom" />
        {Array.from({ length: 5 }, (_, i) => <Handle key={`t${i}`} type="target" position={Position.Top} id={`bus-top-${i}`} style={{ left: `${12 + i * 19}%` }} />)}
        {Array.from({ length: 5 }, (_, i) => <Handle key={`b${i}`} type="source" position={Position.Bottom} id={`bus-bottom-${i}`} style={{ left: `${12 + i * 19}%` }} />)}
        <div className="bus-title">{data.label}</div>
        {isBusNode ? <div className="bus-node-dot" /> : <div className="busbar" />}
        {result}
      </div>
    );
  }
  return (
    <div className={`equipment-node ${isTransformer ? "transformer-node" : ""} ${selected ? "selected" : ""}`} style={rotationStyle}>
      {isTransformer ? (
        <><Handle type="target" position={Position.Top} id="hv" /><Handle type="target" position={Position.Bottom} id="lv" />
          <div className={`transformer-symbol${symbolStyle === "ieee" ? " transformer-symbol-ieee" : ""}`}><span /><span /></div></>
      ) : (
        <><Handle type="target" position={Position.Top} id="equipment" /><SymbolIcon kind={data.elementKind as ElementKind} size={34} symbolStyle={symbolStyle} subtype={data.subtype} /></>
      )}
      <span className="equipment-title">{data.label}</span>
      {result}
    </div>
  );
}

type SldEdgeData = FlowEdge["data"] & { onToggle?: (switchId: string) => void };
function SldEdge(props: EdgeProps<FlowEdge>) {
  const { id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, data, selected } = props;
  const edgeData = data as SldEdgeData | undefined;
  const [path, labelX, labelY] = getSmoothStepPath({
    sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, borderRadius: 2,
  });
  const tone = edgeData?.loading === undefined ? "normal" : loadingTone(edgeData.loading);
  const open = edgeData?.switchClosed === false;
  const toggleBreaker = (event: React.MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    if (edgeData?.switchId) edgeData.onToggle?.(edgeData.switchId);
  };
  return (
    <>
      <path id={id} className={`react-flow__edge-path sld-edge ${open ? "open" : ""} ${selected ? "selected" : ""}`} d={path} />
      {edgeData?.label && <EdgeLabelRenderer><div className="edge-label nodrag nopan" style={{ transform: `translate(-50%, -50%) translate(${labelX}px,${labelY}px)` }}>{edgeData.label}</div></EdgeLabelRenderer>}
      {edgeData?.loading !== undefined && <EdgeLabelRenderer><div className="edge-result nodrag nopan" style={{ transform: `translate(-50%, -50%) translate(${labelX}px,${labelY - 24}px)` }}><ResultBadge value={`${Math.round(edgeData.loading)}%`} tone={tone} /></div></EdgeLabelRenderer>}
      {edgeData?.switchId && <EdgeLabelRenderer><button className={`cb-marker nodrag nopan ${open ? "is-open" : ""}`} title={`${open ? "Close" : "Open"} breaker`} onClick={toggleBreaker} style={{ transform: `translate(-50%, -50%) translate(${labelX}px,${labelY}px)` }}>CB</button></EdgeLabelRenderer>}
    </>
  );
}

const nodeTypes = { sld: SldNode, annotation: AnnotationNode };
const edgeTypes = { sld: SldEdge };

function AnnotationNode({ id, data, selected }: NodeProps<FlowNode>) {
  const updateGrid = useEditor((state) => state.updateGrid);
  const [editing, setEditing] = useState(false);
  const text = data.text ?? data.label ?? "";
  const commit = (value: string) => {
    setEditing(false);
    if (value !== text) updateGrid((model) => setAnnotationText(model, id, value));
  };
  return (
    <div
      className={`annotation-node${selected ? " selected" : ""}`}
      title="Double-click to edit · drag to move"
      onDoubleClick={(event) => { event.stopPropagation(); setEditing(true); }}
    >
      {editing ? (
        <textarea
          className="nodrag nopan"
          autoFocus
          defaultValue={text}
          aria-label="Annotation text"
          onBlur={(event) => commit(event.target.value)}
          onKeyDown={(event) => {
            event.stopPropagation();
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              commit((event.target as HTMLTextAreaElement).value);
            }
            if (event.key === "Escape") setEditing(false);
          }}
        />
      ) : (text || "Note")}
    </div>
  );
}

export function SldCanvas({ onDropElement }: { onDropElement: (kind: ElementKind, position: { x: number; y: number }) => void }) {
  const grid = useEditor((state) => state.grid);
  const themeMode = useEditor((state) => state.theme);
  const canvasTheme = CANVAS_THEMES[themeMode];
  const results = useEditor((state) => state.results);
  const selectedId = useEditor((state) => state.selectedId);
  const select = useEditor((state) => state.select);
  const updateGrid = useEditor((state) => state.updateGrid);
  const applyNodeChanges = useEditor((state) => state.applyNodeChanges);
  const flowInstance = useReactFlow<FlowNode, FlowEdge>();

  const { nodes: baseNodes, edges: baseEdges } = useMemo(() => gridToFlow(grid), [grid]);
  const nodes = useMemo(() => baseNodes.map((item) => {
    const voltage = results?.buses?.[item.id]?.vm_pu;
    const shortCircuit = results?.short_circuit?.[item.id]?.ikss_ka;
    return {
      ...item,
      selected: item.id === selectedId,
      data: { ...item.data, voltage, shortCircuit },
    };
  }), [baseNodes, results, selectedId]);
  const edges = useMemo(() => baseEdges.map((edge) => {
    const loading = edge.data?.elementKind === "line"
      ? results?.lines?.[edge.id]?.loading_percent
      : edge.data?.elementId && edge.targetHandle === "hv"
        ? results?.transformers?.[edge.data.elementId]?.loading_percent
        : undefined;
    return {
      ...edge,
      selected: edge.id === selectedId,
      data: {
        elementId: edge.data?.elementId ?? edge.id,
        elementKind: edge.data?.elementKind ?? "connection",
        label: edge.data?.label ?? "",
        switchId: edge.data?.switchId,
        switchClosed: edge.data?.switchClosed,
        loading: typeof loading === "number" ? loading : undefined,
        onToggle: (switchId: string) => updateGrid((model) => ({
          ...model,
          switches: (model.switches ?? []).map((item) => item.id === switchId ? { ...item, closed: !item.closed } : item),
        })),
      },
    };
  }), [baseEdges, results, selectedId, updateGrid]);

  const persistNodePosition = useCallback((id: string, position: { x: number; y: number }) => {
    applyNodeChanges([{ id, type: "position", position, dragging: false }]);
  }, [applyNodeChanges]);

  const onNodesChange = useCallback((changes: NodeChange<FlowNode>[]) => {
    // Positions are persisted from the drag-stop handlers below. React Flow also
    // emits position changes while measuring a newly mounted node; feeding those
    // back into the grid starts a render loop that hits React error #185.
    const structural = changes.filter((change) => change.type !== "position");
    if (structural.length) applyNodeChanges(structural);
  }, [applyNodeChanges]);

  const onConnect = useCallback((connection: Connection) => {
    if (!connection.source || !connection.target) return;
    const sourceBus = (grid.buses ?? []).some((bus) => bus.id === connection.source);
    const targetBus = (grid.buses ?? []).some((bus) => bus.id === connection.target);
    if (sourceBus && targetBus) {
      updateGrid((model) => addLine(model, connection.source!, connection.target!));
      return;
    }
    const busId = sourceBus ? connection.source : targetBus ? connection.target : null;
    const equipmentId = sourceBus ? connection.target : targetBus ? connection.source : null;
    if (!busId || !equipmentId) return;
    updateGrid((model) => {
      const bus = model.buses?.find((item) => item.id === busId);
      const transformer = model.transformers?.find((item) => item.id === equipmentId);
      if (transformer && bus) {
        const isHv = connection.targetHandle === "hv" || connection.sourceHandle === "hv";
        const other = isHv ? transformer.lv_bus : transformer.hv_bus;
        if (other !== busId) return {
          ...model,
          transformers: model.transformers?.map((item) => item.id === equipmentId ? { ...item, [isHv ? "hv_bus" : "lv_bus"]: busId } : item),
        } as typeof model;
      }
      const fields: Array<keyof typeof model> = ["external_grids", "loads", "static_generators", "generators", "storages", "shunts"];
      for (const field of fields) {
        const collection = model[field] as Array<{ id: string; bus: string }> | undefined;
        if (collection?.some((item) => item.id === equipmentId)) {
          return { ...model, [field]: collection.map((item) => item.id === equipmentId ? { ...item, bus: busId } : item) };
        }
      }
      return model;
    });
  }, [grid, updateGrid]);

  const onDragOver = useCallback((event: React.DragEvent) => { event.preventDefault(); event.dataTransfer.dropEffect = "move"; }, []);
  const onDrop = useCallback((event: React.DragEvent) => {
    event.preventDefault();
    const kind = event.dataTransfer.getData("application/voltengine-element");
    const kinds: ElementKind[] = ["bus", "external_grid", "transformer", "line", "load", "pv", "generator", "storage", "shunt", "switch"];
    if (!kinds.includes(kind as ElementKind)) return;
    onDropElement(kind as ElementKind, flowInstance.screenToFlowPosition({ x: event.clientX, y: event.clientY }));
  }, [flowInstance, onDropElement]);

  return (
    <div className="canvas-wrap" onDragOver={onDragOver} onDrop={onDrop}>
      <ReactFlow<FlowNode, FlowEdge>
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onNodesChange={onNodesChange}
        onNodeDragStop={(_, node) => persistNodePosition(node.id, node.position)}
        onSelectionDragStop={(_, moved) => moved.forEach((node) => persistNodePosition(node.id, node.position))}
        onNodeClick={(_, node) => select(node.id)}
        onEdgeClick={(_, edge) => select(edge.id)}
        onConnect={onConnect}
        onPaneClick={() => select(null)}
        fitView
        fitViewOptions={{ padding: 0.22 }}
        onlyRenderVisibleElements
        snapToGrid
        snapGrid={[16, 16]}
        connectionLineStyle={{ stroke: canvasTheme.accent, strokeWidth: 2 }}
        defaultEdgeOptions={{ type: "sld" }}
        proOptions={{ hideAttribution: true }}
      >
        <Background variant={BackgroundVariant.Dots} gap={18} size={1} color={canvasTheme.dots} />
        <Controls position="bottom-left" showInteractive={false} />
        <MiniMap position="bottom-right" nodeColor={(item) => item.type === "sld" ? canvasTheme.accent : canvasTheme.minimapOther} maskColor={canvasTheme.mask} />
      </ReactFlow>
    </div>
  );
}
