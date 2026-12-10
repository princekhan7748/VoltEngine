"""Area summary utilities for VoltGrid."""

from __future__ import annotations

from voltengine.cgm.models import VoltGrid, StudyResults


def area_summary(
    grid: VoltGrid,
    load_flow_result: StudyResults,
    areas: dict[str, list[str]],
) -> dict[str, dict]:
    """Summarize loads, generation, and bus counts per area.

    Args:
        grid: The grid model.
        load_flow_result: Results from a converged load flow.
        areas: Mapping of area name -> list of bus IDs belonging to that area.

    Returns:
        Dict mapping area name to summary dict with keys:
        - buses: list of bus IDs in the area
        - bus_count: number of buses
        - load_mw: sum of in-service load p_mw in area
        - load_mvar: sum of in-service load q_mvar in area
        - generation_mw: sum of in-service generator + static_generator p_mw in area
        - storage_mw: sum of in-service storage p_mw in area
        - line_count: number of in-service lines with both ends in area
        - transformer_count: number of in-service transformers with both ends in area

    Raises:
        ValueError: If any area references unknown bus IDs.
    """
    all_bus_ids = grid.bus_ids()
    for area_name, bus_list in areas.items():
        unknown = set(bus_list) - all_bus_ids
        if unknown:
            raise ValueError(f"Area {area_name!r} references unknown bus IDs: {sorted(unknown)}")

    bus_to_area = {}
    for area_name, bus_list in areas.items():
        for bus_id in bus_list:
            bus_to_area[bus_id] = area_name

    load_mw = {name: 0.0 for name in areas}
    load_mvar = {name: 0.0 for name in areas}
    generation_mw = {name: 0.0 for name in areas}
    storage_mw = {name: 0.0 for name in areas}
    bus_count = {name: 0 for name in areas}
    line_count = {name: 0 for name in areas}
    transformer_count = {name: 0 for name in areas}

    for bus in grid.buses:
        area = bus_to_area.get(bus.id)
        if area is not None:
            bus_count[area] += 1

    for load in grid.loads:
        if not load.in_service:
            continue
        area = bus_to_area.get(load.bus)
        if area is not None:
            load_mw[area] += load.p_mw
            load_mvar[area] += load.q_mvar

    for gen in grid.generators:
        if not gen.in_service:
            continue
        area = bus_to_area.get(gen.bus)
        if area is not None:
            generation_mw[area] += gen.p_mw

    for sgen in grid.static_generators:
        if not sgen.in_service:
            continue
        area = bus_to_area.get(sgen.bus)
        if area is not None:
            generation_mw[area] += sgen.p_mw

    for storage in grid.storages:
        if not storage.in_service:
            continue
        area = bus_to_area.get(storage.bus)
        if area is not None:
            storage_mw[area] += storage.p_mw

    for line in grid.lines:
        if not line.in_service:
            continue
        from_area = bus_to_area.get(line.from_bus)
        to_area = bus_to_area.get(line.to_bus)
        if from_area is not None and from_area == to_area:
            line_count[from_area] += 1

    for trafo in grid.transformers:
        if not trafo.in_service:
            continue
        hv_area = bus_to_area.get(trafo.hv_bus)
        lv_area = bus_to_area.get(trafo.lv_bus)
        if hv_area is not None and hv_area == lv_area:
            transformer_count[hv_area] += 1

    result = {}
    for area_name in areas:
        result[area_name] = {
            "buses": [bus.id for bus in grid.buses if bus_to_area.get(bus.id) == area_name],
            "bus_count": bus_count[area_name],
            "load_mw": load_mw[area_name],
            "load_mvar": load_mvar[area_name],
            "generation_mw": generation_mw[area_name],
            "storage_mw": storage_mw[area_name],
            "line_count": line_count[area_name],
            "transformer_count": transformer_count[area_name],
        }
    return result
