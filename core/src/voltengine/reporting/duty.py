"""Breaker duty tables derived from short-circuit results."""

from __future__ import annotations

import math

from voltengine.cgm.models import StudyResults, VoltGrid


def breaker_duty_table(
    grid: VoltGrid, sc_result: StudyResults, margin_percent: float = 10.0
) -> list[dict]:
    """Breaker duty per circuit-breaker switch, sorted by switch id.

    Each row: ``switch_id, bus, element, ikss_ka, ip_ka,
    rated_breaking_ka, rated_making_ka, breaking_utilization_percent,
    making_utilization_percent, status`` where status is one of:

    * ``no-duty`` — the switch bus has no short-circuit result
    * ``no-rating`` — no breaker breaking rating is specified
    * ``critical`` — Ik'' (or peak ip) exceeds its rating
    * ``warning`` — Ik'' (or peak ip) lies within ``margin_percent`` of its rating
    * ``ok`` — otherwise

    The margin logic mirrors ``checks.rules.evaluate_short_circuit`` (critical
    above the rating, warning within the safety margin). Pure function: it never
    mutates ``grid`` or ``sc_result``.
    """
    margin = float(margin_percent) / 100.0
    duties = sc_result.short_circuit or {}
    rows: list[dict] = []
    for switch in sorted(grid.switches, key=lambda item: item.id):
        if switch.kind != "CB":
            continue
        fault = duties.get(switch.bus)
        row = {
            "switch_id": switch.id,
            "bus": switch.bus,
            "element": switch.element,
            "ikss_ka": None,
            "ip_ka": None,
            "rated_breaking_ka": switch.rated_breaking_ka,
            "rated_making_ka": switch.rated_making_ka,
            "breaking_utilization_percent": None,
            "making_utilization_percent": None,
            "status": "no-duty",
        }
        if fault is None:
            rows.append(row)
            continue
        row["ikss_ka"] = fault.ikss_ka
        row["ip_ka"] = fault.ip_ka
        duty_missing = (
            fault.ikss_ka is None or math.isnan(fault.ikss_ka)
        )
        if duty_missing or switch.rated_breaking_ka is None:
            row["status"] = "no-duty" if duty_missing else "no-rating"
            rows.append(row)
            continue
        row["breaking_utilization_percent"] = (
            100.0 * fault.ikss_ka / switch.rated_breaking_ka
        )
        if switch.rated_making_ka is not None and fault.ip_ka is not None:
            row["making_utilization_percent"] = (
                100.0 * fault.ip_ka / switch.rated_making_ka
            )
        breaking_over = fault.ikss_ka > switch.rated_breaking_ka
        making_over = (
            row["making_utilization_percent"] is not None
            and row["making_utilization_percent"] > 100.0
        )
        breaking_near = fault.ikss_ka > (1.0 - margin) * switch.rated_breaking_ka
        making_near = (
            row["making_utilization_percent"] is not None
            and row["making_utilization_percent"] > (1.0 - margin) * 100.0
        )
        if breaking_over or making_over:
            row["status"] = "critical"
        elif breaking_near or making_near:
            row["status"] = "warning"
        else:
            row["status"] = "ok"
        rows.append(row)
    return rows
