import { beforeEach, describe, expect, it } from "vitest";
import { useEditor } from "./store";
import type { StudyResults } from "./model/voltgrid";

const initialGrid = useEditor.getState().grid;
const loadFlowResult: StudyResults = {
  study: "load_flow",
  converged: true,
  solver: "pandapower",
  solver_version: "3.5.6",
  buses: {},
  lines: {},
  transformers: {},
  short_circuit: {},
  violations: [],
  messages: [],
};

describe("editor store study results", () => {
  beforeEach(() => {
    useEditor.setState({
      grid: initialGrid,
      results: null,
      resultKind: null,
      past: [],
      future: [],
    });
  });

  it("keeps results and history unchanged for a node dimensions change", () => {
    useEditor.getState().setResult(loadFlowResult);

    useEditor.getState().applyNodeChanges([
      { type: "dimensions", id: "bus-11kv", dimensions: { width: 360, height: 64 } },
    ]);

    expect(useEditor.getState().results).toBe(loadFlowResult);
    expect(useEditor.getState().past).toHaveLength(0);
  });

  it("clears results only when a node position change has ended and moved it", () => {
    useEditor.getState().setResult(loadFlowResult);

    useEditor.getState().applyNodeChanges([
      { type: "position", id: "bus-11kv", position: { x: 420, y: 180 }, dragging: true },
    ]);
    expect(useEditor.getState().results).toBe(loadFlowResult);
    expect(useEditor.getState().past).toHaveLength(0);

    useEditor.getState().applyNodeChanges([
      { type: "position", id: "bus-11kv", position: { x: 420, y: 180 }, dragging: false },
    ]);
    expect(useEditor.getState().results).toBeNull();
    expect(useEditor.getState().past).toHaveLength(1);
  });

  it("clears results and records history for a property edit", () => {
    useEditor.getState().setResult(loadFlowResult);

    useEditor.getState().updateGrid((grid) => ({
      ...grid,
      buses: grid.buses?.map((bus) => bus.id === "bus-11kv" ? { ...bus, name: "Updated bus" } : bus),
    }));

    expect(useEditor.getState().results).toBeNull();
    expect(useEditor.getState().past).toHaveLength(1);
  });

  it("marks the document dirty when a study result is stored", () => {
    useEditor.getState().markSaved({ filePath: null, fileName: "x.volt.json" });
    expect(useEditor.getState().dirty).toBe(false);
    useEditor.getState().setResult(loadFlowResult);
    expect(useEditor.getState().dirty).toBe(true);
    useEditor.getState().markSaved({ filePath: null, fileName: "x.volt.json" });
    expect(useEditor.getState().dirty).toBe(false);
  });

  it("defaults to the light theme and toggles to dark", () => {
    expect(useEditor.getState().theme).toBe("light");
    useEditor.getState().setTheme("dark");
    expect(useEditor.getState().theme).toBe("dark");
    useEditor.getState().setTheme("light");
    expect(useEditor.getState().theme).toBe("light");
  });
});
