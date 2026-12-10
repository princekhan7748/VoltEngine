"""Deterministic canvas layout for a VoltGrid.

Buses are ranked by descending nominal voltage: each distinct voltage
level gets a column at ``x = 100 + rank * 260`` and its buses, in
document order, are spread down the column with 110 units of spacing
starting at y=100.  Lines and transformers sit at the midpoint of
their endpoint buses, shifted by +/-35 in y according to the parity of
their index among all branches (lines first, then transformers).
Bus-attached elements (external grids, loads, generators, static
generators, storages, shunts and switches) sit 90 units to the right
of their host bus, staggered downwards by a per-bus counter times 45.
"""

from __future__ import annotations

from voltengine.cgm.models import Point, VoltGrid


def auto_layout(grid: VoltGrid) -> dict[str, dict[str, float]]:
    bus_position: dict[str, dict[str, float]] = {}
    levels = sorted({bus.vn_kv for bus in grid.buses}, reverse=True)
    rank_by_level = {level: rank for rank, level in enumerate(levels)}
    members_by_level: dict[float, list] = {level: [] for level in levels}
    for bus in grid.buses:
        members_by_level[bus.vn_kv].append(bus)
    for level, members in members_by_level.items():
        x = 100.0 + rank_by_level[level] * 260.0
        for index, bus in enumerate(members):
            bus_position[bus.id] = {"x": x, "y": 100.0 + index * 110.0}

    layout: dict[str, dict[str, float]] = {}
    for bus in grid.buses:
        layout[bus.id] = dict(bus_position[bus.id])

    branches: list[tuple[str, str, str]] = [
        (line.id, line.from_bus, line.to_bus) for line in grid.lines
    ]
    branches.extend(
        (trafo.id, trafo.hv_bus, trafo.lv_bus) for trafo in grid.transformers
    )
    for index, (element_id, first_bus, second_bus) in enumerate(branches):
        first = bus_position.get(first_bus, {"x": 100.0, "y": 100.0})
        second = bus_position.get(second_bus, {"x": 100.0, "y": 100.0})
        offset = 35.0 if index % 2 == 0 else -35.0
        layout[element_id] = {
            "x": (first["x"] + second["x"]) / 2.0,
            "y": (first["y"] + second["y"]) / 2.0 + offset,
        }

    attached_counter: dict[str, int] = {}

    def place_attached(element) -> None:
        host = bus_position.get(element.bus, {"x": 100.0, "y": 100.0})
        counter = attached_counter.get(element.bus, 0)
        attached_counter[element.bus] = counter + 1
        layout[element.id] = {
            "x": host["x"] + 90.0,
            "y": host["y"] + counter * 45.0,
        }

    for element in grid.external_grids:
        place_attached(element)
    for element in grid.loads:
        place_attached(element)
    for element in grid.static_generators:
        place_attached(element)
    for element in grid.generators:
        place_attached(element)
    for element in grid.storages:
        place_attached(element)
    for element in grid.shunts:
        place_attached(element)
    for element in grid.switches:
        place_attached(element)

    return layout


def _xy(position) -> tuple[float, float] | None:
    try:
        if isinstance(position, dict):
            return float(position["x"]), float(position["y"])
        return float(position.x), float(position.y)
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


def apply_layout(grid: VoltGrid, layout: dict) -> VoltGrid:
    for element in grid.all_elements():
        position = layout.get(element.id)
        if position is None:
            continue
        coordinates = _xy(position)
        if coordinates is None:
            continue
        x, y = coordinates
        element_layout = getattr(element, "layout", None)
        if element_layout is None:
            continue
        if hasattr(element_layout, "waypoints"):
            element_layout.waypoints = [Point(x=x, y=y)]
        elif hasattr(element_layout, "x"):
            element_layout.x = x
            element_layout.y = y
    return grid
