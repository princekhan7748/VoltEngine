"""Import pandapower tables into the canonical VoltGrid v1.0 model."""

from __future__ import annotations

import json
import math

import pandas as pd

from voltengine.cgm.models import (
    Bus,
    EdgeLayout,
    ExternalGrid,
    Generator,
    Line,
    Load,
    NodeLayout,
    Shunt,
    StaticGenerator,
    Storage,
    Switch,
    Transformer2W,
    VoltGrid,
)


def _value(row, name: str, default=None):
    """Return a meaningful table value, treating pandas NaN as absent."""
    value = row.get(name, default)
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return default
    return value


def _geo(row) -> tuple[float, float] | None:
    """Decode pandapower 3 bus.geo GeoJSON Point coordinates."""
    raw = _value(row, "geo")
    if not raw:
        return None
    try:
        geometry = json.loads(raw) if isinstance(raw, str) else raw
        coords = geometry.get("coordinates")
        if geometry.get("type") == "Point" and coords:
            return float(coords[0]), float(coords[1])
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return None


def from_pandapower(net, grid_id: str = "imported", name: str = "Imported network") -> VoltGrid:
    """Import supported pandapower elements without changing signed power data."""
    buses = []
    bus_ids = {}
    for position, (index, row) in enumerate(net.bus.iterrows()):
        ident = f"bus-{index}"
        bus_ids[index] = ident
        geo = _geo(row)
        if geo is None and hasattr(net, "bus_geodata") and index in net.bus_geodata.index:
            geo = (float(net.bus_geodata.loc[index, "x"]), float(net.bus_geodata.loc[index, "y"]))
        if geo is None:
            geo = ((position % 5) * 160.0, (position // 5) * 120.0)
        buses.append(
            Bus(
                id=ident,
                name=str(_value(row, "name", ident) or ident),
                vn_kv=float(row.vn_kv),
                in_service=bool(row.in_service),
                layout=NodeLayout(x=geo[0], y=geo[1]),
            )
        )

    def base(kind: str, index, row) -> dict:
        return {
            "id": f"{kind}-{index}",
            "name": str(_value(row, "name", "") or ""),
            "in_service": bool(_value(row, "in_service", True)),
        }

    external_grids = [
        ExternalGrid(
            **base("ext", i, row),
            bus=bus_ids[row.bus],
            vm_pu=float(row.vm_pu),
            va_degree=float(row.va_degree),
            s_sc_max_mva=_value(row, "s_sc_max_mva"),
            s_sc_min_mva=_value(row, "s_sc_min_mva"),
            rx_max=_value(row, "rx_max"),
            rx_min=_value(row, "rx_min"),
            x0x_max=_value(row, "x0x_max"),
            r0x0_max=_value(row, "r0x0_max"),
        )
        for i, row in net.ext_grid.iterrows()
    ]
    lines = [
        Line(
            **base("line", i, row),
            kind="overhead" if _value(row, "type") == "ol" else "cable",
            from_bus=bus_ids[row.from_bus],
            to_bus=bus_ids[row.to_bus],
            length_km=float(row.length_km),
            r_ohm_per_km=float(row.r_ohm_per_km),
            x_ohm_per_km=float(row.x_ohm_per_km),
            c_nf_per_km=float(row.c_nf_per_km),
            max_i_ka=float(row.max_i_ka),
            parallel=int(_value(row, "parallel", 1)),
            r0_ohm_per_km=_value(row, "r0_ohm_per_km"),
            x0_ohm_per_km=_value(row, "x0_ohm_per_km"),
            c0_nf_per_km=_value(row, "c0_nf_per_km"),
            endtemp_degree=_value(row, "endtemp_degree"),
        )
        for i, row in net.line.iterrows()
    ]
    transformers = [
        Transformer2W(
            **base("trafo", i, row),
            hv_bus=bus_ids[row.hv_bus],
            lv_bus=bus_ids[row.lv_bus],
            sn_mva=float(row.sn_mva),
            vn_hv_kv=float(row.vn_hv_kv),
            vn_lv_kv=float(row.vn_lv_kv),
            vk_percent=float(row.vk_percent),
            vkr_percent=float(row.vkr_percent),
            pfe_kw=float(_value(row, "pfe_kw", 0.0)),
            i0_percent=float(_value(row, "i0_percent", 0.0)),
            vector_group=str(_value(row, "vector_group", "Dyn11") or "Dyn11"),
            shift_degree=float(_value(row, "shift_degree", 0.0)),
            vk0_percent=_value(row, "vk0_percent"),
            vkr0_percent=_value(row, "vkr0_percent"),
            tap_side=_value(row, "tap_side", "hv"),
            tap_neutral=int(_value(row, "tap_neutral", 0)),
            tap_min=int(_value(row, "tap_min", 0)),
            tap_max=int(_value(row, "tap_max", 0)),
            tap_pos=int(_value(row, "tap_pos", 0)),
            tap_step_percent=float(_value(row, "tap_step_percent", 0.0)),
            parallel=int(_value(row, "parallel", 1)),
        )
        for i, row in net.trafo.iterrows()
    ]
    loads = [
        Load(
            **base("load", i, row),
            bus=bus_ids[row.bus],
            p_mw=float(row.p_mw),
            q_mvar=float(row.q_mvar),
            scaling=float(_value(row, "scaling", 1.0)),
        )
        for i, row in net.load.iterrows()
    ]
    static_generators = [
        StaticGenerator(
            **base("sgen", i, row),
            bus=bus_ids[row.bus],
            kind="pv",
            p_mw=float(row.p_mw),
            q_mvar=float(row.q_mvar),
            sn_mva=_value(row, "sn_mva"),
            k_sc=float(_value(row, "k", 1.2)),
            scaling=float(_value(row, "scaling", 1.0)),
        )
        for i, row in net.sgen.iterrows()
    ]
    generators = [
        Generator(
            **base("gen", i, row),
            bus=bus_ids[row.bus],
            p_mw=float(row.p_mw),
            vm_pu=float(row.vm_pu),
            sn_mva=max(float(_value(row, "sn_mva", 1.0)), 1e-9),
            vn_kv=_value(row, "vn_kv"),
            xdss_pu=_value(row, "xdss_pu"),
            rdss_ohm=_value(row, "rdss_ohm"),
            cos_phi=_value(row, "cos_phi"),
            min_q_mvar=_value(row, "min_q_mvar"),
            max_q_mvar=_value(row, "max_q_mvar"),
            slack=bool(_value(row, "slack", False)),
        )
        for i, row in net.gen.iterrows()
    ]
    storages = [
        Storage(
            **base("storage", i, row),
            bus=bus_ids[row.bus],
            p_mw=float(row.p_mw),
            max_e_mwh=max(float(_value(row, "max_e_mwh", 1.0)), 1e-9),
            soc_percent=float(_value(row, "soc_percent", 50.0)),
            sn_mva=_value(row, "sn_mva"),
        )
        for i, row in net.storage.iterrows()
    ]
    shunts = [
        Shunt(
            **base("shunt", i, row),
            bus=bus_ids[row.bus],
            q_mvar=float(row.q_mvar),
            p_mw=float(_value(row, "p_mw", 0.0)),
            vn_kv=_value(row, "vn_kv"),
        )
        for i, row in net.shunt.iterrows()
    ]

    line_ids = {line.id for line in lines}
    trafo_ids = {trafo.id for trafo in transformers}
    switches = []
    for i, row in net.switch.iterrows():
        kind = {"l": "line", "t": "transformer", "b": "bus"}.get(row.et)
        if kind is None:
            continue
        element_id = f"line-{row.element}" if kind == "line" else f"trafo-{row.element}"
        if kind == "bus":
            element_id = bus_ids.get(row.element, "")
        if (kind == "line" and element_id not in line_ids) or (
            kind == "transformer" and element_id not in trafo_ids
        ) or (kind == "bus" and not element_id):
            continue
        switches.append(
            Switch(
                **base("switch", i, row),
                kind=str(_value(row, "type", "CB") or "CB"),
                bus=bus_ids[row.bus],
                element_type=kind,
                element=element_id,
                closed=bool(row.closed),
            )
        )

    frequency = int(net.f_hz) if net.f_hz in (50, 60) else 50
    return VoltGrid(
        id=grid_id,
        name=name,
        frequency_hz=frequency,
        sn_mva=float(net.sn_mva),
        buses=buses,
        external_grids=external_grids,
        lines=lines,
        transformers=transformers,
        loads=loads,
        static_generators=static_generators,
        generators=generators,
        storages=storages,
        shunts=shunts,
        switches=switches,
    )
