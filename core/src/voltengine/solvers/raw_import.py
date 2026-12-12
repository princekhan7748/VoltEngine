"""Import PSS/E RAW text into the canonical VoltGrid v1.0 model.

The parser expects the classic RAW layout described in the task: three
title lines, numbered data blocks terminated by a ``Q`` record, and a
final ``0`` end-of-data record.  Supported blocks are 0 (bus), 1 (load),
2 (fixed shunt), 3 (generator), 4 (branch) and 5 (two-winding
transformer, four-line records whose fourth line starts with
``R1_2, X1_2, SBASE1_2``).  Blocks 6-10 and any other numbered blocks are
counted in ``skipped_sections`` instead of failing the import.

Conversions and limits, following the task specification:

- Bus ``IDE`` 1 (swing) becomes an :class:`ExternalGrid`; its
  ``s_sc_max_mva`` is estimated from a generator ``MBASE`` on that bus
  when present, otherwise it defaults to 1000 MVA with a warning.
  ``IDE`` 4 becomes a slack :class:`Generator` (the generator record is
  suppressed for swing buses, where the external grid takes its place).
- RAW powers are scaled by 1/100, so a load ``PL`` of 25 becomes
  ``p_mw=0.25`` (``PL/100``); the same scaling is applied to ``QL``,
  ``PGEN``/``QGEN``/``QT``/``QB`` and fixed-shunt ``GL``/``BL``.
- Branch ``RATEA`` (MVA) becomes ``max_i_ka`` approximated as
  ``RATEA / (sqrt(3) * BASKV)``; branch ``R``/``X``/``B`` are per-unit on
  a 100 MVA base and are converted using the from-bus base impedance
  and the ``LEN`` field (1 km assumed, with a warning, when absent).
- Transformer percent impedances are ``X1_2 * 100 / SBASE1_2`` and
  ``R1_2 * 100 / SBASE1_2``.  An unrecognised vector group falls back to
  ``Dyn11`` with a warning, and a tap ratio is taken from the winding
  ``WINDV``/tap fields when parseable, otherwise 1.0.
- Constant-current/impedance load parts, area interchange, DC lines,
  impedance loads, three-winding transformers and switched shunts are
  not modelled: they are warned about or counted as skipped.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from voltengine.cgm.models import (
    Bus,
    ExternalGrid,
    Generator,
    Line,
    Load,
    Shunt,
    Transformer2W,
    VoltGrid,
)

_SYSTEM_BASE_MVA = 100.0
_FREQUENCY_HZ = 50.0
_KNOWN_VECTOR_GROUPS: dict[str, tuple[str, float]] = {
    "DYN11": ("Dyn11", 330.0),
    "DYN1": ("Dyn1", 30.0),
    "YNYN0": ("Yyn0", 0.0),
    "YYN0": ("Yyn0", 0.0),
    "YGN": ("Yyn0", 0.0),
}


def _split_record(line: str) -> list[str]:
    fields: list[str] = []
    current: list[str] = []
    quote: str | None = None
    for char in line:
        if quote is not None:
            current.append(char)
            if char == quote:
                quote = None
        elif char in ("'", '"'):
            quote = char
            current.append(char)
        elif char == ",":
            fields.append("".join(current).strip().strip("'\"").strip())
            current = []
        else:
            current.append(char)
    fields.append("".join(current).strip().strip("'\"").strip())
    return fields


def _s(fields: list[str], index: int, default: str = "") -> str:
    if 0 <= index < len(fields):
        value = fields[index].strip().strip("'\"").strip()
        return value if value else default
    return default


def _f(fields: list[str], index: int, default: float = 0.0) -> float:
    token = _s(fields, index)
    if not token:
        return default
    try:
        return float(token)
    except ValueError:
        return default


def _i(fields: list[str], index: int, default: int = 0) -> int:
    token = _s(fields, index)
    if not token:
        return default
    try:
        return int(float(token))
    except ValueError:
        return default


def _sanitize_id_part(token: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.:-]+", "-", token.strip()).strip("-")
    return cleaned or fallback


def _bus_token(token: str) -> str:
    cleaned = token.strip().strip("'\"").strip()
    try:
        return str(int(float(cleaned)))
    except ValueError:
        return _sanitize_id_part(cleaned, "unknown")


def _unique_id(base: str, used: set[str]) -> str:
    candidate = _sanitize_id_part(base, "element")
    if candidate not in used:
        used.add(candidate)
        return candidate
    suffix = 2
    while f"{candidate}-{suffix}" in used:
        suffix += 1
    unique = f"{candidate}-{suffix}"
    used.add(unique)
    return unique


_SECTION_HEADER_RE = re.compile(r"^([+-]?\d+)\s*(?:/\s*(.*))?$")


def _psse_section_index(comment: str, position: int) -> int:
    begin = comment.split("BEGIN", 1)[1] if "BEGIN" in comment else comment
    target = begin.strip()
    if "FIXED SHUNT" in target:
        return 2
    if "GENERATOR" in target:
        return 3
    if "TRANSFORMER" in target:
        return 5
    if "BRANCH" in target:
        return 4
    if target.startswith("LOAD DATA") or target == "LOAD":
        return 1
    if target.startswith("BUS"):
        return 0
    if comment:
        return 6 + position
    return (0, 1, 3, 4, 5)[position] if position < 5 else 6 + position


def _collect_blocks(
    lines: list[str],
) -> tuple[dict[int, list[list[str]]], dict[int, int], list[str], str, bool]:
    data: dict[int, list[list[str]]] = {section: [] for section in range(6)}
    skipped: dict[int, int] = {}
    warnings: list[str] = []

    first = next((idx for idx, line in enumerate(lines) if line.strip()), None)
    if first is None:
        return data, skipped, warnings, "", False
    first_text = lines[first].strip()
    title = "" if re.fullmatch(r"[+-]?\d+", first_text) else first_text.strip("'\"").strip()
    index = first if re.fullmatch(r"[+-]?\d+", first_text) else min(first + 3, len(lines))

    seen: set[int] = set()
    seen_nonzero = False
    sequential = False
    seq_pos = 0
    current: int | None = None
    buffer: list[list[str]] = []

    def flush() -> None:
        nonlocal buffer
        if current is None:
            buffer = []
            return
        if current in data:
            data[current].extend(buffer)
        else:
            skipped[current] = skipped.get(current, 0) + len(buffer)
            if not buffer:
                skipped.setdefault(current, 0)
        buffer = []

    while index < len(lines):
        raw = lines[index]
        stripped = raw.strip()
        index += 1
        if not stripped or stripped.startswith("!") or stripped.startswith("@!"):
            continue
        header = _SECTION_HEADER_RE.match(stripped)
        comment_upper = (header.group(2) or "").upper() if header is not None else ""
        if header is not None and (
            current is None or "BEGIN" in comment_upper or "END OF" in comment_upper
        ):
            if current is not None:
                flush()
            number = int(header.group(1))
            comment = (header.group(2) or "").upper()
            if number == 0 and 0 in seen and not seen_nonzero:
                sequential = True
            if sequential:
                current = _psse_section_index(comment, seq_pos)
                seq_pos += 1
                seen.add(0)
            else:
                if number == 0 and 0 in seen:
                    break
                current = number
                seen.add(number)
                seen_nonzero = seen_nonzero or number != 0
                if number == 0:
                    seq_pos += 1
            buffer = []
            continue
        if current is None:
            if stripped.upper() == "Q" or stripped.upper().startswith("Q,"):
                continue
            warnings.append(f"ignoring line outside RAW block: {stripped[:80]!r}")
            continue
        if stripped.upper() == "Q" or stripped.upper().startswith("Q,"):
            flush()
            current = None
            continue
        buffer.append(_split_record(raw))

    if current is not None:
        warnings.append(
            f"RAW section {current} unterminated (missing Q); records processed anyway"
        )
        flush()
    for section in sorted(skipped):
        warnings.append(
            f"RAW section {section} skipped: {skipped[section]} record(s) unsupported/ignored"
        )
    return data, skipped, warnings, title, sequential


def _system_base_from_header(lines: list[str]) -> float:
    """SBASE (MVA) from the PSS(R)E IC record (line 2); default 100."""
    for line in lines[:6]:
        stripped = line.strip()
        if stripped.startswith("@!"):
            continue
        match = re.match(r"0\s*,\s*([0-9]*\.?[0-9]+)\s*,\s*\d+\s*,", stripped)
        if match:
            value = float(match.group(1))
            if value > 0:
                return value
        if stripped:
            break
    return _SYSTEM_BASE_MVA


def parse_raw_text(
    text: str,
    grid_id: str = "imported-raw",
    name: str | None = None,
) -> tuple[VoltGrid, dict]:
    data, skipped, warnings, title, psse_sequential = _collect_blocks(text.splitlines())
    system_base_mva = _system_base_from_header(text.splitlines())
    used_ids: set[str] = set()

    buses: list[Bus] = []
    bus_info: dict[str, dict] = {}
    shunts: list[Shunt] = []
    shunt_counter: dict[str, int] = {}

    def next_shunt_id(bus_id: str) -> str:
        shunt_counter[bus_id] = shunt_counter.get(bus_id, 0) + 1
        return _unique_id(f"shunt-{bus_id}-{shunt_counter[bus_id]}", used_ids)

    for fields in data[0]:
        if not fields or not fields[0]:
            continue
        raw_i = _bus_token(fields[0])
        bus_id = f"bus-{raw_i}"
        if bus_id in bus_info:
            warnings.append(f"duplicate bus {raw_i}; keeping first record")
            continue
        vn_kv = _f(fields, 2)
        if vn_kv <= 0:
            warnings.append(f"bus {bus_id}: BASKV missing/invalid; using 1.0 kV")
            vn_kv = 1.0
        bus_name = _s(fields, 1) or bus_id
        ide = _i(fields, 3, 2)
        if psse_sequential:
            ide = {1: 2, 2: 2, 3: 1}.get(ide, ide)
        if psse_sequential:
            vm = _f(fields, 7, 1.0)
            va = _f(fields, 8)
            gl = 0.0
            bl = 0.0
            zone_token = _s(fields, 5)
        else:
            vm = _f(fields, 6, 1.0)
            va = _f(fields, 7)
            gl = _f(fields, 4)
            bl = _f(fields, 5)
            zone_token = _s(fields, 11)
        bus = Bus(
            id=_unique_id(bus_id, used_ids),
            name=bus_name,
            vn_kv=vn_kv,
            zone=zone_token or None,
            in_service=True,
        )
        buses.append(bus)
        bus_info[bus.id] = {
            "raw": raw_i,
            "ide": ide,
            "vm": vm,
            "va": va,
            "vn_kv": vn_kv,
            "name": bus_name,
        }
        if gl != 0.0 or bl != 0.0:
            if gl < 0:
                warnings.append(f"bus {bus.id}: negative GL clamped to 0")
            shunts.append(
                Shunt(
                    id=next_shunt_id(bus.id),
                    name=f"Bus shunt {bus.id}",
                    bus=bus.id,
                    p_mw=max(gl / 100.0, 0.0),
                    q_mvar=-bl / 100.0,
                    vn_kv=vn_kv,
                    in_service=True,
                )
            )

    def known_bus(fields: list[str], kind: str) -> str | None:
        raw_i = _bus_token(fields[0]) if fields else ""
        bus_id = f"bus-{raw_i}"
        if bus_id not in bus_info:
            warnings.append(f"{kind} at bus {raw_i or '?'} skipped: unknown bus")
            return None
        return bus_id

    loads: list[Load] = []
    load_counter: dict[str, int] = {}
    for fields in data[1]:
        if not fields or not fields[0]:
            continue
        bus_id = known_bus(fields, "load")
        if bus_id is None:
            continue
        if any(_f(fields, idx) != 0.0 for idx in (7, 8, 9, 10)):
            warnings.append(
                f"load at {bus_id}: IP/IQ/YP/YQ ignored; constant power PL/QL only"
            )
        scaling = _f(fields, 12, 1.0)
        if scaling <= 0:
            scaling = 1.0
        load_counter[bus_id] = load_counter.get(bus_id, 0) + 1
        if psse_sequential:
            load_p_mw = _f(fields, 5)
            load_q_mvar = _f(fields, 6)
        else:
            load_p_mw = _f(fields, 5) / 100.0
            load_q_mvar = _f(fields, 6) / 100.0
        loads.append(
            Load(
                id=_unique_id(f"load-{bus_id}-{load_counter[bus_id]}", used_ids),
                name=_s(fields, 1),
                bus=bus_id,
                p_mw=load_p_mw,
                q_mvar=load_q_mvar,
                scaling=scaling,
                in_service=_i(fields, 2, 1) != 0,
            )
        )

    for fields in data[2]:
        if not fields or not fields[0]:
            continue
        bus_id = known_bus(fields, "fixed shunt")
        if bus_id is None:
            continue
        if psse_sequential:
            gl_mw = _f(fields, 3)
            bl_mvar = _f(fields, 4)
            shunt_stat = _i(fields, 2, 1)
        else:
            gl_mw = _f(fields, 1) / 100.0
            bl_mvar = _f(fields, 2) / 100.0
            shunt_stat = _i(fields, 3, 1)
        shunt_q_mvar = -bl_mvar
        if gl_mw == 0.0 and bl_mvar == 0.0:
            warnings.append(f"fixed shunt at {bus_id}: GL=BL=0; skipped")
            continue
        if gl_mw < 0:
            warnings.append(f"fixed shunt at {bus_id}: negative GL clamped to 0")
        shunts.append(
            Shunt(
                id=next_shunt_id(bus_id),
                name=f"Shunt {bus_id}",
                bus=bus_id,
                p_mw=max(gl_mw, 0.0),
                q_mvar=shunt_q_mvar,
                vn_kv=bus_info[bus_id]["vn_kv"],
                in_service=shunt_stat != 0,
            )
        )

    generators: list[Generator] = []
    gen_counter: dict[str, int] = {}
    gen_mbase_by_bus: dict[str, float] = {}
    for fields in data[3]:
        if not fields or not fields[0]:
            continue
        bus_id = known_bus(fields, "generator")
        if bus_id is None:
            continue
        info = bus_info[bus_id]
        if psse_sequential:
            mbase = _f(fields, 9)
            p_mw = _f(fields, 2)
            q_mw = _f(fields, 3)
            vs = _f(fields, 6)
            ireg = _i(fields, 7)
            if ireg != 0 and str(ireg) != str(info["raw"]):
                warnings.append(
                    f"generator at {bus_id}: regulates bus {ireg} in PSS/E; "
                    "using own-bus saved voltage as setpoint"
                )
                vs = info["vm"]
            stat = _i(fields, 15, 1)
            cos_phi = None
            max_q = _f(fields, 4) or None
            min_q = _f(fields, 5) or None
        else:
            mbase = _f(fields, 10)
            p_mw = _f(fields, 4) / 100.0
            q_mw = _f(fields, 5) / 100.0
            vs = _f(fields, 8)
            stat = _i(fields, 2, 1)
            apf = _f(fields, 19) if len(fields) > 19 else 0.0
            cos_phi = apf if 0.0 < apf <= 1.0 else None
            min_q = _f(fields, 7) / 100.0 if len(fields) > 7 and _s(fields, 7) else None
            if min_q == 0.0:
                min_q = None
            max_q = _f(fields, 6) / 100.0 if _f(fields, 6) > 0 else None
        if mbase > 0 and bus_id not in gen_mbase_by_bus:
            gen_mbase_by_bus[bus_id] = mbase
        if info["ide"] == 1:
            continue
        if p_mw < 0:
            warnings.append(f"generator at {bus_id}: negative PGEN clamped to 0")
            p_mw = 0.0
        if mbase > 0:
            sn_mva = mbase
        else:
            sn_mva = max(abs(p_mw), abs(q_mw), 1.0)
            warnings.append(
                f"generator at {bus_id}: MBASE missing; sn_mva estimated as {sn_mva} MVA"
            )
        vm_pu = vs if vs > 0 else (info["vm"] if info["vm"] > 0 else 1.0)
        gen_counter[bus_id] = gen_counter.get(bus_id, 0) + 1
        generators.append(
            Generator(
                id=_unique_id(f"gen-{bus_id}-{gen_counter[bus_id]}", used_ids),
                name=_s(fields, 1),
                bus=bus_id,
                p_mw=p_mw,
                vm_pu=vm_pu,
                sn_mva=sn_mva,
                vn_kv=info["vn_kv"],
                cos_phi=cos_phi,
                min_q_mvar=min_q,
                max_q_mvar=max_q,
                slack=info["ide"] == 4,
                in_service=stat != 0,
            )
        )

    external_grids: list[ExternalGrid] = []
    for bus in buses:
        info = bus_info[bus.id]
        if info["ide"] != 1:
            continue
        mbase = gen_mbase_by_bus.get(bus.id)
        if mbase and mbase > 0:
            s_sc_max = mbase
            warnings.append(
                f"external grid at {bus.id}: s_sc_max_mva estimated from generator MBASE ({mbase} MVA)"
            )
        else:
            s_sc_max = 1000.0
            warnings.append(
                f"external grid at {bus.id}: no generator MBASE; s_sc_max_mva default 1000 MVA"
            )
        external_grids.append(
            ExternalGrid(
                id=_unique_id(f"ext-{bus.id}", used_ids),
                name=bus.name or f"External grid {info['raw']}",
                bus=bus.id,
                vm_pu=info["vm"] if info["vm"] > 0 else 1.0,
                va_degree=info["va"],
                s_sc_max_mva=s_sc_max,
                in_service=True,
            )
        )

    lines_out: list[Line] = []
    for fields in data[4]:
        if len(fields) < 6 or not fields[0] or not _s(fields, 1):
            warnings.append("branch record malformed; skipped")
            continue
        raw_i = _bus_token(fields[0])
        raw_j = _bus_token(_s(fields, 1))
        from_bus = f"bus-{raw_i}"
        to_bus = f"bus-{raw_j}"
        if from_bus not in bus_info or to_bus not in bus_info:
            warnings.append(f"branch {raw_i}-{raw_j} skipped: unknown bus")
            continue
        if from_bus == to_bus:
            warnings.append(f"branch {raw_i}-{raw_j} skipped: connects a bus to itself")
            continue
        ckt_raw = _s(fields, 2)
        ckt = _sanitize_id_part(ckt_raw, "1")
        resistance = _f(fields, 3)
        reactance = _f(fields, 4)
        susceptance = _f(fields, 5)
        if psse_sequential:
            ratea = _f(fields, 7)
            length_km = _f(fields, 25) if len(fields) > 25 else 0.0
        else:
            ratea = _f(fields, 6)
            length_km = _f(fields, 13) if len(fields) > 13 else 0.0
        if length_km <= 0:
            warnings.append(f"branch {raw_i}-{raw_j}: LEN missing; assuming 1.0 km")
            length_km = 1.0
        vn_from = bus_info[from_bus]["vn_kv"]
        zbase_ohm = vn_from * vn_from / system_base_mva
        if resistance < 0 or reactance < 0:
            warnings.append(f"branch {raw_i}-{raw_j}: negative R/X clamped to 0")
        r_ohm_per_km = max(resistance, 0.0) * zbase_ohm / length_km
        x_ohm_per_km = max(reactance, 0.0) * zbase_ohm / length_km
        c_nf_per_km = 0.0
        if susceptance > 0 and zbase_ohm > 0:
            c_nf_per_km = (susceptance / zbase_ohm) / (2.0 * math.pi * _FREQUENCY_HZ) * 1e9 / length_km
        if ratea > 0 and vn_from > 0:
            max_i_ka = ratea / (math.sqrt(3.0) * vn_from)
        else:
            max_i_ka = 1.0
            warnings.append(f"branch {raw_i}-{raw_j}: RATEA missing; max_i_ka default 1.0 kA")
        if max_i_ka <= 0:
            max_i_ka = 1.0
        if psse_sequential:
            stat = _i(fields, 23, 1) if len(fields) > 23 and _s(fields, 23) else 1
        else:
            stat = _i(fields, 11, 1) if len(fields) > 11 and _s(fields, 11) else 1
        lines_out.append(
            Line(
                id=_unique_id(f"line-{raw_i}-{raw_j}-{ckt}", used_ids),
                name=f"Line {raw_i}-{raw_j} {ckt_raw}".strip(),
                from_bus=from_bus,
                to_bus=to_bus,
                length_km=length_km,
                r_ohm_per_km=r_ohm_per_km,
                x_ohm_per_km=x_ohm_per_km,
                c_nf_per_km=c_nf_per_km,
                max_i_ka=max_i_ka,
                in_service=stat != 0,
            )
        )

    transformers: list[Transformer2W] = []
    trafo_records = data[5]
    for start in range(0, len(trafo_records), 4):
        group = trafo_records[start : start + 4]
        if len(group) < 4:
            warnings.append(
                f"transformer record incomplete ({len(group)} of 4 lines); skipped"
            )
            break
        winding1, winding2, _winding3, impedance = group
        if psse_sequential:
            impedance = group[1]
            winding2 = group[3]
        if not winding1 or not winding1[0]:
            continue
        raw_i = _bus_token(winding1[0])
        raw_j = _bus_token(_s(winding1, 1))
        bus_i = f"bus-{raw_i}"
        bus_j = f"bus-{raw_j}"
        if bus_i not in bus_info or bus_j not in bus_info:
            warnings.append(f"transformer {raw_i}-{raw_j} skipped: unknown bus")
            continue
        if _i(winding1, 2) != 0:
            warnings.append(f"transformer {raw_i}-{raw_j}: K!=0 three-winding record skipped")
            continue
        if bus_i == bus_j:
            warnings.append(f"transformer {raw_i}-{raw_j} skipped: connects a bus to itself")
            continue
        r1_2 = _f(impedance, 0)
        x1_2 = _f(impedance, 1)
        sbase1_2 = _f(impedance, 2)
        if psse_sequential:
            if sbase1_2 > 0:
                sn_mva = sbase1_2
            else:
                sn_mva = 1.0
                warnings.append(
                    f"transformer {raw_i}-{raw_j}: SBASE1_2 missing; sn_mva default 1.0 MVA"
                )
            vk_percent = math.hypot(r1_2, x1_2) * 100.0
            vkr_percent = r1_2 * 100.0
        elif sbase1_2 > 0:
            sn_mva = sbase1_2
            vk_percent = x1_2 * 100.0 / sbase1_2
            vkr_percent = r1_2 * 100.0 / sbase1_2
        else:
            sn_mva = 1.0
            vk_percent = x1_2 * 100.0
            vkr_percent = r1_2 * 100.0
            warnings.append(
                f"transformer {raw_i}-{raw_j}: SBASE1_2 missing; sn_mva default 1.0 MVA"
            )
        if vk_percent <= 0:
            warnings.append(
                f"transformer {raw_i}-{raw_j}: non-positive X1_2; vk_percent default 4.0"
            )
            vk_percent = 4.0
        if vkr_percent < 0:
            warnings.append(f"transformer {raw_i}-{raw_j}: negative R1_2 clamped to 0")
            vkr_percent = 0.0

        if psse_sequential:
            windv1 = _f(group[2], 0, 1.0)
            nomv1 = _f(group[2], 1)
            tap_ratio = windv1 / nomv1 if nomv1 > 0 else windv1
            if tap_ratio > 1.0:
                tap_pos = 1
                tap_step_percent = (tap_ratio - 1.0) * 100.0
            elif tap_ratio < 1.0:
                tap_pos = -1
                tap_step_percent = (1.0 - tap_ratio) * 100.0
            else:
                tap_pos = 0
                tap_step_percent = 0.0
            vector_group = "Dyn11"
            shift_degree = _f(group[2], 2)
        else:
            tap_ratio = 1.0
            for candidate_fields, candidate_index in ((winding2, 20), (winding1, 21)):
                candidate = _f(candidate_fields, candidate_index)
                if 0.5 <= candidate <= 1.5 and candidate != 0.0:
                    tap_ratio = candidate
                    break
            if tap_ratio != 1.0:
                tap_pos = 1 if tap_ratio > 1.0 else -1
                tap_step_percent = abs(tap_ratio - 1.0) * 100.0
            else:
                tap_pos = 0
                tap_step_percent = 0.0

            vector_token = ""
            for candidate_fields, candidate_index in ((winding1, 20), (impedance, 21), (impedance, 20)):
                token = _s(candidate_fields, candidate_index)
                if token:
                    vector_token = token
                    break
            vector_key = re.sub(r"[^A-Za-z0-9]+", "", vector_token).upper()
            recognised = _KNOWN_VECTOR_GROUPS.get(vector_key)
            if recognised is None and vector_key.startswith("DYN11"):
                recognised = _KNOWN_VECTOR_GROUPS["DYN11"]
            if recognised is None and vector_key.startswith("DYN1"):
                recognised = _KNOWN_VECTOR_GROUPS["DYN1"]
            if recognised is not None:
                vector_group, shift_degree = recognised
            else:
                vector_group, shift_degree = "Dyn11", 330.0
                warnings.append(
                    f"transformer {raw_i}-{raw_j}: vector group unknown ({vector_token!r}); using Dyn11"
                )

        if bus_info[bus_j]["vn_kv"] > bus_info[bus_i]["vn_kv"]:
            hv_bus, lv_bus = bus_j, bus_i
        else:
            hv_bus, lv_bus = bus_i, bus_j
        ckt = _sanitize_id_part(_s(winding1, 3), "1")
        transformers.append(
            Transformer2W(
                id=_unique_id(f"trafo-{raw_i}-{raw_j}-{ckt}", used_ids),
                name=_s(winding1, 10) or f"Transformer {raw_i}-{raw_j}",
                hv_bus=hv_bus,
                lv_bus=lv_bus,
                sn_mva=sn_mva,
                vn_hv_kv=bus_info[hv_bus]["vn_kv"],
                vn_lv_kv=bus_info[lv_bus]["vn_kv"],
                vk_percent=vk_percent,
                vkr_percent=vkr_percent,
                vector_group=vector_group,
                shift_degree=shift_degree,
                tap_pos=tap_pos,
                tap_step_percent=tap_step_percent,
                in_service=_i(winding1, 11, 1) != 0,
            )
        )

    grid_name = name if name is not None else (title[:120] if title else "Imported PSS/E RAW")
    grid = VoltGrid(
        id=_sanitize_id_part(grid_id, "imported-raw"),
        name=grid_name,
        sn_mva=system_base_mva,
        buses=buses,
        external_grids=external_grids,
        lines=lines_out,
        transformers=transformers,
        loads=loads,
        generators=generators,
        shunts=shunts,
    )
    return grid, {"warnings": warnings, "skipped_sections": skipped}


def load_raw_file(
    path: str | Path,
    grid_id: str | None = None,
    name: str | None = None,
) -> tuple[VoltGrid, dict]:
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8", errors="replace")
    stem_id = _sanitize_id_part(file_path.stem, "imported-raw")
    return parse_raw_text(text, grid_id=grid_id or stem_id, name=name)
