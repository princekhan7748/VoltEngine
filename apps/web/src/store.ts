import type { NodeChange } from "@xyflow/react";
import { create } from "zustand";
import sample from "../../../examples/factory_substation.volt.json";
import { applyFlowNodeChanges, type FlowNode, type Grid } from "./model/flow";
import type { StudyResults } from "./model/voltgrid";

type LogEntry = { time: string; level: "info" | "error" | "success"; text: string };
type FileMeta = { filePath?: string | null; fileName?: string | null };
export type Theme = "light" | "dark";

const THEME_KEY = "voltengine-theme";

function initialTheme(): Theme {
  try {
    return window.localStorage.getItem(THEME_KEY) === "dark" ? "dark" : "light";
  } catch {
    return "light";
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
};

const initialGrid = sample as Grid;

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
    set((state) => ({
      grid,
      past: [...state.past.slice(-49), state.grid],
      future: [],
      results: null,
      resultKind: null,
      currentFilePath: meta?.filePath ?? null,
      currentFileName: meta?.fileName ?? null,
      dirty: false,
    })),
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
}));

