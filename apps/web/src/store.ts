import type { NodeChange } from "@xyflow/react";
import { create } from "zustand";
import sample from "../../../examples/factory_substation.volt.json";
import { applyFlowNodeChanges, type FlowNode, type Grid } from "./model/flow";
import type { StudyResults } from "./model/voltgrid";

type LogEntry = { time: string; level: "info" | "error" | "success"; text: string };
type FileMeta = { filePath?: string | null; fileName?: string | null };
export type Theme = "light" | "dark";
export type SymbolStyle = "iec" | "ieee";

export type WorkspaceTab = {
  id: string;
  grid: Grid;
  filePath: string | null;
  fileName: string | null;
  dirty: boolean;
};

let tabCounter = 1;

const THEME_KEY = "voltengine-theme";
const SYMBOLS_KEY = "voltengine-symbols";

function initialTheme(): Theme {
  try {
    return window.localStorage.getItem(THEME_KEY) === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

function initialSymbolStyle(): SymbolStyle {
  try {
    return window.localStorage.getItem(SYMBOLS_KEY) === "ieee" ? "ieee" : "iec";
  } catch {
    return "iec";
  }
}
type EditorState = {
  grid: Grid;
  results: StudyResults | null;
  resultKind: "load_flow" | "short_circuit" | null;
  selectedId: string | null;
  logs: LogEntry[];
  past: Grid[];
  future: Grid[];
  currentFilePath: string | null;
  currentFileName: string | null;
  dirty: boolean;
  updateGrid: (updater: (grid: Grid) => Grid) => void;
  applyNodeChanges: (changes: NodeChange<FlowNode>[]) => void;
  replaceGrid: (grid: Grid, meta?: FileMeta) => void;
  markSaved: (meta: { filePath: string | null; fileName: string }) => void;
  setResult: (result: StudyResults) => void;
  select: (id: string | null) => void;
  log: (level: LogEntry["level"], text: string) => void;
  undo: () => void;
  redo: () => void;
  theme: Theme;
  setTheme: (theme: Theme) => void;
  symbolStyle: SymbolStyle;
  setSymbolStyle: (style: SymbolStyle) => void;
  tabs: WorkspaceTab[];
  activeTabId: string;
  openTab: (grid: Grid, meta?: FileMeta) => string;
  switchTab: (id: string) => void;
  closeTab: (id: string) => void;
};

const initialGrid = sample as Grid;

function snapshot(state: EditorState): WorkspaceTab[] {
  return state.tabs.map((tab) =>
    tab.id === state.activeTabId
      ? { ...tab, grid: state.grid, filePath: state.currentFilePath, fileName: state.currentFileName, dirty: state.dirty }
      : tab,
  );
}

export const useEditor = create<EditorState>((set) => ({
  theme: initialTheme(),
  setTheme: (theme) => {
    try {
      window.localStorage.setItem(THEME_KEY, theme);
    } catch {
      // storage unavailable (private mode): theme applies for this session only
    }
    set({ theme });
  },
  symbolStyle: initialSymbolStyle(),
  setSymbolStyle: (symbolStyle) => {
    try {
      window.localStorage.setItem(SYMBOLS_KEY, symbolStyle);
    } catch {
      // storage unavailable (private mode): symbol style applies for this session only
    }
    set({ symbolStyle });
  },
  grid: initialGrid,
  results: null,
  resultKind: null,
  selectedId: null,
  logs: [{ time: new Date().toLocaleTimeString(), level: "info", text: "Factory substation model loaded." }],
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
  updateGrid: (updater) =>
    set((state) => {
      const next = updater(state.grid);
      if (next === state.grid) return state;
      return {
        grid: { ...next, results: {} },
        past: [...state.past.slice(-49), state.grid],
        future: [],
        results: null,
        resultKind: null,
        dirty: true,
      };
    }),
  applyNodeChanges: (changes) =>
    set((state) => {
      const next = applyFlowNodeChanges(state.grid, changes);
      if (next === state.grid) return state;
      return {
        grid: { ...next, results: {} },
        past: [...state.past.slice(-49), state.grid],
        future: [],
        results: null,
        resultKind: null,
        dirty: true,
      };
    }),
  replaceGrid: (grid, meta) =>
    set((state) => {
      const filePath = meta?.filePath ?? null;
      const fileName = meta?.fileName ?? null;
      return {
        grid,
        past: [...state.past.slice(-49), state.grid],
        future: [],
        results: null,
        resultKind: null,
        currentFilePath: filePath,
        currentFileName: fileName,
        dirty: false,
        tabs:
          state.tabs.length > 0
            ? state.tabs.map((tab) =>
                tab.id === state.activeTabId ? { ...tab, grid, filePath, fileName, dirty: false } : tab,
              )
            : state.tabs,
      };
    }),
  markSaved: (meta) =>
    set({
      currentFilePath: meta.filePath,
      currentFileName: meta.fileName,
      dirty: false,
    }),
  setResult: (result) =>
    set((state) => ({
      results: result,
      resultKind: result.study,
      grid: { ...state.grid, results: { ...state.grid.results, [result.study]: result } },
      // Results are embedded into the in-memory grid, so the on-disk file no
      // longer matches — the document must read as unsaved until the next save.
      dirty: true,
    })),
  select: (selectedId) => set({ selectedId }),
  log: (level, text) =>
    set((state) => ({
      logs: [...state.logs.slice(-199), { time: new Date().toLocaleTimeString(), level, text }],
    })),
  undo: () =>
    set((state) => {
      const previous = state.past[state.past.length - 1];
      return previous
        ? {
            grid: previous,
            past: state.past.slice(0, -1),
            future: [state.grid, ...state.future],
            results: null,
            resultKind: null,
            dirty: true,
          }
        : state;
    }),
  redo: () =>
    set((state) => {
      const next = state.future[0];
      return next
        ? {
            grid: next,
            past: [...state.past, state.grid],
            future: state.future.slice(1),
            results: null,
            resultKind: null,
            dirty: true,
          }
        : state;
    }),
  openTab: (grid, meta) => {
    tabCounter += 1;
    const id = `tab-${tabCounter}`;
    const newTab: WorkspaceTab = {
      id,
      grid,
      filePath: meta?.filePath ?? null,
      fileName: meta?.fileName ?? null,
      dirty: false,
    };
    set((state) => ({
      tabs: [...snapshot(state), newTab],
      activeTabId: id,
      grid,
      currentFilePath: newTab.filePath,
      currentFileName: newTab.fileName,
      dirty: false,
      results: null,
      resultKind: null,
      selectedId: null,
      past: [],
      future: [],
    }));
    return id;
  },
  switchTab: (id) =>
    set((state) => {
      if (id === state.activeTabId) return state;
      const tabs = snapshot(state);
      const target = tabs.find((tab) => tab.id === id);
      if (!target) return state;
      return {
        tabs,
        activeTabId: target.id,
        grid: target.grid,
        currentFilePath: target.filePath,
        currentFileName: target.fileName,
        dirty: target.dirty,
        results: null,
        resultKind: null,
        selectedId: null,
        past: [],
        future: [],
      };
    }),
  closeTab: (id) =>
    set((state) => {
      if (state.tabs.length <= 1) return state;
      const index = state.tabs.findIndex((tab) => tab.id === id);
      if (index < 0) return state;
      const wasActive = id === state.activeTabId;
      const tabs = (wasActive ? snapshot(state) : state.tabs).filter((tab) => tab.id !== id);
      if (!wasActive) {
        return { tabs };
      }
      const neighbour = index > 0 ? tabs[index - 1] : tabs[0];
      return {
        tabs,
        activeTabId: neighbour.id,
        grid: neighbour.grid,
        currentFilePath: neighbour.filePath,
        currentFileName: neighbour.fileName,
        dirty: neighbour.dirty,
        results: null,
        resultKind: null,
        selectedId: null,
        past: [],
        future: [],
      };
    }),
}));

