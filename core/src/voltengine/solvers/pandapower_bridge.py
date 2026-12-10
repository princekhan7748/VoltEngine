"""Translate the frozen VoltGrid model to pandapower's electrical tables."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandapower as pp

from voltengine.cgm.models import VoltGrid


@dataclass
class IdMap:
    """Stable mapping between VoltGrid identifiers and pandapower table rows."""

    forward: dict[str, tuple[str, int]] = field(default_factory=dict)
    reverse: dict[tuple[str, int], str] = field(default_factory=dict)

    def add(self, ident: str, table: str, index: int) -> None:
        ref = (table, int(index))
        self.forward[ident] = ref
        self.reverse[ref] = ident

    def pp_ref(self, ident: str) -> int:
        return self.forward[ident][1]

    def volt_ref(self, table: str, index: int) -> str | None:
        return self.reverse.get((table, int(index)))


def to_pandapower(grid: VoltGrid):
    """Build an equivalent pandapower network, preserving equipment parameters."""
    net = pp.create_empty_network(f_hz=grid.frequency_hz, sn_mva=grid.sn_mva)
    ids = IdMap()

    def record(ident: str, table: str, index: int) -> int:
        ids.add(ident, table, index)
        return index

    for bus in grid.buses:
        index = pp.create_bus(
            net, vn_kv=bus.vn_kv, name=bus.name, in_service=bus.in_service
        )
        record(bus.id, "bus", index)

    for source in grid.external_grids:
        index = pp.create_ext_grid(
            net,
            bus=ids.pp_ref(source.bus),
            vm_pu=source.vm_pu,
            va_degree=source.va_degree,
            name=source.name,
            in_service=source.in_service,
            s_sc_max_mva=source.s_sc_max_mva,
            s_sc_min_mva=source.s_sc_min_mva,
            rx_max=source.rx_max,
            rx_min=source.rx_min,
            x0x_max=source.x0x_max,
            r0x0_max=source.r0x0_max,
        )
        record(source.id, "ext_grid", index)

    for line in grid.lines:
        params = dict(
            net=net,
            from_bus=ids.pp_ref(line.from_bus),
            to_bus=ids.pp_ref(line.to_bus),
            length_km=line.length_km,
            r_ohm_per_km=line.r_ohm_per_km,
            x_ohm_per_km=line.x_ohm_per_km,
            c_nf_per_km=line.c_nf_per_km,
            max_i_ka=line.max_i_ka,
            name=line.name,
            in_service=line.in_service,
            parallel=line.parallel,
        )
        for field_name in (
            "r0_ohm_per_km",
            "x0_ohm_per_km",
            "c0_nf_per_km",
            "endtemp_degree",
        ):
            value = getattr(line, field_name)
            if value is not None:
                params[field_name] = value
        index = pp.create_line_from_parameters(**params)
        record(line.id, "line", index)

    for trafo in grid.transformers:
        params = dict(
            net=net,
            hv_bus=ids.pp_ref(trafo.hv_bus),
            lv_bus=ids.pp_ref(trafo.lv_bus),
            sn_mva=trafo.sn_mva,
            vn_hv_kv=trafo.vn_hv_kv,
            vn_lv_kv=trafo.vn_lv_kv,
            vkr_percent=trafo.vkr_percent,
            vk_percent=trafo.vk_percent,
            pfe_kw=trafo.pfe_kw,
            i0_percent=trafo.i0_percent,
            shift_degree=trafo.shift_degree,
            tap_side=trafo.tap_side,
            tap_neutral=trafo.tap_neutral,
            tap_min=trafo.tap_min,
            tap_max=trafo.tap_max,
            tap_pos=trafo.tap_pos,
            tap_step_percent=trafo.tap_step_percent,
            tap_changer_type="Ratio" if trafo.tap_step_percent > 0 else None,
            name=trafo.name,
            in_service=trafo.in_service,
            parallel=trafo.parallel,
            vector_group=trafo.vector_group,
        )
        if trafo.vk0_percent is not None:
            params["vk0_percent"] = trafo.vk0_percent
        if trafo.vkr0_percent is not None:
            params["vkr0_percent"] = trafo.vkr0_percent
        if trafo.vk0_percent is not None:
            # pandapower IEC 60909 zero-sequence transformer modelling needs the
            # magnetizing data and the zero-sequence HV partition in addition to
            # vk0/vkr0. The CGM carries none of them, so apply pandapower's
            # documented defaults (mag0_percent=100, mag0_rx=0, si0_hv_partial=0.9).
            # Zero-sequence calculation also requires the vector group without the
            # clock-number phase shift; the shift is carried in shift_degree.
            params["mag0_percent"] = 100.0
            params["mag0_rx"] = 0.0
            params["si0_hv_partial"] = 0.9
            params["vector_group"] = trafo.vector_group.rstrip("0123456789") or trafo.vector_group
        index = pp.create_transformer_from_parameters(**params)
        record(trafo.id, "trafo", index)

    for load in grid.loads:
        index = pp.create_load(
            net,
            bus=ids.pp_ref(load.bus),
            p_mw=load.p_mw,
            q_mvar=load.q_mvar,
            scaling=load.scaling,
            name=load.name,
            in_service=load.in_service,
        )
        record(load.id, "load", index)

    for generator in grid.static_generators:
        index = pp.create_sgen(
            net,
            bus=ids.pp_ref(generator.bus),
            p_mw=generator.p_mw,
            q_mvar=generator.q_mvar,
            name=generator.name,
            in_service=generator.in_service,
            sn_mva=generator.sn_mva,
            k=generator.k_sc,
            generator_type="current_source",
            scaling=generator.scaling,
        )
        record(generator.id, "sgen", index)

    for generator in grid.generators:
        index = pp.create_gen(
            net,
            bus=ids.pp_ref(generator.bus),
            p_mw=generator.p_mw,
            vm_pu=generator.vm_pu,
            sn_mva=generator.sn_mva,
            min_q_mvar=generator.min_q_mvar,
            max_q_mvar=generator.max_q_mvar,
            name=generator.name,
            in_service=generator.in_service,
            slack=generator.slack,
            vn_kv=generator.vn_kv,
            xdss_pu=generator.xdss_pu,
            rdss_ohm=generator.rdss_ohm,
            cos_phi=generator.cos_phi,
        )
        record(generator.id, "gen", index)

    for storage in grid.storages:
        index = pp.create_storage(
            net,
            bus=ids.pp_ref(storage.bus),
            p_mw=storage.p_mw,
            max_e_mwh=storage.max_e_mwh,
            soc_percent=storage.soc_percent,
            sn_mva=storage.sn_mva,
            name=storage.name,
            in_service=storage.in_service,
        )
        record(storage.id, "storage", index)

    for shunt in grid.shunts:
        index = pp.create_shunt(
            net,
            bus=ids.pp_ref(shunt.bus),
            q_mvar=shunt.q_mvar,
            p_mw=shunt.p_mw,
            vn_kv=shunt.vn_kv,
            name=shunt.name,
            in_service=shunt.in_service,
        )
        record(shunt.id, "shunt", index)

    element_type = {"line": "l", "transformer": "t", "bus": "b"}
    for switch in grid.switches:
        index = pp.create_switch(
            net,
            bus=ids.pp_ref(switch.bus),
            element=ids.pp_ref(switch.element),
            et=element_type[switch.element_type],
            closed=switch.closed,
            type=switch.kind,
            name=switch.name,
        )
        record(switch.id, "switch", index)

    return net, ids
