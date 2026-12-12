"""IEEE 519 harmonic compliance screening helpers."""

from __future__ import annotations

IEEE519_TABLE = [
    (20, 4.0, 2.0, 1.5, 0.6, 0.3, 5.0),
    (50, 7.0, 3.5, 2.5, 1.0, 0.5, 8.0),
    (100, 10.0, 4.5, 4.0, 1.5, 0.7, 12.0),
    (1000, 12.0, 5.5, 5.0, 2.0, 1.0, 15.0),
    (float("inf"), 15.0, 7.0, 6.0, 2.5, 1.4, 20.0),
]


def _row(ratio):
    for r in IEEE519_TABLE:
        if ratio < r[0]:
            return r
    return IEEE519_TABLE[-1]


def ieee519_compliance(isc_ka, il_ka, harmonic_currents_pct):
    ratio = isc_ka / il_ka if il_ka else float("inf")
    row = _row(ratio)
    limits = [row[1], row[2], row[3], row[4], row[5]]
    # map order->limit bucket
    def bucket(order):
        if order < 11:
            return 0
        if order < 17:
            return 1
        if order < 23:
            return 2
        if order < 35:
            return 3
        return 4

    per_order = {}
    for order, pct in harmonic_currents_pct.items():
        lim = limits[bucket(order)]
        per_order[order] = {"limit_pct": lim, "actual_pct": pct, "pass": pct <= lim}
    tdd = sum(harmonic_currents_pct.values())
    tdd_limit = row[6]
    overall = all(v["pass"] for v in per_order.values()) and tdd <= tdd_limit
    return {
        "isc_il_ratio": ratio,
        "per_order": per_order,
        "tdd_actual_pct": tdd,
        "tdd_limit_pct": tdd_limit,
        "overall_pass": overall,
    }
