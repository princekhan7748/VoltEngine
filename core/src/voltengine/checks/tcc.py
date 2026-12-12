"""Time–current characteristic (TCC) coordination engine (A1).

Supports IEC 60255 inverse-time curves (standard/very/extremely inverse and
definite time) and IEEE C37.112 inverse-time curves (moderately/very/
extremely inverse), relay operating times at given fault currents, and
coordination margins (CTI) between upstream/downstream relay pairs.

Coordination assumption (documented simplification): for a fault at the
downstream relay's bus, the same fault current is seen by both relays in the
pair (series path). `margin_s = upstream_time - downstream_time` must be at
least the pair's `required_cti_s` (default 0.30 s).
"""

from __future__ import annotations

import math

from voltengine.cgm.models import Relay, VoltGrid

# IEEE C37.112 coefficients: t = TMS * (A / (M**p - 1) + B)
_IEEE_COEFFS = {
    "ieee_moderately_inverse": (0.0515, 0.114, 0.02),
    "ieee_very_inverse": (19.61, 0.491, 2.0),
    "ieee_extremely_inverse": (28.2, 0.1217, 2.0),
}

SUPPORTED_CURVES = (
    "iec_standard_inverse",
    "iec_very_inverse",
    "iec_extremely_inverse",
    "definitive_time",
    "ieee_moderately_inverse",
    "ieee_very_inverse",
    "ieee_extremely_inverse",
)


def curve_time(curve: str, multiple_of_pickup: float, tms: float) -> float | None:
    """Operating time (s) for a multiple-of-pickup M; None when M <= 1 (no trip)."""
    if multiple_of_pickup <= 1.0:
        return None
    m = multiple_of_pickup
    if curve == "iec_standard_inverse":
        return tms * 0.14 / (m**0.02 - 1.0)
    if curve == "iec_very_inverse":
        return tms * 13.5 / (m - 1.0)
    if curve == "iec_extremely_inverse":
        return tms * 80.0 / (m**2 - 1.0)
    if curve == "definitive_time":
        return float(tms)
    if curve in _IEEE_COEFFS:
        a, b, p = _IEEE_COEFFS[curve]
        return tms * (a / (m**p - 1.0) + b)
    raise ValueError(f"unsupported relay curve: {curve!r} (supported: {', '.join(SUPPORTED_CURVES)})")


def pickup_secondary_a(relay: Relay) -> float:
    """Secondary-referred pickup setting implied by the primary pickup and CT ratio."""
    return relay.pickup_a * relay.ct_secondary_a / relay.ct_primary_a


def relay_operating_time(relay: Relay, fault_current_a: float) -> float | None:
    """Operating time at the relay's pickup multiple for a given fault current."""
    if fault_current_a <= 0:
        return None
    return curve_time(relay.curve, fault_current_a / relay.pickup_a, relay.tms)


def clearing_times_from_relays(
    grid: VoltGrid,
    fault_currents_a: dict[str, float],
    breaker_time_s: float = 0.05,
) -> dict[str, dict]:
    """Per-bus clearing times derived from TCC curves (A3 remainder).

    For each bus with a fault current, the protecting relay is the fastest
    in-service relay assigned to that bus whose curve trips at the fault
    current. Clearing time = relay operating time + breaker time.
    Buses without a tripping relay are omitted (caller falls back to a
    default clearing time).
    """
    by_bus: dict[str, list[Relay]] = {}
    for relay in grid.relays:
        by_bus.setdefault(relay.bus, []).append(relay)
    out: dict[str, dict] = {}
    for bus_id, fault_a in fault_currents_a.items():
        best: tuple[float, Relay] | None = None
        for relay in by_bus.get(bus_id, []):
            t = relay_operating_time(relay, float(fault_a))
            if t is not None and (best is None or t < best[0]):
                best = (t, relay)
        if best is not None:
            relay_time, relay = best
            out[bus_id] = {
                "time_s": relay_time + breaker_time_s,
                "relay_time_s": relay_time,
                "breaker_time_s": breaker_time_s,
                "relay_id": relay.id,
            }
    return out


def _curve_points(relay: Relay, fault_current_a: float | None) -> list[dict]:
    """Log-spaced (current, time) points for plotting one relay curve."""
    hi_multiple = 20.0
    if fault_current_a:
        hi_multiple = max(hi_multiple, (fault_current_a * 1.25) / relay.pickup_a)
    points: list[dict] = []
    for i in range(41):
        multiple = 1.05 * (hi_multiple / 1.05) ** (i / 40.0)
        t = curve_time(relay.curve, multiple, relay.tms)
        if t is not None and math.isfinite(t):
            points.append({"current_a": round(relay.pickup_a * multiple, 3), "time_s": round(t, 6)})
    return points


def coordination_report(
    grid: VoltGrid,
    fault_currents_a: dict[str, float] | None = None,
) -> dict:
    """Relay operating times, pair CTI margins, and plottable TCC curves.

    `fault_currents_a` maps bus id -> fault current (A) at that bus (typically
    short-circuit Ik'' from the SC study). Relays on buses without a fault
    current still get curves, but no operating time or pair verdict.
    """
    fault_currents_a = fault_currents_a or {}
    relays_by_id = {relay.id: relay for relay in grid.relays}

    relay_rows: list[dict] = []
    curves: dict[str, list[dict]] = {}
    for relay in grid.relays:
        fault_a = fault_currents_a.get(relay.bus)
        relay_rows.append(
            {
                "id": relay.id,
                "name": relay.name or relay.id,
                "bus": relay.bus,
                "curve": relay.curve,
                "ct_primary_a": relay.ct_primary_a,
                "ct_secondary_a": relay.ct_secondary_a,
                "pickup_a": relay.pickup_a,
                "pickup_secondary_a": round(pickup_secondary_a(relay), 4),
                "tms": relay.tms,
                "fault_current_a": fault_a,
                "operating_time_s": (
                    round(relay_operating_time(relay, fault_a), 6)
                    if fault_a and relay_operating_time(relay, fault_a) is not None
                    else None
                ),
            }
        )
        curves[relay.id] = _curve_points(relay, fault_a)

    pair_rows: list[dict] = []
    for pair in grid.coordination_pairs:
        downstream = relays_by_id[pair.downstream_relay]
        upstream = relays_by_id[pair.upstream_relay]
        fault_a = fault_currents_a.get(downstream.bus)
        t_down = relay_operating_time(downstream, fault_a) if fault_a else None
        t_up = relay_operating_time(upstream, fault_a) if fault_a else None
        margin = (t_up - t_down) if (t_up is not None and t_down is not None) else None
        pair_rows.append(
            {
                "id": pair.id,
                "upstream_relay": pair.upstream_relay,
                "downstream_relay": pair.downstream_relay,
                "fault_bus": downstream.bus,
                "fault_current_a": fault_a,
                "downstream_time_s": round(t_down, 6) if t_down is not None else None,
                "upstream_time_s": round(t_up, 6) if t_up is not None else None,
                "margin_s": round(margin, 6) if margin is not None else None,
                "required_cti_s": pair.required_cti_s,
                "pass": (margin is not None and margin >= pair.required_cti_s),
            }
        )

    return {
        "relays": relay_rows,
        "pairs": pair_rows,
        "curves": curves,
        "all_pairs_pass": bool(pair_rows) and all(row["pass"] for row in pair_rows),
    }
