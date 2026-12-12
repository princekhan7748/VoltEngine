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

  it("defaults to IEC symbols and toggles to IEEE", () => {
    expect(useEditor.getState().symbolStyle).toBe("iec");
    useEditor.getState().setSymbolStyle("ieee");
    expect(useEditor.getState().symbolStyle).toBe("ieee");
    useEditor.getState().setSymbolStyle("iec");
    expect(useEditor.getState().symbolStyle).toBe("iec");
  });
});

describe("editor store workspace tabs", () => {
  const secondGrid = { ...initialGrid, id: "grid-second", name: "Second grid" };
  const thirdGrid = { ...initialGrid, id: "grid-third", name: "Third grid" };

  function resetTabs() {
    useEditor.setState({
      grid: initialGrid,
      results: null,
      resultKind: null,
      selectedId: null,
      past: [],
      future: [],
      currentFilePath: null,
      currentFileName: "factory_substation.volt.json",
      dirty: false,
      tabs: [
        {
          id: "tab-1",
          grid: initialGrid,
          filePath: null,
          fileName: "factory_substation.volt.json",
          dirty: false,
        },
      ],
      activeTabId: "tab-1",
    });
  }

  beforeEach(() => {
    resetTabs();
  });

  it("starts with a single initial tab", () => {
    const state = useEditor.getState();
    expect(state.tabs).toHaveLength(1);
    expect(state.activeTabId).toBe("tab-1");
    expect(state.tabs[0].id).toBe("tab-1");
    expect(state.tabs[0].grid).toBe(initialGrid);
    expect(state.tabs[0].filePath).toBeNull();
    expect(state.tabs[0].fileName).toBe("factory_substation.volt.json");
    expect(state.tabs[0].dirty).toBe(false);
  });

  it("openTab activates the new tab and preserves the previous grid in its tab", () => {
    const edited = { ...initialGrid, name: "Edited factory" };
    useEditor.getState().updateGrid(() => edited);
    const editedInStore = useEditor.getState().grid;
    useEditor.getState().select("bus-11kv");

    const id = useEditor.getState().openTab(secondGrid, {
      filePath: "C:\\jobs\\second.volt.json",
      fileName: "second.volt.json",
    });

    const state = useEditor.getState();
    expect(state.activeTabId).toBe(id);
    expect(state.tabs).toHaveLength(2);
    expect(state.grid).toBe(secondGrid);
    expect(state.currentFilePath).toBe("C:\\jobs\\second.volt.json");
    expect(state.currentFileName).toBe("second.volt.json");
    expect(state.dirty).toBe(false);
    expect(state.results).toBeNull();
    expect(state.resultKind).toBeNull();
    expect(state.selectedId).toBeNull();
    expect(state.past).toHaveLength(0);
    expect(state.future).toHaveLength(0);
    const previous = state.tabs.find((tab) => tab.id === "tab-1");
    expect(previous?.grid).toBe(editedInStore);
    expect(previous?.grid.name).toBe("Edited factory");
    expect(previous?.dirty).toBe(true);
    const opened = state.tabs.find((tab) => tab.id === id);
    expect(opened?.grid).toBe(secondGrid);
    expect(opened?.dirty).toBe(false);
    expect(opened?.fileName).toBe("second.volt.json");
  });

  it("switchTab round-trip restores edits from each tab", () => {
    const secondId = useEditor.getState().openTab(secondGrid, { filePath: null, fileName: "second.volt.json" });
    const editedSecond = { ...secondGrid, name: "Second edited" };
    useEditor.getState().updateGrid(() => editedSecond);
    const editedSecondInStore = useEditor.getState().grid;

    useEditor.getState().switchTab("tab-1");
    let state = useEditor.getState();
    expect(state.activeTabId).toBe("tab-1");
    expect(state.grid).toBe(initialGrid);
    expect(state.dirty).toBe(false);
    expect(state.past).toHaveLength(0);
    expect(state.results).toBeNull();
    expect(state.selectedId).toBeNull();

    useEditor.getState().switchTab(secondId);
    state = useEditor.getState();
    expect(state.activeTabId).toBe(secondId);
    expect(state.grid).toBe(editedSecondInStore);
    expect(state.grid.name).toBe("Second edited");
    expect(state.currentFileName).toBe("second.volt.json");
    expect(state.dirty).toBe(true);
    const first = state.tabs.find((tab) => tab.id === "tab-1");
    expect(first?.grid).toBe(initialGrid);
  });

  it("switchTab with the same id is a no-op", () => {
    useEditor.getState().updateGrid(() => ({ ...initialGrid, name: "Changed" }));
    useEditor.getState().setResult(loadFlowResult);
    const before = useEditor.getState();
    useEditor.getState().switchTab("tab-1");
    const after = useEditor.getState();
    expect(after.grid).toBe(before.grid);
    expect(after.past).toBe(before.past);
    expect(after.results).toBe(loadFlowResult);
    expect(after.activeTabId).toBe("tab-1");
  });

  it("switchTab with an unknown id is a no-op", () => {
    const before = useEditor.getState();
    useEditor.getState().switchTab("tab-999");
    expect(useEditor.getState().grid).toBe(before.grid);
    expect(useEditor.getState().activeTabId).toBe("tab-1");
  });

  it("closeTab on the active tab activates the previous neighbour", () => {
    const secondId = useEditor.getState().openTab(secondGrid);
    const thirdId = useEditor.getState().openTab(thirdGrid);
    expect(useEditor.getState().activeTabId).toBe(thirdId);

    useEditor.getState().closeTab(thirdId);
    const state = useEditor.getState();
    expect(state.tabs).toHaveLength(2);
    expect(state.activeTabId).toBe(secondId);
    expect(state.grid).toBe(secondGrid);

    useEditor.getState().closeTab(secondId);
    expect(useEditor.getState().activeTabId).toBe("tab-1");
    expect(useEditor.getState().grid).toBe(initialGrid);
  });

  it("closeTab on the only tab is a no-op", () => {
    useEditor.getState().closeTab("tab-1");
    const state = useEditor.getState();
    expect(state.tabs).toHaveLength(1);
    expect(state.activeTabId).toBe("tab-1");
    expect(state.grid).toBe(initialGrid);
  });

  it("closeTab on an inactive tab keeps the active grid", () => {
    const secondId = useEditor.getState().openTab(secondGrid);
    const editedSecond = { ...secondGrid, name: "Kept" };
    useEditor.getState().updateGrid(() => editedSecond);
    const keptGrid = useEditor.getState().grid;

    useEditor.getState().closeTab("tab-1");
    const state = useEditor.getState();
    expect(state.tabs).toHaveLength(1);
    expect(state.activeTabId).toBe(secondId);
    expect(state.grid).toBe(keptGrid);
    expect(state.grid.name).toBe("Kept");
  });

  it("replaceGrid updates the active tab entry with grid, meta and dirty=false", () => {
    const loaded = { ...initialGrid, id: "grid-loaded", name: "Loaded" };
    useEditor.getState().updateGrid(() => ({ ...initialGrid, name: "Dirty before load" }));
    useEditor.getState().replaceGrid(loaded, {
      filePath: "C:\\jobs\\loaded.volt.json",
      fileName: "loaded.volt.json",
    });

    const state = useEditor.getState();
    expect(state.grid).toBe(loaded);
    expect(state.dirty).toBe(false);
    const active = state.tabs.find((tab) => tab.id === state.activeTabId);
    expect(active?.grid).toBe(loaded);
    expect(active?.filePath).toBe("C:\\jobs\\loaded.volt.json");
    expect(active?.fileName).toBe("loaded.volt.json");
    expect(active?.dirty).toBe(false);
  });
});
