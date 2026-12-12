/** Single-line-diagram export (C4): schematic SVG/PNG built from the same
 * layout the canvas uses (gridToFlow nodes/edges). Symbols are simplified
 * IEC-style glyphs; colours are fixed document colours (white background). */

import { gridToFlow, type Grid } from "./flow";

const INK = "#20262D";
const WIRE = "#53616D";
const ACCENT = "#0F6B54";
const MUTED = "#68737D";

function esc(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

type Box = { x: number; y: number; w: number; h: number };

function symbol(kind: string, box: Box, label: string): string {
  const cx = box.x + box.w / 2;
  const cy = box.y + box.h / 2;
  const text = (dy: number, content: string, size = 12, weight = 600, fill = INK) =>
    `<text x="${cx}" y="${cy + dy}" text-anchor="middle" font-size="${size}" font-weight="${weight}" fill="${fill}">${esc(content)}</text>`;
  switch (kind) {
    case "bus":
      return `<rect x="${box.x}" y="${cy - 5}" width="${box.w}" height="10" fill="${INK}"/>` +
        `<text x="${box.x}" y="${box.y + 14}" font-size="12" font-weight="650" fill="${INK}">${esc(label)}</text>`;
    case "transformer":
      return `<circle cx="${cx - 13}" cy="${cy}" r="24" fill="none" stroke="${INK}" stroke-width="2"/>` +
        `<circle cx="${cx + 13}" cy="${cy}" r="24" fill="none" stroke="${INK}" stroke-width="2"/>` +
        text(box.h / 2 + 16, label, 12, 600);
    case "external_grid":
      return `<circle cx="${cx}" cy="${cy}" r="26" fill="none" stroke="${ACCENT}" stroke-width="2.5"/>` +
        text(4, "EXT", 12, 700, ACCENT) + text(box.h / 2 + 16, label, 12, 600);
    case "generator":
      return `<circle cx="${cx}" cy="${cy}" r="26" fill="none" stroke="${INK}" stroke-width="2.5"/>` +
        text(5, "G", 15, 700) + text(box.h / 2 + 16, label, 12, 600);
    case "pv":
      return `<circle cx="${cx}" cy="${cy}" r="26" fill="none" stroke="${INK}" stroke-width="2.5"/>` +
        text(4, "~", 16, 700) + text(box.h / 2 + 16, label, 12, 600);
    case "storage":
      return `<rect x="${cx - 30}" y="${cy - 20}" width="60" height="40" fill="none" stroke="${INK}" stroke-width="2.5"/>` +
        text(4, "BESS", 12, 700) + text(box.h / 2 + 16, label, 12, 600);
    case "load":
      return `<path d="M ${cx - 24} ${cy - 18} L ${cx + 24} ${cy - 18} L ${cx} ${cy + 20} Z" fill="none" stroke="${INK}" stroke-width="2.5"/>` +
        `<line x1="${cx}" y1="${cy + 20}" x2="${cx}" y2="${cy + 30}" stroke="${INK}" stroke-width="2.5"/>` +
        text(box.h / 2 + 16, label, 12, 600);
    case "shunt":
      return `<rect x="${cx - 18}" y="${cy - 26}" width="36" height="34" fill="none" stroke="${INK}" stroke-width="2.5"/>` +
        `<line x1="${cx - 10}" y1="${cy - 14}" x2="${cx + 10}" y2="${cy - 14}" stroke="${INK}" stroke-width="2.5"/>` +
        `<line x1="${cx - 10}" y1="${cy - 4}" x2="${cx + 10}" y2="${cy - 4}" stroke="${INK}" stroke-width="2.5"/>` +
        text(box.h / 2 + 16, label, 12, 600);
    case "switch":
      return `<rect x="${cx - 22}" y="${cy - 12}" width="44" height="24" fill="#FFFFFF" stroke="${WIRE}" stroke-width="2"/>` +
        text(box.h / 2 + 16, label, 12, 600);
    case "annotation":
      return `<rect x="${box.x}" y="${box.y}" width="${box.w}" height="${box.h}" fill="#FFF8E6" stroke="${MUTED}" stroke-width="1.5" stroke-dasharray="6 4"/>` +
        `<text x="${box.x + 10}" y="${box.y + 22}" font-size="12" fill="${INK}">${esc(label)}</text>`;
    default:
      return `<rect x="${cx - 30}" y="${cy - 20}" width="60" height="40" fill="none" stroke="${INK}" stroke-width="2"/>` +
        text(box.h / 2 + 16, label, 12, 600);
  }
}

export type SldExport = { svg: string; width: number; height: number };

/** Build a standalone SLD SVG from the grid layout (same positions as the canvas). */
export function buildSldSvg(grid: Grid): SldExport {
  const { nodes, edges } = gridToFlow(grid);
  const boxes = new Map<string, Box & { kind: string; label: string }>();
  for (const node of nodes) {
    boxes.set(node.id, {
      x: node.position.x,
      y: node.position.y,
      w: Number(node.width ?? node.style?.width ?? 116),
      h: Number(node.height ?? node.style?.height ?? 86),
      kind: String(node.data.elementKind),
      label: String(node.data.label ?? node.id),
    });
  }
  const anchor = (id: string, side: "bottom" | "top") => {
    const box = boxes.get(id);
    if (!box) return null;
    return { x: box.x + box.w / 2, y: side === "bottom" ? box.y + box.h : box.y };
  };
  const parts: string[] = [];
  for (const edge of edges) {
    const source = boxes.get(edge.source);
    const from = anchor(edge.source, source?.kind === "bus" ? "bottom" : "top");
    const to = anchor(edge.target, "top");
    if (!from || !to) continue;
    parts.push(`<line x1="${from.x}" y1="${from.y}" x2="${to.x}" y2="${to.y}" stroke="${WIRE}" stroke-width="2"/>`);
    if (edge.data?.elementKind === "line" && edge.data.label) {
      const mx = (from.x + to.x) / 2;
      const my = (from.y + to.y) / 2;
      parts.push(`<text x="${mx + 6}" y="${my - 4}" font-size="12" fill="${MUTED}">${esc(String(edge.data.label))}</text>`);
    }
  }
  for (const [id, box] of boxes) {
    parts.push(symbol(box.kind, box, box.label || id));
  }
  const pad = 48;
  const minX = Math.min(0, ...[...boxes.values()].map((b) => b.x)) - pad;
  const minY = Math.min(0, ...[...boxes.values()].map((b) => b.y)) - pad;
  const maxX = Math.max(800, ...[...boxes.values()].map((b) => b.x + b.w)) + pad;
  const maxY = Math.max(500, ...[...boxes.values()].map((b) => b.y + b.h)) + pad;
  const width = Math.round(maxX - minX);
  const height = Math.round(maxY - minY);
  const title = grid.name || grid.id;
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="${minX} ${minY} ${width} ${height}" font-family="Segoe UI, Arial, sans-serif">` +
    `<rect x="${minX}" y="${minY}" width="${width}" height="${height}" fill="#FFFFFF"/>` +
    `<text x="${minX + 16}" y="${minY + 30}" font-size="16" font-weight="700" fill="${INK}">${esc(title)} — Single-line diagram</text>` +
    `<text x="${minX + 16}" y="${minY + 50}" font-size="12" fill="${MUTED}">VoltEngine export · ${nodes.length} nodes · ${edges.length} connections</text>` +
    parts.join("") +
    "</svg>";
  return { svg, width, height };
}

/** Rasterise an SVG string to a PNG blob (2x by default). */
export function svgToPngBlob(svg: string, width: number, height: number, scale = 2): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml;charset=utf-8" }));
    const image = new Image();
    image.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(width * scale);
      canvas.height = Math.round(height * scale);
      const context = canvas.getContext("2d");
      if (!context) {
        URL.revokeObjectURL(url);
        reject(new Error("Canvas 2D context unavailable"));
        return;
      }
      context.fillStyle = "#FFFFFF";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("PNG encoding failed"))), "image/png");
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("SVG rasterisation failed"));
    };
    image.src = url;
  });
}
