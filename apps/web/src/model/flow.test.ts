import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { addAnnotation, addLine, applyFlowNodeChanges, deleteElement, gridToFlow, setAnnotationText, type Grid } from "./flow";

const sample = JSON.parse(
  readFileSync(fileURLToPath(new URL("../../../../examples/factory_substation.volt.json", import.meta.url)), "utf8"),
) as Grid;

describe("flow model conversion", () => {
  it("round trips all example node positions and branch relationships", () => {
    const flow = gridToFlow(sample);
    expect(flow.nodes).toHaveLength(8);
    expect(flow.edges).toHaveLength(7);
    // Top-level dimensions feed the MiniMap, which ignores style-only sizing.
    expect(flow.nodes.find((item) => item.id === "bus-11kv")).toMatchObject({ width: 360, height: 64 });
    expect(flow.nodes.find((item) => item.id === "tr-1")).toMatchObject({ width: 116, height: 86 });
    expect(flow.nodes.find((item) => item.id === "bus-11kv")?.position).toEqual({ x: 400, y: 160 });
    expect(flow.edges.find((item) => item.id === "cbl-mcc")).toMatchObject({
      source: "bus-04kv",
      target: "bus-mcc",
    });
    const updated = applyFlowNodeChanges(sample, [
      { type: "position", id: "bus-11kv", position: { x: 420, y: 180 } },
    ]);
    expect(updated.buses?.find((item) => item.id === "bus-11kv")?.layout).toMatchObject({ x: 420, y: 180 });
  });

  it("stamps node subtypes used for glyph variants", () => {
    const flow = gridToFlow(sample);
    expect(flow.nodes.find((item) => item.id === "tr-1")?.data.subtype).toBe("2w");
    expect(flow.nodes.find((item) => item.id === "load-main")?.data.subtype).toBe("industrial");
    expect(flow.nodes.find((item) => item.id === "load-mcc")?.data.subtype).toBe("motor");
    expect(flow.nodes.find((item) => item.id === "pv-1")?.data.subtype).toBe("pv");
    // Sample buses carry no kind, so no subtype is stamped (rendered as busbars).
    expect(flow.nodes.find((item) => item.id === "bus-11kv")?.data.subtype).toBeUndefined();
    const withNodeBus: Grid = {
      ...sample,
      buses: (sample.buses ?? []).map((bus) => bus.id === "bus-mcc" ? { ...bus, kind: "node" as const } : bus),
    };
    expect(gridToFlow(withNodeBus).nodes.find((item) => item.id === "bus-mcc")?.data.subtype).toBe("node");
    // Switch kind rides on the connection edges that carry the switch.
    expect(flow.edges.find((item) => item.data?.switchId)?.data?.subtype).toBe("CB");
  });

  it("adds a line with usable electrical defaults between different buses", () => {
    const updated = addLine(sample, "bus-11kv", "bus-04kv");
    expect(updated.lines).toHaveLength((sample.lines ?? []).length + 1);
    expect(updated.lines?.at(-1)).toMatchObject({
      from_bus: "bus-11kv",
      to_bus: "bus-04kv",
      max_i_ka: 0.4,
    });
    expect(addLine(sample, "bus-11kv", "bus-11kv")).toBe(sample);
  });

  it("deleting a bus removes equipment, branches, and terminal switches that depend on it", () => {
    const updated = deleteElement(sample, "bus-04kv");
    expect(updated.buses?.some((item) => item.id === "bus-04kv")).toBe(false);
    expect(updated.transformers).toHaveLength(0);
    expect(updated.lines).toHaveLength(0);
    expect(updated.loads?.some((item) => item.bus === "bus-04kv")).toBe(false);
    expect(updated.switches?.some((item) => item.bus === "bus-04kv" || item.element === "tr-1")).toBe(false);
  });

  it("round trips annotations as draggable canvas nodes", () => {
    const withNote = addAnnotation(sample, { x: 130, y: 260 }, "Check cooler duty");
    expect(withNote.annotations).toHaveLength(1);
    const noteId = withNote.annotations?.[0].id ?? "";
    expect(noteId).toMatch(/^note-/);
    const flow = gridToFlow(withNote);
    expect(flow.nodes.find((item) => item.id === noteId)).toMatchObject({
      type: "annotation",
      width: 190,
      height: 64,
      position: { x: 130, y: 260 },
      data: { elementKind: "annotation", text: "Check cooler duty" },
    });
    const moved = applyFlowNodeChanges(withNote, [
      { type: "position", id: noteId, position: { x: 200, y: 300 } },
    ]);
    expect(moved.annotations?.[0]).toMatchObject({ x: 200, y: 300, text: "Check cooler duty" });
    const edited = setAnnotationText(moved, noteId, "Updated note");
    expect(edited.annotations?.[0].text).toBe("Updated note");
    const removed = deleteElement(edited, noteId);
    expect(removed.annotations).toHaveLength(0);
    expect(gridToFlow(sample).nodes.some((item) => item.type === "annotation")).toBe(false);
  });
});
