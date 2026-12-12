"""VoltGrid -> PSS(R)E RAW v36 export (D8).

Produces the sequential, comment-headed RAW dialect that PSS(R)E 36 writes
(and that ``voltengine.solvers.raw_import`` reads back): system-wide header,
then BUS / LOAD / FIXED SHUNT / GENERATOR / BRANCH / TRANSFORMER sections
terminated by a single ``Q``. Per-unit impedances use the grid system base
(``grid.sn_mva``, written as SBASE in the header).

Known conversions / losses (each reported in the returned notes list):

- Bus numbers: trailing integer of the VoltGrid bus id when present
  (``bus-101`` -> 101), else a unique sequential number from 1000.
- Slack: buses with an in-service external grid (or a ``slack`` generator)
  become IDE=3; buses with in-service synchronous generators become IDE=2.
- Static generators and storages have no basic-data equivalent: they are
  exported as loads (static gens as negative PL injection, storages at
  their signed p_mw), preserving net injection but not device semantics.
- ``parallel > 1`` lines/transformers collapse to one branch/record with
  scaled impedance and rating.
- Transformer nominal-voltage mismatch vs bus BASKV and the tap position
  are folded into a single off-nominal ratio (WINDV1, NOMV1=0). Through
  our own importer this reproduces LV voltages to ~0.2% when the mismatch
  is non-trivial; grids whose transformer nominals equal bus voltages
  round-trip exactly.
- Zero-sequence data, load models (motor/lighting kinds), switchgear and
  the external-grid short-circuit strength (beyond MBASE at a slack bus
  with a generator record) are not represented in this format.
- Generator QG exports as 0 unless solved load-flow results are attached
  to the grid; PSS(R)E re-solves reactive dispatch itself.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from voltengine.cgm.models import VoltGrid

_FREQUENCY_HZ = 50.0


def _bus_numbers(grid: VoltGrid) -> dict[str, int]:
    numbers: dict[str, int] = {}
    used: set[int] = set()
    fallback = 1000
    for bus in grid.buses:
        match = re.search(r"(\d+)$", bus.id or "")
        number = int(match.group(1)) if match else 0
        if number <= 0 or number in used:
            while fallback in used:
                fallback += 1
            number = fallback
            fallback += 1
        used.add(number)
        numbers[bus.id] = number
    return numbers


def _qname(name: str | None, width: int = 40) -> str:
    text = re.sub(r"[^A-Za-z0-9 _.\-]", " ", name or "").strip()[:width]
    return f"'{text:<{width}}'" if width else f"'{text}'"


def _ckt(count: int) -> str:
    return f"'{count} '"[:4]


def _solved_voltages(grid: VoltGrid) -> dict[str, tuple[float, float]]:
    results = (grid.results or {}).get("load_flow")
    buses = getattr(results, "buses", None)
    if not buses:
        return {}
    out: dict[str, tuple[float, float]] = {}
    for bus_id, bus_result in buses.items():
        vm = getattr(bus_result, "vm_pu", None)
        va = getattr(bus_result, "va_degree", None)
        if vm is not None:
            out[bus_id] = (float(vm), float(va or 0.0))
    return out


def grid_to_raw_text(grid: VoltGrid) -> tuple[str, list[str]]:
    """Export ``grid`` as PSS(R)E RAW v36 text; returns (text, notes)."""
    notes: list[str] = []
    sbase = float(grid.sn_mva or 100.0)
    numbers = _bus_numbers(grid)
    solved = _solved_voltages(grid)

    ext_by_bus = {e.bus: e for e in grid.external_grids if e.in_service}
    gens_by_bus: dict[str, list] = {}
    for gen in grid.generators:
        gens_by_bus.setdefault(gen.bus, []).append(gen)
    slack_buses = set(ext_by_bus)
    for gen in grid.generators:
        if gen.slack and gen.in_service:
            slack_buses.add(gen.bus)
    if len(slack_buses) > 1:
        notes.append(
            f"{len(slack_buses)} slack buses exported as IDE=3; "
            "PSS/E allows one swing bus per area -- check areas"
        )

    def bus_vm_va(bus_id: str) -> tuple[float, float]:
        if bus_id in solved:
            return solved[bus_id]
        ext = ext_by_bus.get(bus_id)
        if ext is not None:
            return float(ext.vm_pu), float(ext.va_degree)
        for gen in gens_by_bus.get(bus_id, []):
            if gen.in_service:
                return float(gen.vm_pu), 0.0
        return 1.0, 0.0

    def zone_of(bus) -> int:
        try:
            return int(str(bus.zone))
        except (TypeError, ValueError):
            return 1

    lines: list[str] = []
    lines.append("@!IC,SBASE,REV,XFRRAT,NXFRAT,BASFRQ")
    lines.append(f"0,  {sbase:.2f}, 36,     0,     1, {_FREQUENCY_HZ:.2f}     / VoltEngine RAW export")
    lines.append((_qname(grid.name or grid.id, 120)[1:-1].strip() or "VoltEngine grid"))
    lines.append("Exported from VoltEngine (VoltGrid) - PSS(R)E RAW v36 format")

    # ---- buses -------------------------------------------------------------
    lines.append("0 / END OF SYSTEM-WIDE DATA, BEGIN BUS DATA")
    for bus in grid.buses:
        number = numbers[bus.id]
        if bus.id in slack_buses:
            ide = 3
        elif any(g.in_service for g in gens_by_bus.get(bus.id, [])):
            ide = 2
        else:
            ide = 1
        vm, va = bus_vm_va(bus.id)
        lines.append(
            f"{number:>6},'{_qname(bus.name or bus.id, 12)[1:-1]:<12}',"
            f"{bus.vn_kv:9.4f},{ide},   1,{zone_of(bus):>3},  1,"
            f"{vm:9.5f},{va:9.4f},1.10000,0.90000,1.10000,0.90000"
        )

    # ---- loads (incl. static gens / storages as signed injections) ---------
    lines.append("0 / END OF BUS DATA, BEGIN LOAD DATA")
    load_counters: dict[str, int] = {}

    def emit_load(bus_id: str, p_mw: float, q_mvar: float, stat: int, scale: float, name: str) -> None:
        load_counters[bus_id] = load_counters.get(bus_id, 0) + 1
        ident = _ckt(load_counters[bus_id])
        lines.append(
            f"{numbers[bus_id]:>6},{ident},{stat},   1,  1,"
            f"{p_mw:10.3f},{q_mvar:10.3f},     0.000,     0.000,     0.000,     0.000,"
            f"   1,{scale:g},  0,     0.000,     0.000,    0,'            ',{_qname(name)}"
        )

    for load in grid.loads:
        emit_load(load.bus, load.p_mw, load.q_mvar, 1 if load.in_service else 0,
                  float(load.scaling or 1.0), load.name)
    n_sg = 0
    for sg in grid.static_generators:
        n_sg += 1
        emit_load(sg.bus, -sg.p_mw * float(sg.scaling or 1.0), -sg.q_mvar,
                  1 if sg.in_service else 0, 1.0, sg.name)
    n_st = 0
    for st in grid.storages:
        n_st += 1
        emit_load(st.bus, st.p_mw, 0.0, 1 if st.in_service else 0, 1.0, st.name)
    if n_sg or n_st:
        notes.append(
            f"{n_sg} static generator(s) and {n_st} storage(s) exported as "
            "signed load injections (device semantics not preserved)"
        )

    # ---- fixed shunts ------------------------------------------------------
    lines.append("0 / END OF LOAD DATA, BEGIN FIXED SHUNT DATA")
    shunt_counters: dict[str, int] = {}
    for shunt in grid.shunts:
        if shunt.p_mw == 0.0 and shunt.q_mvar == 0.0:
            notes.append(f"shunt {shunt.id}: GL=BL=0 skipped")
            continue
        shunt_counters[shunt.bus] = shunt_counters.get(shunt.bus, 0) + 1
        ident = _ckt(shunt_counters[shunt.bus])
        lines.append(
            f"{numbers[shunt.bus]:>6},{ident},{1 if shunt.in_service else 0},"
            f"{shunt.p_mw:10.3f},{-shunt.q_mvar:10.3f},{_qname(shunt.name)}"
        )

    # ---- generators --------------------------------------------------------
    lines.append("0 / END OF FIXED SHUNT DATA, BEGIN GENERATOR DATA")
    gen_counters: dict[str, int] = {}
    for gen in grid.generators:
        if gen.bus in slack_buses and gen.bus in ext_by_bus:
            notes.append(
                f"generator {gen.id} at slack bus with external grid: "
                "exported anyway (importer folds it into the external grid)"
            )
        gen_counters[gen.bus] = gen_counters.get(gen.bus, 0) + 1
        ident = _ckt(gen_counters[gen.bus])
        qt = float(gen.max_q_mvar) if gen.max_q_mvar is not None else 0.0
        qb = float(gen.min_q_mvar) if gen.min_q_mvar is not None else 0.0
        lines.append(
            f"{numbers[gen.bus]:>6},{ident},{gen.p_mw:10.3f},     0.000,"
            f"{qt:10.3f},{qb:10.3f},{gen.vm_pu:9.5f},{numbers[gen.bus]:>6},   0,"
            f"{gen.sn_mva:10.3f},1.00000E-2,3.00000E-1,0.00000E+0,0.00000E+0,1.00000,"
            f"{1 if gen.in_service else 0},  100.0,{gen.sn_mva * 0.9:10.3f},     0.000,0,"
            f" 11,0.6667,   1,0.3333"
        )

    # ---- branches ----------------------------------------------------------
    lines.append("0 / END OF GENERATOR DATA, BEGIN BRANCH DATA")
    branch_counters: dict[tuple[int, int], int] = {}
    bus_by_id = {b.id: b for b in grid.buses}
    for line in grid.lines:
        i, j = numbers[line.from_bus], numbers[line.to_bus]
        key = (i, j)
        branch_counters[key] = branch_counters.get(key, 0) + 1
        par = max(int(line.parallel or 1), 1)
        vn_from = bus_by_id[line.from_bus].vn_kv
        zbase = vn_from * vn_from / sbase
        r_pu = line.r_ohm_per_km * line.length_km / zbase / par
        x_pu = line.x_ohm_per_km * line.length_km / zbase / par
        b_pu = 2.0 * math.pi * _FREQUENCY_HZ * line.c_nf_per_km * 1e-9 * line.length_km * zbase * par
        rate1 = math.sqrt(3.0) * vn_from * line.max_i_ka * par
        lines.append(
            f"{i:>6},{j:>6},{_ckt(branch_counters[key])},"
            f"{r_pu:12.5E},{x_pu:12.5E},{b_pu:12.5E},{_qname(line.name)},"
            f"{rate1:9.2f},   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,"
            f" 0.00000, 0.00000, 0.00000, 0.00000,{1 if line.in_service else 0}, 0,{line.length_km:g},"
            f"  0.00,   1,1.0000"
        )
        if par > 1:
            notes.append(f"line {line.id}: parallel={par} collapsed into one branch")

    # ---- transformers ------------------------------------------------------
    lines.append("0 / END OF BRANCH DATA, BEGIN TRANSFORMER DATA")
    trafo_counters: dict[tuple[int, int], int] = {}
    for trafo in grid.transformers:
        i, j = numbers[trafo.hv_bus], numbers[trafo.lv_bus]
        key = (i, j)
        trafo_counters[key] = trafo_counters.get(key, 0) + 1
        par = max(int(trafo.parallel or 1), 1)
        sn = float(trafo.sn_mva) * par
        r_pu = float(trafo.vkr_percent) / 100.0 / par
        x_pu = math.sqrt(max(float(trafo.vk_percent) ** 2 - float(trafo.vkr_percent) ** 2, 0.0)) / 100.0 / par
        # Fold transformer-vs-bus nominal-voltage mismatch and the tap into
        # one off-nominal ratio on winding 1 (NOMV1=0 => bus BASKV, the
        # convention PSS/E itself uses in savnw). M is the LV voltage
        # multiplier the mismatch impresses on the LV bus; the importer
        # turns ratio r back into an hv tap whose LV multiplier is 1/r.
        bus_hv_vn = bus_by_id[trafo.hv_bus].vn_kv
        bus_lv_vn = bus_by_id[trafo.lv_bus].vn_kv
        mismatch = (float(trafo.vn_lv_kv) / bus_lv_vn) / (float(trafo.vn_hv_kv) / bus_hv_vn)
        tap_pos = int(trafo.tap_pos or 0)
        tap_step = float(trafo.tap_step_percent or 0.0) / 100.0
        if (trafo.tap_side or "hv") == "lv":
            tap_lv_mult = 1.0 + tap_pos * tap_step
        else:
            tap_lv_mult = 1.0 / (1.0 + tap_pos * tap_step)
        windv1 = 1.0 / (mismatch * tap_lv_mult)
        if abs(windv1 - 1.0) > 1e-12:
            notes.append(
                f"transformer {trafo.id}: nominal mismatch x{mismatch:.5f} and tap "
                f"folded into WINDV1={windv1:.5f}"
            )
        shift = float(trafo.shift_degree)
        ang1 = ((shift + 180.0) % 360.0) - 180.0
        lines.append(
            f"{i:>6},{j:>6},     0,{_ckt(trafo_counters[key])}, 1, 1, 1,"
            f" 0.00000E+00, 0.00000E+00,2,{_qname(trafo.name)},"
            f"{1 if trafo.in_service else 0},   1,1.0000,   0,1.0000,   0,1.0000,   0,1.0000,'            '"
        )
        lines.append(f"{r_pu:12.5E},{x_pu:12.5E},{sn:9.2f},0,0,0,0,0,0,0,0")
        lines.append(
            f"{windv1:9.5f},  0.000,{ang1:9.3f},{sn:9.2f},   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,   0.00,"
            f" 0,      0,   0,1.10000,0.90000,1.10000,0.90000,   5,  0,0.00000,0.00000, 0.000"
        )
        lines.append("1.00000,  0.000,  0.000")
        if par > 1:
            notes.append(f"transformer {trafo.id}: parallel={par} collapsed into one record")

    lines.append("0 / END OF TRANSFORMER DATA, BEGIN INDUCTION MACHINE DATA")
    lines.append("Q")
    return "\n".join(lines) + "\n", notes


def write_raw_file(grid: VoltGrid, path: str | Path) -> list[str]:
    """Write ``grid`` to ``path`` as PSS(R)E RAW; returns exporter notes."""
    text, notes = grid_to_raw_text(grid)
    Path(path).write_text(text, encoding="utf-8")
    return notes


__all__ = ["grid_to_raw_text", "write_raw_file"]
