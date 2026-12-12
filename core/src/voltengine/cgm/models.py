"""VoltGrid JSON v1.0: the Canonical Grid Model (CGM).

Single source of truth for VoltEngine. One ``grid.volt.json`` holds the
diagram layout, the electrical ratings, catalog references and (optionally)
the last study results, all keyed by stable element ids.

Rules of the contract (frozen for v1.0, additive changes only):
- Every element has a unique ``id`` across the whole grid (UUID or slug).
- References (``bus``, ``from_bus``, ``hv_bus`` ...) point to Bus ids.
- Units are in field names: ``_kv``, ``_mva``, ``_mw``, ``_mvar``, ``_km``,
  ``_ka``, ``_ohm_per_km``, ``_nf_per_km``, ``_percent``, ``_pu``, ``_degree``.
- No country rules live here. Limits come from the active Standards Pack.
"""

from __future__ import annotations

from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"

Id = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")]
Positive = Annotated[float, Field(gt=0)]
NonNeg = Annotated[float, Field(ge=0)]


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# --------------------------------------------------------------------------- layout


class Point(_Base):
    x: float
    y: float


class NodeLayout(_Base):
    """Canvas placement of a symbol (diagram units, y grows downward)."""

    x: float = 0.0
    y: float = 0.0
    rotation: Literal[0, 90, 180, 270] = 0
    width: float | None = None  # buses are drawn as bars; width in diagram units


class EdgeLayout(_Base):
    """Routing of a two-terminal element between its buses."""

    waypoints: list[Point] = Field(default_factory=list)


# --------------------------------------------------------------------------- elements


class _Element(_Base):
    id: Id
    name: str = ""
    in_service: bool = True
    catalog_ref: str | None = Field(
        default=None, description="Equipment id in the active Standards Pack catalog"
    )
    tags: dict[str, str] = Field(default_factory=dict)


class Bus(_Element):
    kind: Literal["busbar", "node"] = "busbar"
    vn_kv: Positive
    zone: str | None = None
    layout: NodeLayout = Field(default_factory=NodeLayout)


class ExternalGrid(_Element):
    """Utility infeed / slack. Short-circuit data required for IEC 60909."""

    bus: Id
    vm_pu: Positive = 1.0
    va_degree: float = 0.0
    s_sc_max_mva: Positive | None = None
    s_sc_min_mva: Positive | None = None
    rx_max: NonNeg | None = None
    rx_min: NonNeg | None = None
    x0x_max: NonNeg | None = None
    r0x0_max: NonNeg | None = None
    layout: NodeLayout = Field(default_factory=NodeLayout)


class Line(_Element):
    """Overhead line or cable (pi model). Parameters per circuit."""

    kind: Literal["cable", "overhead"] = "cable"
    from_bus: Id
    to_bus: Id
    length_km: Positive
    r_ohm_per_km: NonNeg
    x_ohm_per_km: NonNeg
    c_nf_per_km: NonNeg = 0.0
    max_i_ka: Positive
    parallel: Annotated[int, Field(ge=1)] = 1
    r0_ohm_per_km: NonNeg | None = None
    x0_ohm_per_km: NonNeg | None = None
    c0_nf_per_km: NonNeg | None = None
    endtemp_degree: Positive | None = Field(
        default=None, description="Conductor end temperature for IEC 60909 min-case"
    )
    layout: EdgeLayout = Field(default_factory=EdgeLayout)


class Transformer2W(_Element):
    hv_bus: Id
    lv_bus: Id
    sn_mva: Positive
    vn_hv_kv: Positive
    vn_lv_kv: Positive
    vk_percent: Positive
    vkr_percent: NonNeg
    pfe_kw: NonNeg = 0.0
    i0_percent: NonNeg = 0.0
    vector_group: str = "Dyn11"
    shift_degree: float = Field(
        default=330.0, description="Phase shift HV->LV in degrees (Dyn11 = 330)"
    )
    vk0_percent: NonNeg | None = None
    vkr0_percent: NonNeg | None = None
    tap_side: Literal["hv", "lv"] | None = "hv"
    tap_neutral: int = 0
    tap_min: int = 0
    tap_max: int = 0
    tap_pos: int = 0
    tap_step_percent: NonNeg = 0.0
    parallel: Annotated[int, Field(ge=1)] = 1
    layout: NodeLayout = Field(default_factory=NodeLayout)


class Load(_Element):
    bus: Id
    p_mw: float
    q_mvar: float = 0.0
    scaling: NonNeg = 1.0
    kind: Literal["general", "motor", "lighting", "hvac", "industrial"] = "general"
    layout: NodeLayout = Field(default_factory=NodeLayout)


class StaticGenerator(_Element):
    """Inverter-based / PQ generation: solar PV, wind, fuel cell."""

    bus: Id
    kind: Literal["pv", "wind", "other"] = "pv"
    p_mw: NonNeg
    q_mvar: float = 0.0
    sn_mva: Positive | None = None
    k_sc: Positive = Field(
        default=1.2, description="IEC 60909 ratio of short-circuit to rated current"
    )
    scaling: NonNeg = 1.0
    layout: NodeLayout = Field(default_factory=NodeLayout)


class Generator(_Element):
    """Synchronous machine (PV bus, or slack if ``slack`` is true)."""

    bus: Id
    p_mw: NonNeg
    vm_pu: Positive = 1.0
    sn_mva: Positive
    vn_kv: Positive | None = None
    xdss_pu: Positive | None = Field(default=None, description="Subtransient reactance x''d")
    rdss_ohm: NonNeg | None = None
    cos_phi: Annotated[float, Field(gt=0, le=1)] | None = None
    min_q_mvar: float | None = None
    max_q_mvar: float | None = None
    slack: bool = False
    layout: NodeLayout = Field(default_factory=NodeLayout)


class Storage(_Element):
    """Battery energy storage (BESS). p_mw > 0 = charging (load convention)."""

    bus: Id
    p_mw: float = 0.0
    max_e_mwh: Positive
    soc_percent: Annotated[float, Field(ge=0, le=100)] = 50.0
    sn_mva: Positive | None = None
    layout: NodeLayout = Field(default_factory=NodeLayout)


class Shunt(_Element):
    """Capacitor / reactor bank. q_mvar > 0 = reactor (absorbs), < 0 = capacitor."""

    bus: Id
    q_mvar: float
    p_mw: NonNeg = 0.0
    vn_kv: Positive | None = None
    layout: NodeLayout = Field(default_factory=NodeLayout)


class Switch(_Element):
    """Breaker / disconnector at ``bus``, on the terminal of ``element``.

    ``element_type == "bus"`` makes it a bus-coupler between ``bus`` and the bus
    ``element``. Ratings feed the breaker-duty check (Icu >= Ik'', Icm >= ip).
    """

    kind: Literal["CB", "LBS", "DS"] = "CB"
    bus: Id
    element_type: Literal["line", "transformer", "bus"]
    element: Id
    closed: bool = True
    rated_breaking_ka: Positive | None = Field(default=None, description="Icu / Isc")
    rated_making_ka: Positive | None = Field(default=None, description="Icm (peak)")
    rated_current_a: Positive | None = None
    layout: NodeLayout = Field(default_factory=NodeLayout)


# --------------------------------------------------------------------------- results


class BusResult(_Base):
    vm_pu: float
    va_degree: float
    p_mw: float = 0.0
    q_mvar: float = 0.0


class BranchResult(_Base):
    loading_percent: float
    i_ka: float
    p_from_mw: float
    q_from_mvar: float
    p_to_mw: float
    q_to_mvar: float
    pl_mw: float = 0.0
    ql_mvar: float = 0.0


class ShortCircuitBusResult(_Base):
    ikss_ka: float
    ip_ka: float | None = None
    ith_ka: float | None = None
    skss_mw: float | None = None
    interrupting_ka: float | None = Field(
        default=None, description="ANSI C37.010 asymmetrical interrupting duty at contact parting (ANSI path only, A6)"
    )
    local_generation_fraction: float | None = Field(
        default=None,
        description="Share of fault current from local synchronous machines (ANSI decrement split, A6)",
    )


class Violation(_Base):
    rule: str = Field(description="Dotted rules.yaml path, e.g. load_flow.bus_voltage_pu")
    element: Id
    severity: Literal["info", "warning", "critical"]
    value: float
    limit: float
    message: str


class StudyResults(_Base):
    study: Literal["load_flow", "short_circuit"]
    converged: bool
    solver: str
    solver_version: str
    pack_id: str | None = None
    pack_version: str | None = None
    elapsed_ms: float | None = None
    fault: str | None = None  # short circuit: "3ph" | "1ph" | "2ph"
    case: Literal["max", "min"] | None = None
    buses: dict[str, BusResult] = Field(default_factory=dict)
    lines: dict[str, BranchResult] = Field(default_factory=dict)
    transformers: dict[str, BranchResult] = Field(default_factory=dict)
    short_circuit: dict[str, ShortCircuitBusResult] = Field(default_factory=dict)
    violations: list[Violation] = Field(default_factory=list)
    messages: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- grid


class PackRef(_Base):
    id: str = "pack-iec-global"
    version: str = "1.0.0"


class Annotation(_Base):
    """Free-text note pinned to the diagram canvas (not an electrical element)."""

    id: Id
    text: str = ""
    x: float = 0.0
    y: float = 0.0


class Relay(_Base):
    """Overcurrent protection relay protecting a bus (TCC coordination, A1/A2).

    ``pickup_a`` is the primary-referred pickup current in amperes (i.e. the
    setting seen on the primary side). ``tms`` is the time multiplier setting
    for inverse-time curves, or the definite time delay in seconds for
    ``definitive_time`` curves.
    """

    id: Id
    name: str = ""
    bus: Id
    ct_primary_a: float = Field(default=100.0, gt=0)
    ct_secondary_a: float = Field(default=5.0, gt=0)
    curve: str = "iec_standard_inverse"
    pickup_a: float = Field(default=100.0, gt=0, description="Primary-referred pickup current (A)")
    tms: float = Field(default=0.5, gt=0)


class CoordinationPair(_Base):
    """Upstream/downstream relay pair checked for a minimum CTI margin."""

    id: Id
    upstream_relay: Id
    downstream_relay: Id
    required_cti_s: float = Field(default=0.30, gt=0)


class VoltGrid(_Base):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    id: Id
    name: str = ""
    description: str = ""
    frequency_hz: Literal[50, 60] = 50
    sn_mva: Positive = Field(default=1.0, description="System base power for p.u.")
    standards_pack: PackRef = Field(default_factory=PackRef)

    buses: list[Bus] = Field(default_factory=list)
    external_grids: list[ExternalGrid] = Field(default_factory=list)
    lines: list[Line] = Field(default_factory=list)
    transformers: list[Transformer2W] = Field(default_factory=list)
    loads: list[Load] = Field(default_factory=list)
    static_generators: list[StaticGenerator] = Field(default_factory=list)
    generators: list[Generator] = Field(default_factory=list)
    storages: list[Storage] = Field(default_factory=list)
    shunts: list[Shunt] = Field(default_factory=list)
    switches: list[Switch] = Field(default_factory=list)
    annotations: list[Annotation] = Field(
        default_factory=list, description="Free-text diagram annotations pinned to canvas coordinates"
    )
    relays: list[Relay] = Field(
        default_factory=list, description="Overcurrent relays for TCC coordination (protection model, A2)"
    )
    coordination_pairs: list[CoordinationPair] = Field(
        default_factory=list, description="Upstream/downstream relay pairs checked for CTI margin"
    )

    results: dict[str, StudyResults] = Field(
        default_factory=dict, description="Last results per study name"
    )

    # ------------------------------------------------------------------ helpers
    ELEMENT_LISTS: ClassVar[tuple[str, ...]] = (
        "buses",
        "external_grids",
        "lines",
        "transformers",
        "loads",
        "static_generators",
        "generators",
        "storages",
        "shunts",
        "switches",
    )

    def all_elements(self):
        for name in self.ELEMENT_LISTS:
            yield from getattr(self, name)

    def bus_ids(self) -> set[str]:
        return {b.id for b in self.buses}

    @model_validator(mode="after")
    def _check_integrity(self) -> "VoltGrid":
        seen: set[str] = set()
        for el in self.all_elements():
            if el.id in seen:
                raise ValueError(f"duplicate element id: {el.id!r}")
            seen.add(el.id)
        for ann in self.annotations:
            if ann.id in seen:
                raise ValueError(f"duplicate annotation id: {ann.id!r}")
            seen.add(ann.id)
        bus_ids = {bus.id for bus in self.buses}
        relay_ids: set[str] = set()
        for relay in self.relays:
            if relay.id in seen:
                raise ValueError(f"duplicate relay id: {relay.id!r}")
            seen.add(relay.id)
            relay_ids.add(relay.id)
            if relay.bus not in bus_ids:
                raise ValueError(f"relay {relay.id!r} references unknown bus {relay.bus!r}")
        for pair in self.coordination_pairs:
            if pair.id in seen:
                raise ValueError(f"duplicate coordination pair id: {pair.id!r}")
            seen.add(pair.id)
            for ref in (pair.upstream_relay, pair.downstream_relay):
                if ref not in relay_ids:
                    raise ValueError(f"coordination pair {pair.id!r} references unknown relay {ref!r}")

        buses = self.bus_ids()

        def need(ref: str, owner: str, field: str) -> None:
            if ref not in buses:
                raise ValueError(f"{owner}.{field} references unknown bus {ref!r}")

        for e in self.external_grids:
            need(e.bus, e.id, "bus")
        for ln in self.lines:
            need(ln.from_bus, ln.id, "from_bus")
            need(ln.to_bus, ln.id, "to_bus")
            if ln.from_bus == ln.to_bus:
                raise ValueError(f"line {ln.id!r} connects a bus to itself")
        for t in self.transformers:
            need(t.hv_bus, t.id, "hv_bus")
            need(t.lv_bus, t.id, "lv_bus")
            if t.hv_bus == t.lv_bus:
                raise ValueError(f"transformer {t.id!r} connects a bus to itself")
        for coll in (self.loads, self.static_generators, self.generators, self.storages, self.shunts):
            for el in coll:
                need(el.bus, el.id, "bus")

        lines = {ln.id: ln for ln in self.lines}
        trafos = {t.id: t for t in self.transformers}
        for s in self.switches:
            need(s.bus, s.id, "bus")
            if s.element_type == "bus":
                need(s.element, s.id, "element")
            elif s.element_type == "line":
                ln = lines.get(s.element)
                if ln is None:
                    raise ValueError(f"switch {s.id!r} references unknown line {s.element!r}")
                if s.bus not in (ln.from_bus, ln.to_bus):
                    raise ValueError(f"switch {s.id!r}: bus is not a terminal of line {ln.id!r}")
            else:
                t = trafos.get(s.element)
                if t is None:
                    raise ValueError(
                        f"switch {s.id!r} references unknown transformer {s.element!r}"
                    )
                if s.bus not in (t.hv_bus, t.lv_bus):
                    raise ValueError(
                        f"switch {s.id!r}: bus is not a terminal of transformer {t.id!r}"
                    )
        return self


def json_schema() -> dict:
    """JSON Schema for VoltGrid v1.0 (used to generate the TypeScript types)."""
    schema = VoltGrid.model_json_schema()
    schema["$id"] = "https://voltengine.dev/schemas/voltgrid.v1.schema.json"
    schema["title"] = "VoltGrid v1.0"
    return schema
