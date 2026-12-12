"""E4 compliance dashboard core."""

from __future__ import annotations

import re

from voltengine.checks.model_check import check_model
from voltengine.checks.rules import evaluate_load_flow, evaluate_short_circuit
from voltengine.solvers.studies import run_load_flow, run_short_circuit

_CONDITION_RE = re.compile(r"^\s*total_load_kw\s*(>=|<=|>|<|==)\s*([0-9.]+)\s*$")
_TRAFO_LOADING_RE = re.compile(r"^\s*transformer_loading_percent\s*<=\s*([0-9.]+)\s*$")
_SUBSTATION_REVIEW_RE = re.compile(r"^\s*substation_review_required\s*==\s*true\s*$", re.IGNORECASE)


def _field(obj, name, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def _reference(section):
    if isinstance(section, dict):
        reference = section.get("reference")
        return str(reference) if reference is not None else None
    return None


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _fmt(value):
    number = _num(value)
    if number is None:
        return str(value)
    return f"{number:g}"


def _fmt_value(value):
    number = _num(value)
    if number is None:
        return str(value)
    if abs(number) >= 10:
        return f"{number:.1f}"
    return f"{number:.3f}"


def _check(check_id, label, category, status, detail, reference=None, element=None, value=None, limit=None):
    return {
        "id": check_id,
        "label": label,
        "category": category,
        "status": status,
        "detail": detail,
        "reference": reference,
        "element": element,
        "value": value,
        "limit": limit,
    }


def _severity(violation):
    return str(_field(violation, "severity", "") or "").lower()


def _element_id(violation):
    element = _field(violation, "element", None)
    return str(element) if element is not None else None


def _status_from_violations(violations):
    if any(_severity(v) == "critical" for v in violations):
        return "fail"
    if any(_severity(v) == "warning" for v in violations):
        return "warning"
    return "pass"


def _worst_violation(violations):
    if not violations:
        return None
    critical = [v for v in violations if _severity(v) == "critical"]
    pool = critical or list(violations)

    def key(violation):
        value = _num(_field(violation, "value"))
        limit = _num(_field(violation, "limit"))
        if value is None or limit is None:
            return -1.0
        denom = abs(limit) if limit else 1.0
        return abs(value - limit) / denom

    return max(pool, key=key)


def _violation_text(violation):
    element = _element_id(violation) or "?"
    message = _field(violation, "message", "") or ""
    return f"{element}: {message}"


def _converged(results):
    if results is None:
        return False
    value = _field(results, "converged", True)
    return True if value is None else bool(value)


def _unavailable_detail(error, results, not_run_detail, default_detail):
    if error is not None:
        return str(error)[:200]
    if results is None:
        return not_run_detail
    if not _converged(results):
        messages = _field(results, "messages", []) or []
        if isinstance(messages, (list, tuple)):
            joined = "; ".join(str(m) for m in messages)
        else:
            joined = str(messages)
        return (joined or default_detail)[:200]
    return None


def _operating_map(results, name):
    mapping = _field(results, name, {}) if results is not None else {}
    return mapping if isinstance(mapping, dict) else {}


def build_dashboard(grid, pack=None, *, lf=None, sc=None, run_sc=True) -> dict:
    pack_id_raw = _field(pack, "id", None) if pack is not None else None
    pack_version_raw = _field(pack, "version", None) if pack is not None else None
    pack_id = str(pack_id_raw) if pack_id_raw is not None else None
    pack_version = str(pack_version_raw) if pack_version_raw is not None else None
    rules_raw = _field(pack, "rules", None) if pack is not None else None
    rules = rules_raw if isinstance(rules_raw, dict) else {}

    lf_error = None
    if lf is None:
        try:
            lf = run_load_flow(grid, rules=rules)
        except Exception as exc:
            lf_error = exc

    sc_error = None
    if sc is None and run_sc:
        try:
            sc = run_short_circuit(grid, rules=rules)
        except Exception as exc:
            sc_error = exc

    lf_unavailable = _unavailable_detail(
        lf_error, lf, "Load flow study not available.", "Load flow did not converge."
    )
    sc_unavailable = _unavailable_detail(
        sc_error, sc, "Short-circuit study not run.", "Short-circuit study did not converge."
    )

    lf_violations: list = []
    if lf is not None and lf_unavailable is None:
        try:
            lf_violations = list(evaluate_load_flow(grid, lf, rules) or [])
        except Exception as exc:
            stored = _field(lf, "violations", None)
            if stored:
                try:
                    lf_violations = list(stored)
                except Exception:
                    lf_violations = []
                    lf_unavailable = str(exc)[:200]
            else:
                lf_unavailable = str(exc)[:200]

    sc_violations: list = []
    if sc is not None and sc_unavailable is None:
        try:
            sc_violations = list(evaluate_short_circuit(grid, sc, rules) or [])
        except Exception as exc:
            stored = _field(sc, "violations", None)
            if stored:
                try:
                    sc_violations = list(stored)
                except Exception:
                    sc_violations = []
                    sc_unavailable = str(exc)[:200]
            else:
                sc_unavailable = str(exc)[:200]

    checks: list[dict] = []

    try:
        model_violations = list(check_model(grid) or [])
    except Exception as exc:
        checks.append(
            _check(
                "model.topology",
                "Model topology",
                "Model",
                "not_evaluated",
                str(exc)[:200],
            )
        )
    else:
        if not model_violations:
            checks.append(
                _check(
                    "model.topology",
                    "Model topology",
                    "Model",
                    "pass",
                    "No topology/model violations.",
                    value=0,
                    limit=0,
                )
            )
        else:
            detail = (
                f"{len(model_violations)} topology/model violation(s): "
                + "; ".join(_violation_text(v) for v in model_violations[:3])
            )
            checks.append(
                _check(
                    "model.topology",
                    "Model topology",
                    "Model",
                    "fail",
                    detail,
                    element=_element_id(model_violations[0]),
                    value=len(model_violations),
                    limit=0,
                )
            )

    load_flow_cfg = _as_dict(rules.get("load_flow"))

    def emit_lf_check(check_id, label, cfg, rule_name, context_detail, pass_detail, missing_detail):
        reference = _reference(cfg)
        if not isinstance(cfg, dict) or not cfg:
            checks.append(
                _check(check_id, label, "Load flow", "not_evaluated", missing_detail, reference=reference)
            )
            return
        if lf_unavailable is not None:
            checks.append(
                _check(check_id, label, "Load flow", "not_evaluated", lf_unavailable, reference=reference)
            )
            return
        violations = [v for v in lf_violations if _field(v, "rule", None) == rule_name]
        status = _status_from_violations(violations)
        if violations:
            worst = _worst_violation(violations)
            value = _num(_field(worst, "value"))
            limit = _num(_field(worst, "limit"))
            detail = (
                (f"{context_detail} " if context_detail else "")
                + f"{len(violations)} violation(s); worst {_violation_text(worst)} "
                + f"(value {_fmt_value(value) if value is not None else '?'}, "
                + f"limit {_fmt_value(limit) if limit is not None else '?'})."
            )
            checks.append(
                _check(
                    check_id,
                    label,
                    "Load flow",
                    status,
                    detail,
                    reference=reference,
                    element=_element_id(worst),
                    value=_field(worst, "value", None),
                    limit=_field(worst, "limit", None),
                )
            )
        else:
            checks.append(
                _check(check_id, label, "Load flow", status, pass_detail, reference=reference)
            )

    bus_voltage_cfg = load_flow_cfg.get("bus_voltage_pu")
    bus_results = _operating_map(lf, "buses") if lf is not None and lf_unavailable is None else {}
    bus_values = []
    for result in bus_results.values():
        vm = _num(_field(result, "vm_pu"))
        if vm is not None:
            bus_values.append(vm)
    if bus_values:
        bus_context = (
            f"Bus voltage range {min(bus_values):.3f}–{max(bus_values):.3f} pu "
            f"over {len(bus_values)} bus(es)."
        )
        if isinstance(bus_voltage_cfg, dict) and bus_voltage_cfg:
            normal_min = bus_voltage_cfg.get("normal_min")
            normal_max = bus_voltage_cfg.get("normal_max")
            if normal_min is not None and normal_max is not None:
                bus_context += f" Pack band {_fmt(normal_min)}–{_fmt(normal_max)} pu."
        bus_pass_detail = bus_context + " All buses within the pack band."
    else:
        bus_context = "No bus voltage results available."
        bus_pass_detail = bus_context
    emit_lf_check(
        "load_flow.bus_voltage",
        "Bus voltage",
        bus_voltage_cfg,
        "load_flow.bus_voltage_pu",
        bus_context,
        bus_pass_detail,
        "No bus_voltage_pu limits in pack rules; bus voltage not evaluated.",
    )

    thermal_cfg = load_flow_cfg.get("thermal_loading_percent")
    branch_loadings: dict[str, float] = {}
    if lf is not None and lf_unavailable is None:
        for mapping_name in ("lines", "transformers"):
            for element_id, result in _operating_map(lf, mapping_name).items():
                loading = _num(_field(result, "loading_percent"))
                if loading is not None:
                    branch_loadings[str(element_id)] = loading
    if branch_loadings:
        max_element, max_loading = max(branch_loadings.items(), key=lambda item: item[1])
        thermal_context = f"Max branch loading {max_loading:.1f}% ({max_element})."
        thermal_pass_detail = thermal_context + " No thermal violations."
    else:
        thermal_context = "No branch loading results available."
        thermal_pass_detail = thermal_context
    emit_lf_check(
        "load_flow.thermal",
        "Thermal loading",
        thermal_cfg,
        "load_flow.thermal_loading_percent",
        thermal_context,
        thermal_pass_detail,
        "No thermal_loading_percent limits in pack rules; thermal loading not evaluated.",
    )

    voltage_drop_cfg = load_flow_cfg.get("voltage_drop_percent")
    emit_lf_check(
        "load_flow.voltage_drop",
        "Voltage drop",
        voltage_drop_cfg,
        "load_flow.voltage_drop_percent",
        "",
        "No voltage-drop violations.",
        "No voltage_drop_percent limits in pack rules; voltage drop not evaluated.",
    )

    short_circuit_cfg = _as_dict(rules.get("short_circuit"))
    breaker_reference = _reference(short_circuit_cfg)
    switches = _field(grid, "switches", []) or []
    try:
        switch_list = list(switches)
    except Exception:
        switch_list = []
    rated_breakers = [
        switch
        for switch in switch_list
        if str(_field(switch, "kind", "") or "") == "CB"
        and _field(switch, "rated_breaking_ka", None) is not None
    ]
    if not rated_breakers:
        checks.append(
            _check(
                "short_circuit.breaker_duty",
                "Breaker duty",
                "Short circuit",
                "not_evaluated",
                "No rated circuit breakers modelled.",
                reference=breaker_reference,
            )
        )
    elif sc_unavailable is not None:
        checks.append(
            _check(
                "short_circuit.breaker_duty",
                "Breaker duty",
                "Short circuit",
                "not_evaluated",
                sc_unavailable,
                reference=breaker_reference,
            )
        )
    else:
        status = _status_from_violations(sc_violations)
        if sc_violations:
            worst = _worst_violation(sc_violations)
            value = _num(_field(worst, "value"))
            limit = _num(_field(worst, "limit"))
            detail = (
                f"{len(sc_violations)} breaker-duty violation(s); worst {_violation_text(worst)} "
                + f"(value {_fmt_value(value) if value is not None else '?'}, "
                + f"limit {_fmt_value(limit) if limit is not None else '?'})."
            )
            checks.append(
                _check(
                    "short_circuit.breaker_duty",
                    "Breaker duty",
                    "Short circuit",
                    status,
                    detail,
                    reference=breaker_reference,
                    element=_element_id(worst),
                    value=_field(worst, "value", None),
                    limit=_field(worst, "limit", None),
                )
            )
        else:
            checks.append(
                _check(
                    "short_circuit.breaker_duty",
                    "Breaker duty",
                    "Short circuit",
                    status,
                    f"No breaker-duty violations among {len(rated_breakers)} rated circuit breaker(s).",
                    reference=breaker_reference,
                )
            )

    loads = _field(grid, "loads", []) or []
    try:
        load_list = list(loads)
    except Exception:
        load_list = []
    total_load_kw = 0.0
    for load in load_list:
        if _field(load, "in_service", True) is False:
            continue
        p_mw = _num(_field(load, "p_mw", 0.0)) or 0.0
        scaling = _num(_field(load, "scaling", 1.0))
        if scaling is None:
            scaling = 1.0
        total_load_kw += p_mw * scaling
    total_load_kw *= 1000.0

    triggers = rules.get("conditional_triggers")
    if not isinstance(triggers, list):
        triggers = []
    for index, trigger in enumerate(triggers):
        if not isinstance(trigger, dict):
            continue
        trigger_id = trigger.get("id")
        check_id = f"trigger.{trigger_id or index}"
        description = trigger.get("description")
        label = str(description) if description else str(trigger_id or check_id)
        reference_raw = trigger.get("reference")
        reference = str(reference_raw) if reference_raw is not None else None
        condition_raw = trigger.get("condition")
        condition_match = _CONDITION_RE.match(condition_raw) if isinstance(condition_raw, str) else None
        threshold = None
        operator = None
        if condition_match:
            operator = condition_match.group(1)
            threshold = _num(condition_match.group(2))
        if condition_match is None or threshold is None:
            checks.append(
                _check(
                    check_id,
                    label,
                    "Conditional triggers",
                    "not_evaluated",
                    f"condition not evaluable by dashboard: {condition_raw}",
                    reference=reference,
                )
            )
            continue

        if operator == ">":
            condition_true = total_load_kw > threshold
        elif operator == ">=":
            condition_true = total_load_kw >= threshold
        elif operator == "<":
            condition_true = total_load_kw < threshold
        elif operator == "<=":
            condition_true = total_load_kw <= threshold
        else:
            condition_true = total_load_kw == threshold

        if not condition_true:
            checks.append(
                _check(
                    check_id,
                    label,
                    "Conditional triggers",
                    "pass",
                    f"Not triggered (total load {_fmt(total_load_kw)} kW)",
                    reference=reference,
                    value=total_load_kw,
                    limit=threshold,
                )
            )
            continue

        check_raw = trigger.get("check")
        if isinstance(check_raw, str) and _SUBSTATION_REVIEW_RE.match(check_raw):
            checks.append(
                _check(
                    check_id,
                    label,
                    "Conditional triggers",
                    "warning",
                    f"Triggered: substation review required above {_fmt(threshold)} kW "
                    f"(total load {_fmt(total_load_kw)} kW). See reference.",
                    reference=reference,
                    value=total_load_kw,
                    limit=threshold,
                )
            )
            continue

        trafo_match = _TRAFO_LOADING_RE.match(check_raw) if isinstance(check_raw, str) else None
        if trafo_match:
            trafo_limit = _num(trafo_match.group(1))
            if trafo_limit is None:
                checks.append(
                    _check(
                        check_id,
                        label,
                        "Conditional triggers",
                        "not_evaluated",
                        f"check expression not evaluable: {check_raw}",
                        reference=reference,
                    )
                )
                continue
            if lf_unavailable is not None:
                checks.append(
                    _check(
                        check_id,
                        label,
                        "Conditional triggers",
                        "not_evaluated",
                        lf_unavailable,
                        reference=reference,
                        limit=trafo_limit,
                    )
                )
                continue
            trafo_results = _operating_map(lf, "transformers") if lf is not None else {}
            trafo_loadings: dict[str, float] = {}
            for element_id, result in trafo_results.items():
                loading = _num(_field(result, "loading_percent"))
                if loading is not None:
                    trafo_loadings[str(element_id)] = loading
            if not trafo_loadings:
                checks.append(
                    _check(
                        check_id,
                        label,
                        "Conditional triggers",
                        "not_evaluated",
                        "No transformer loading results available to evaluate trigger.",
                        reference=reference,
                        limit=trafo_limit,
                    )
                )
                continue
            worst_id, max_loading = max(trafo_loadings.items(), key=lambda item: item[1])
            if max_loading > trafo_limit:
                severity_raw = trigger.get("severity")
                severity = str(severity_raw).lower() if severity_raw is not None else ""
                if severity == "critical":
                    status = "fail"
                elif severity in ("warning", "fail"):
                    status = severity
                else:
                    status = "warning"
                checks.append(
                    _check(
                        check_id,
                        label,
                        "Conditional triggers",
                        status,
                        f"Triggered (total load {_fmt(total_load_kw)} kW): transformer {worst_id} "
                        f"loading {_fmt_value(max_loading)}% exceeds {_fmt(trafo_limit)}% limit.",
                        reference=reference,
                        element=worst_id,
                        value=max_loading,
                        limit=trafo_limit,
                    )
                )
            else:
                checks.append(
                    _check(
                        check_id,
                        label,
                        "Conditional triggers",
                        "pass",
                        f"Triggered (total load {_fmt(total_load_kw)} kW): max transformer loading "
                        f"{_fmt_value(max_loading)}% within {_fmt(trafo_limit)}% limit.",
                        reference=reference,
                        value=max_loading,
                        limit=trafo_limit,
                    )
                )
            continue

        checks.append(
            _check(
                check_id,
                label,
                "Conditional triggers",
                "not_evaluated",
                f"check expression not evaluable: {check_raw}",
                reference=reference,
            )
        )

    earthing_cfg = rules.get("earthing")
    if earthing_cfg:
        earthing = _as_dict(earthing_cfg)
        parts = []
        building = earthing.get("building_system_max_ohm")
        if building is not None:
            parts.append(f"building <= {_fmt(building)} Ω")
        mesh = earthing.get("substation_mesh_max_ohm")
        if mesh is not None:
            parts.append(f"substation mesh <= {_fmt(mesh)} Ω")
        if parts:
            detail = (
                f"Pack documents earthing limits ({', '.join(parts)}) "
                "— evaluate with the Earthing study."
            )
        else:
            detail = "Pack documents earthing limits — evaluate with the Earthing study."
        checks.append(
            _check(
                "earthing.documented_limits",
                "Earthing documented limits",
                "Earthing",
                "not_evaluated",
                detail,
                reference=_reference(earthing),
            )
        )

    protection_cfg = rules.get("protection_coordination")
    relays = _field(grid, "relays", []) or []
    try:
        has_relays = bool(relays)
    except Exception:
        has_relays = False
    if protection_cfg or has_relays:
        checks.append(
            _check(
                "protection.coordination",
                "Protection coordination",
                "Protection",
                "not_evaluated",
                "Evaluate with the TCC coordination study (drawer tab).",
                reference=_reference(_as_dict(protection_cfg)),
            )
        )

    harmonics_cfg = rules.get("harmonics")
    if harmonics_cfg:
        checks.append(
            _check(
                "harmonics.thd",
                "Harmonic THD",
                "Harmonics",
                "not_evaluated",
                "Evaluate with the Harmonic scan study.",
                reference=_reference(_as_dict(harmonics_cfg)),
            )
        )

    arc_flash_cfg = rules.get("arc_flash")
    if arc_flash_cfg:
        checks.append(
            _check(
                "arc_flash.limits",
                "Arc flash limits",
                "Arc flash",
                "not_evaluated",
                "Evaluate with the Arc flash study.",
                reference=_reference(_as_dict(arc_flash_cfg)),
            )
        )

    counts = {"pass": 0, "fail": 0, "warning": 0, "not_evaluated": 0, "total": len(checks)}
    for check in checks:
        if check["status"] in counts:
            counts[check["status"]] += 1

    if counts["fail"]:
        overall = "fail"
    elif counts["warning"]:
        overall = "warning"
    elif counts["not_evaluated"]:
        overall = "not_evaluated"
    else:
        overall = "pass"

    summary = [
        f"Compliance dashboard ({pack_id or 'no pack'}): {overall.upper()} — "
        f"{counts['pass']} pass, {counts['fail']} fail, {counts['warning']} warning, "
        f"{counts['not_evaluated']} not evaluated."
    ]
    non_pass_lines = [
        f"{check['status'].upper()} · {check['label']} — {check['detail']}"
        for check in checks
        if check["status"] != "pass"
    ]
    summary.extend(non_pass_lines[:12])
    summary.append(
        f"Counts: {counts['pass']} pass, {counts['fail']} fail, {counts['warning']} warning, "
        f"{counts['not_evaluated']} not evaluated ({counts['total']} checks)."
    )

    return {
        "pack_id": pack_id,
        "pack_version": pack_version,
        "overall": overall,
        "counts": counts,
        "checks": checks,
        "summary": summary,
    }
