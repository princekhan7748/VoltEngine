"""Vector SLD PDF export (C4 remainder).

Draws the single-line diagram from VoltGrid layout coordinates with
reportlab (pure-Python, already bundled via xhtml2pdf): bus bars,
transformer/generator/PV/BESS/load/shunt/switch glyphs, connection
lines with optional line labels, annotations, an optional title block,
theme-aware colours (``light``/``dark``) and optional load-flow result
overlays (bus voltage p.u., branch loading %) taken from
``grid.results["load_flow"]`` when present.
"""

from __future__ import annotations

import io
import textwrap

from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.pdfgen import canvas

from voltengine.cgm.models import VoltGrid

_THEMES = {
    "light": {
        "bg": "#FCFDFE", "ink": "#20262D", "wire": "#53616D",
        "accent": "#0F6B54", "muted": "#68737D", "fill": "#FFFFFF",
    },
    "dark": {
        "bg": "#11171C", "ink": "#E9EFF4", "wire": "#8FA3B0",
        "accent": "#63D6AB", "muted": "#9FB3C0", "fill": "#182026",
    },
}

_NODE_W = 116.0
_NODE_H = 86.0
_BUS_H = 64.0


def _label(el) -> str:
    return (getattr(el, "name", "") or "").strip() or el.id


def _collect_nodes(grid: VoltGrid) -> dict[str, dict]:
    nodes: dict[str, dict] = {}
    for bus in grid.buses:
        nodes[bus.id] = {
            "kind": "bus", "el": bus, "x": bus.layout.x, "y": bus.layout.y,
            "w": float(bus.layout.width or 180.0), "h": _BUS_H,
        }
    groups = [
        ("external_grid", grid.external_grids),
        ("transformer", grid.transformers),
        ("load", grid.loads),
        ("generator", grid.generators),
        ("storage", grid.storages),
        ("shunt", grid.shunts),
        ("switch", grid.switches),
    ]
    for kind, elements in groups:
        for el in elements:
            layout = getattr(el, "layout", None)
            x = getattr(layout, "x", 0.0) or 0.0
            y = getattr(layout, "y", 0.0) or 0.0
            nodes[el.id] = {"kind": kind, "el": el, "x": float(x), "y": float(y), "w": _NODE_W, "h": _NODE_H}
    for sg in grid.static_generators:
        nodes[sg.id] = {
            "kind": "pv", "el": sg, "x": float(sg.layout.x or 0.0), "y": float(sg.layout.y or 0.0),
            "w": _NODE_W, "h": _NODE_H,
        }
    for ann in grid.annotations:
        nodes[ann.id] = {
            "kind": "annotation", "el": ann, "x": float(ann.x), "y": float(ann.y),
            "w": 190.0, "h": 64.0,
        }
    return nodes


def _edges(grid: VoltGrid) -> list[tuple[str, str, str, str]]:
    edges: list[tuple[str, str, str, str]] = []
    for line in grid.lines:
        edges.append((line.id, line.from_bus, line.to_bus, line.name or line.id))
    for trafo in grid.transformers:
        edges.append((trafo.id, trafo.hv_bus, trafo.id, ""))
        edges.append((trafo.id, trafo.id, trafo.lv_bus, ""))
    attach = [
        *grid.loads, *grid.external_grids, *grid.generators,
        *grid.static_generators, *grid.storages, *grid.shunts,
    ]
    for el in attach:
        edges.append((el.id, el.bus, el.id, ""))
    for sw in grid.switches:
        if sw.element_type in ("line", "transformer"):
            edges.append((sw.id, sw.bus, sw.element, ""))
        else:
            edges.append((sw.id, sw.bus, sw.element, ""))
    return edges


def render_sld_pdf(grid: VoltGrid, theme: str = "light", overlay: bool = False) -> bytes:
    """Render the SLD as a vector PDF (bytes)."""
    palette = _THEMES.get(theme, _THEMES["light"])
    nodes = _collect_nodes(grid)
    if not nodes:
        raise ValueError("Grid has no elements to draw.")
    edges = _edges(grid)

    pad = 48.0
    min_x = min(0.0, *(n["x"] for n in nodes.values())) - pad
    min_y = min(0.0, *(n["y"] for n in nodes.values())) - pad
    max_x = max(800.0, *(n["x"] + n["w"] for n in nodes.values())) + pad
    max_y = max(500.0, *(n["y"] + n["h"] for n in nodes.values())) + pad
    content_w, content_h = max_x - min_x, max_y - min_y

    margin = 36.0
    page_w, page_h = landscape(A4)
    scale = min((page_w - 2 * margin) / content_w, (page_h - 2 * margin) / content_h)
    if scale < 0.25:  # very large diagrams get A3
        page_w, page_h = landscape(A3)
        scale = min((page_w - 2 * margin) / content_w, (page_h - 2 * margin) / content_h)

    def X(x: float) -> float:
        return margin + (x - min_x) * scale

    def Y(y: float) -> float:
        return page_h - margin - (y - min_y) * scale

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_w, page_h))
    c.setTitle(f"{grid.name or grid.id} — Single-line diagram")
    c.setFillColor(palette["bg"])
    c.rect(0, 0, page_w, page_h, stroke=0, fill=1)

    ink, wire, accent, muted = palette["ink"], palette["wire"], palette["accent"], palette["muted"]

    # Title block (top-left, document colours).
    c.setFillColor(ink)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(margin, page_h - 22, f"{grid.name or grid.id} — Single-line diagram")
    c.setFillColor(muted)
    c.setFont("Helvetica", 9)
    c.drawString(
        margin,
        page_h - 36,
        f"VoltEngine export · {len(nodes)} nodes · {len(edges)} connections"
        + (" · with load-flow overlays" if overlay else ""),
    )

    # Edges first (under symbols).
    c.setStrokeColor(wire)
    c.setLineWidth(1.2)
    results = (grid.results or {}).get("load_flow") if overlay else None
    branch_results = {}
    if results is not None:
        branch_results = {**getattr(results, "lines", {}), **getattr(results, "transformers", {})}
    for edge_id, a_id, b_id, label in edges:
        na, nb = nodes.get(a_id), nodes.get(b_id)
        if na is None or nb is None:
            continue
        # Ports: bus bottom-centre <-> element nearest edge centre.
        ax = na["x"] + na["w"] / 2
        ay = na["y"] + na["h"] if na["kind"] == "bus" else na["y"] + na["h"] / 2
        bx = nb["x"] + nb["w"] / 2
        by = nb["y"] if nb["kind"] != "bus" else nb["y"] + nb["h"] / 2
        if nb["kind"] == "bus":
            by = nb["y"] + nb["h"] / 2
        c.line(X(ax), Y(ay), X(bx), Y(by))
        if label:
            c.setFillColor(muted)
            c.setFont("Helvetica", 8)
            c.drawString(X((ax + bx) / 2) + 4, Y((ay + by) / 2) - 3, label)
            c.setStrokeColor(wire)
        row = branch_results.get(edge_id)
        if row is not None and getattr(row, "loading_percent", None) is not None:
            c.setFillColor(accent)
            c.setFont("Helvetica", 8)
            c.drawString(X((ax + bx) / 2) + 4, Y((ay + by) / 2) + 8, f"{row.loading_percent:.0f}%")
            c.setStrokeColor(wire)

    bus_results = getattr(results, "buses", {}) if results is not None else {}
    for node in nodes.values():
        kind, el = node["kind"], node["el"]
        x0, y0 = X(node["x"]), Y(node["y"] + node["h"])
        w, h = node["w"] * scale, node["h"] * scale
        cx, cy = x0 + w / 2, y0 + h / 2
        label = _label(el)
        fs = max(6.5, min(11.0, 12 * scale))
        c.setStrokeColor(ink)
        c.setFillColor(ink)
        if kind == "bus":
            bar_h = max(3.0, 8 * scale)
            c.rect(x0, cy - bar_h / 2, w, bar_h, stroke=0, fill=1)
            c.setFont("Helvetica-Bold", fs)
            c.drawString(x0, Y(node["y"]) + 2, label)
            c.setFillColor(muted)
            c.setFont("Helvetica", fs)
            c.drawString(x0, Y(node["y"]) - fs - 1, f"{el.vn_kv:g} kV")
            row = bus_results.get(el.id)
            if row is not None:
                c.setFillColor(accent)
                c.drawString(x0, Y(node["y"]) - 2 * fs - 2, f"{row.vm_pu:.2f} pu")
            continue
        if kind == "annotation":
            c.setStrokeColor(muted)
            c.setFillColor(palette["fill"])
            c.setDash(4, 3)
            c.rect(x0, y0, w, h, stroke=1, fill=1)
            c.setDash()
            c.setFillColor(ink)
            c.setFont("Helvetica", fs)
            ty = y0 + h - fs - 4
            for line in textwrap.wrap(el.text or "", width=28)[:3]:
                c.drawString(x0 + 6, ty, line)
                ty -= fs + 2
            continue

        c.setLineWidth(1.4)
        if kind == "transformer":
            r = max(10.0, 24 * scale)
            c.circle(cx - r * 0.55, cy, r, stroke=1, fill=0)
            c.circle(cx + r * 0.55, cy, r, stroke=1, fill=0)
        elif kind == "external_grid":
            c.setStrokeColor(accent)
            c.circle(cx, cy, max(10.0, 26 * scale), stroke=1, fill=0)
            c.setFillColor(accent)
            c.setFont("Helvetica-Bold", fs)
            c.drawCentredString(cx, cy - fs / 3, "EXT")
        elif kind in ("generator", "pv"):
            c.circle(cx, cy, max(10.0, 26 * scale), stroke=1, fill=0)
            c.setFont("Helvetica-Bold", fs + 1)
            c.drawCentredString(cx, cy - fs / 3, "G" if kind == "generator" else "~")
        elif kind == "storage":
            c.rect(cx - 30 * scale, cy - 20 * scale, 60 * scale, 40 * scale, stroke=1, fill=0)
            c.setFont("Helvetica-Bold", fs)
            c.drawCentredString(cx, cy - fs / 3, "BESS")
        elif kind == "load":
            p = c.beginPath()
            p.moveTo(cx - 24 * scale, cy + 18 * scale)
            p.lineTo(cx + 24 * scale, cy + 18 * scale)
            p.lineTo(cx, cy - 20 * scale)
            p.close()
            c.drawPath(p, stroke=1, fill=0)
        elif kind == "shunt":
            c.rect(cx - 18 * scale, cy - 17 * scale, 36 * scale, 34 * scale, stroke=1, fill=0)
        elif kind == "switch":
            c.rect(cx - 22 * scale, cy - 12 * scale, 44 * scale, 24 * scale, stroke=1, fill=0)
        else:
            c.rect(cx - 30 * scale, cy - 20 * scale, 60 * scale, 40 * scale, stroke=1, fill=0)
        c.setFillColor(ink)
        c.setFont("Helvetica-Bold", fs)
        c.drawCentredString(cx, y0 - fs - 2, label)

    c.setFillColor(muted)
    c.setFont("Helvetica", 8)
    c.drawString(margin, 20, "VoltEngine · vector SLD export (PDF) · schematic — not to scale")
    c.showPage()
    c.save()
    return buf.getvalue()
