"""DER time-series optimisation backed by PyPSA (linear dispatch LP).

Maps a VoltGrid onto a PyPSA network and solves a unit-commitment-free
linear dispatch over hourly snapshots with HiGHS:

- External grids and synchronous generators become dispatchable Generators.
- Static generators (PV / wind / other) become Generators bounded by a
  ``p_max_pu`` time series, so curtailment is implicit in the LP and is
  post-computed as available minus dispatched energy.
- Lines and transformers become Lines (transformers use their %vk / %vkr
  as per-unit x / r on their own rating).
- Batteries become StorageUnits with 0.95 store / dispatch efficiency.
- Loads become Loads with a ``p_set`` time series (MW per snapshot).

PyPSA and pandas are imported lazily: this module is importable without
the optional ``pypsa`` extra installed, and raises a RuntimeError with an
install hint only when optimisation is actually requested.

Conventions and limits (deliberate simplifications, all reported in the
returned ``notes``):

- One snapshot is one hour (weight 1.0), whatever the snapshot spacing.
- The LP is a transport / linearised-flow model: reactive power, voltage
  magnitudes and losses are not modelled. Line loading is therefore
  ``|p0|`` (and ``q0`` when PyPSA reports it) against ``s_nom``.
- The external grid is a generator with ``p >= 0``: it can supply energy
  but cannot absorb export. Sites that export surplus beyond local load
  plus storage charging will show that surplus as PV/wind curtailment.
- Renewable marginal cost is 0 by default, so the LP curtails only when
  it physically must; curtailment is computed honestly afterwards.
"""

from __future__ import annotations

import math
import random
from typing import Any

_INSTALL_HINT = 'pip install "voltengine[pypsa]"'
_EPS_PU = 1e-8
_MAX_SNAPSHOTS = 8760


def _import_pypsa():
    try:
        import pandas as pd
        import pypsa
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise RuntimeError(
            f"PyPSA optimisation requires the optional pypsa extra: "
            f"{_INSTALL_HINT} — note the packaged desktop sidecar excludes "
            f"the PyPSA stack by design (installer size), so this study is "
            f"available in the Python/API install only (original error: {exc})"
        ) from exc
    return pypsa, pd


# --------------------------------------------------------------------------- snapshots / profiles


def _resolve_snapshots(pd, hours, snapshots) -> tuple[Any, list[str]]:
    notes: list[str] = []
    if snapshots is None:
        periods = _coerce_periods(hours, notes, label="hours")
        return pd.date_range("2026-01-01", periods=periods, freq="h"), notes
    if isinstance(snapshots, bool):
        raise ValueError("snapshots must be an int count or a sequence of ISO timestamps")
    if isinstance(snapshots, int):
        periods = _coerce_periods(snapshots, notes, label="snapshots")
        return pd.date_range("2026-01-01", periods=periods, freq="h"), notes
    values = list(snapshots)
    if not values:
        raise ValueError("snapshots sequence is empty")
    try:
        index = pd.DatetimeIndex(pd.to_datetime(values))
    except Exception as exc:
        raise ValueError(f"could not parse snapshots as timestamps: {exc}") from exc
    if len(index) > _MAX_SNAPSHOTS:
        raise ValueError(f"too many snapshots: {len(index)} > {_MAX_SNAPSHOTS}")
    return index, notes


def _coerce_periods(value, notes: list[str], label: str) -> int:
    if value is None:
        value = _MAX_SNAPSHOTS
    try:
        periods = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a positive integer, got {value!r}") from exc
    if periods < 1:
        raise ValueError(f"{label} must be >= 1, got {periods}")
    if periods > _MAX_SNAPSHOTS:
        notes.append(f"{label} requested {periods}; capped at {_MAX_SNAPSHOTS} snapshots (one year)")
        periods = _MAX_SNAPSHOTS
    return periods


def _validate_profile(name: str, profile, periods: int) -> list[float] | None:
    if profile is None:
        return None
    try:
        values = [float(v) for v in profile]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a sequence of numbers: {exc}") from exc
    if len(values) != periods:
        raise ValueError(f"{name} has length {len(values)} but {periods} snapshots were requested")
    if any(not math.isfinite(v) for v in values):
        raise ValueError(f"{name} contains non-finite values")
    return values


_DAILY_LOAD_SHAPE = [
    0.45, 0.42, 0.40, 0.40, 0.42, 0.48,  # 00-05 night valley
    0.60, 0.75, 0.85, 0.88, 0.90, 0.92,  # 06-11 morning ramp / plateau
    0.90, 0.88, 0.85, 0.84, 0.86, 0.92,  # 12-17 afternoon / evening ramp
    1.00, 0.98, 0.90, 0.78, 0.62, 0.52,  # 18-23 evening peak then decay
]


def _synth_load_profile(index) -> list[float]:
    raw = []
    for ts in index:
        seasonal = 1.0 + 0.12 * math.cos(2.0 * math.pi * (ts.dayofyear - 15) / 365.0)
        raw.append(_DAILY_LOAD_SHAPE[ts.hour] * seasonal)
    peak = max(raw) if raw else 0.0
    if peak > 0:
        raw = [v / peak for v in raw]
    return raw


def _synth_pv_profile(index) -> list[float]:
    values = []
    for ts in index:
        hour = ts.hour
        if 6 <= hour <= 19:
            bell = math.exp(-((hour - 13) ** 2) / (2.0 * 2.8**2))
        else:
            bell = 0.0
        seasonal = 0.65 + 0.35 * math.sin(2.0 * math.pi * (ts.dayofyear - 80) / 365.0)
        seasonal = min(1.0, max(0.05, seasonal))
        values.append(min(1.0, max(0.0, bell * seasonal)))
    return values


def _synth_wind_profile(index, seed: int = 20260101) -> list[float]:
    rng = random.Random(seed)
    mean_target = 0.35
    state = mean_target
    values = []
    for _ in index:
        state = mean_target + 0.92 * (state - mean_target) + 0.25 * rng.gauss(0.0, 1.0)
        values.append(min(0.98, max(0.02, state)))
    if values:
        mean = sum(values) / len(values)
        if mean > 0:
            values = [min(1.0, max(0.0, v * mean_target / mean)) for v in values]
    return values


def _resolve_profiles(index, load_profile, pv_profile, wind_profile):
    periods = len(index)
    notes: list[str] = []
    load = _validate_profile("load_profile", load_profile, periods)
    if load is None:
        load = _synth_load_profile(index)
        notes.append("load_profile synthesised (deterministic daily shape x seasonal factor, peak normalised to 1.0)")
    pv = _validate_profile("pv_profile", pv_profile, periods)
    if pv is None:
        pv = _synth_pv_profile(index)
        notes.append("pv_profile synthesised (solar bell peaking 13h, seasonal amplitude, 0 at night)")
    wind = _validate_profile("wind_profile", wind_profile, periods)
    if wind is None:
        wind = _synth_wind_profile(index)
        notes.append("wind_profile synthesised (seeded smooth pseudo-random, mean ~0.35)")
    return load, pv, wind, notes


# --------------------------------------------------------------------------- helpers


def _cost_from(costs, element_id: str, *keys: str, default: float) -> float:
    if not costs:
        return float(default)
    if element_id in costs:
        try:
            return float(costs[element_id])
        except (TypeError, ValueError):
            pass
    for key in keys:
        if key in costs:
            try:
                return float(costs[key])
            except (TypeError, ValueError):
                pass
    for container_key in ("generators", "static_generators", "external_grids"):
        container = costs.get(container_key)
        if isinstance(container, dict) and element_id in container:
            try:
                return float(container[element_id])
            except (TypeError, ValueError):
                pass
    return float(default)


def _total_peak_load_mw(grid, load_profile) -> float:
    total = sum(
        float(load.p_mw) * float(load.scaling)
        for load in grid.loads
        if load.in_service
    )
    factor = max(load_profile) if load_profile else 1.0
    return max(0.0, total) * max(0.0, factor)


def _validate_bus_refs(grid, bus_by_id: dict) -> None:
    def need(ref: str, owner: str, field: str) -> None:
        if ref not in bus_by_id:
            raise ValueError(f"{owner}.{field} references unknown bus {ref!r}")

    for eg in grid.external_grids:
        if eg.in_service:
            need(eg.bus, eg.id, "bus")
    for ln in grid.lines:
        if ln.in_service:
            need(ln.from_bus, ln.id, "from_bus")
            need(ln.to_bus, ln.id, "to_bus")
    for tr in grid.transformers:
        if tr.in_service:
            need(tr.hv_bus, tr.id, "hv_bus")
            need(tr.lv_bus, tr.id, "lv_bus")
    for coll in (grid.loads, grid.static_generators, grid.generators, grid.storages):
        for el in coll:
            if el.in_service:
                need(el.bus, el.id, "bus")


def _pu(value: float) -> float:
    return max(float(value), _EPS_PU)


def _build_network(
    grid,
    index,
    *,
    load_profile,
    pv_profile,
    wind_profile,
    marginal_costs,
    expandable_storage: bool,
    extra_pv: dict | None = None,
    pv_must_take_bus: str | None = None,
):
    """Build the PyPSA network. Returns a context dict used for accounting."""
    pypsa, pd = _import_pypsa()
    notes: list[str] = []
    periods = len(index)
    bus_by_id = {bus.id: bus for bus in grid.buses}
    _validate_bus_refs(grid, bus_by_id)
    total_peak_mw = _total_peak_load_mw(grid, load_profile)

    n = pypsa.Network()
    n.set_snapshots(index)
    for bus in grid.buses:
        n.add("Bus", bus.id, v_nom=float(bus.vn_kv) * 1000.0)

    gen_p_nom: dict[str, float] = {}
    gen_bus_kind: dict[str, tuple[str, str]] = {}
    renewable_available: dict[str, list[float]] = {}
    p_max_pu: dict[str, list[float]] = {}

    for eg in grid.external_grids:
        if not eg.in_service:
            continue
        p_nom = float(eg.s_sc_max_mva) if eg.s_sc_max_mva else max(1.5 * total_peak_mw, 0.1)
        mc = _cost_from(marginal_costs, eg.id, "grid", "ext_grid", "external_grid", default=80.0)
        n.add("Generator", eg.id, bus=eg.bus, p_nom=p_nom, marginal_cost=mc)
        gen_p_nom[eg.id] = p_nom
        gen_bus_kind[eg.id] = (eg.bus, "grid")

    for gen in grid.generators:
        if not gen.in_service:
            continue
        sn = getattr(gen, "sn_mva", None)
        p_nom = float(sn) if sn else float(gen.p_mw) * 1.25
        if p_nom <= 0:
            notes.append(f"generator {gen.id!r} skipped: non-positive p_nom")
            continue
        mc = _cost_from(marginal_costs, gen.id, "generator", default=50.0)
        n.add("Generator", gen.id, bus=gen.bus, p_nom=p_nom, marginal_cost=mc)
        gen_p_nom[gen.id] = p_nom
        gen_bus_kind[gen.id] = (gen.bus, "generator")

    for sg in grid.static_generators:
        if not sg.in_service:
            continue
        p_nom = float(sg.p_mw) * float(sg.scaling)
        if p_nom <= 0 and sg.sn_mva:
            p_nom = float(sg.sn_mva) * float(sg.scaling)
        if p_nom <= 0:
            notes.append(f"static generator {sg.id!r} skipped: zero rated power")
            continue
        if sg.kind == "pv":
            profile = pv_profile
            mc = _cost_from(marginal_costs, sg.id, "pv", default=0.0)
            if pv_must_take_bus is not None and sg.bus == pv_must_take_bus:
                mc = -1000.0
        elif sg.kind == "wind":
            profile = wind_profile
            mc = _cost_from(marginal_costs, sg.id, "wind", default=0.0)
        else:
            profile = [1.0] * periods
            mc = _cost_from(marginal_costs, sg.id, "other", default=0.0)
        n.add("Generator", sg.id, bus=sg.bus, p_nom=p_nom, marginal_cost=mc)
        gen_p_nom[sg.id] = p_nom
        gen_bus_kind[sg.id] = (sg.bus, sg.kind)
        p_max_pu[sg.id] = list(profile)
        if sg.kind in ("pv", "wind"):
            renewable_available[sg.id] = [p_nom * f for f in profile]

    if extra_pv is not None:
        extra_mw = float(extra_pv["p_mw"])
        extra_bus = extra_pv["bus_id"]
        need_bus = extra_bus
        if need_bus not in bus_by_id:
            raise ValueError(f"extra PV references unknown bus {extra_bus!r}")
        if extra_mw > 0:
            extra_id = str(extra_pv.get("id", "__hosting_pv__"))
            n.add(
                "Generator",
                extra_id,
                bus=extra_bus,
                p_nom=extra_mw,
                marginal_cost=float(extra_pv.get("marginal_cost", -1000.0)),
            )
            gen_p_nom[extra_id] = extra_mw
            gen_bus_kind[extra_id] = (extra_bus, "pv")
            p_max_pu[extra_id] = list(pv_profile)
            renewable_available[extra_id] = [extra_mw * f for f in pv_profile]

    for ln in grid.lines:
        if not ln.in_service:
            continue
        vn_kv = float(bus_by_id[ln.from_bus].vn_kv)
        s_single = math.sqrt(3.0) * float(ln.max_i_ka) * vn_kv
        s_total = s_single * int(ln.parallel)
        # Per-unit on the single-circuit base, divided by the parallel count
        # (equivalent impedance of parallel circuits), per the D3 spec.
        r_pu = _pu(float(ln.r_ohm_per_km) * float(ln.length_km) * s_single / (vn_kv**2) / int(ln.parallel))
        x_pu = _pu(float(ln.x_ohm_per_km) * float(ln.length_km) * s_single / (vn_kv**2) / int(ln.parallel))
        n.add("Line", ln.id, bus0=ln.from_bus, bus1=ln.to_bus, s_nom=s_total, x=x_pu, r=r_pu)

    for tr in grid.transformers:
        if not tr.in_service:
            continue
        s_total = float(tr.sn_mva) * int(tr.parallel)
        x_pu = _pu(float(tr.vk_percent) / 100.0)
        r_pu = _pu(float(tr.vkr_percent) / 100.0)
        n.add("Line", tr.id, bus0=tr.hv_bus, bus1=tr.lv_bus, s_nom=s_total, x=x_pu, r=r_pu)

    load_series: dict[str, list[float]] = {}
    for ld in grid.loads:
        if not ld.in_service:
            continue
        base = float(ld.p_mw) * float(ld.scaling)
        load_series[ld.id] = [base * f for f in load_profile]
        n.add("Load", ld.id, bus=ld.bus)
    if load_series:
        n.loads_t.p_set = pd.DataFrame(load_series, index=index)

    if p_max_pu:
        full = {gid: p_max_pu.get(gid, [1.0] * periods) for gid in gen_p_nom}
        n.generators_t.p_max_pu = pd.DataFrame(full, index=index)

    storage_ids: list[str] = []
    storage_max_e: dict[str, float] = {}
    for st in grid.storages:
        if not st.in_service:
            continue
        p_nom = 0.0
        if st.sn_mva:
            p_nom = float(st.sn_mva)
        elif st.p_mw:
            p_nom = abs(float(st.p_mw))
        elif st.max_e_mwh:
            p_nom = float(st.max_e_mwh) / 2.0
            notes.append(f"storage {st.id!r}: p_nom fell back to max_e/2 = {p_nom} MW")
        if p_nom <= 0:
            notes.append(f"storage {st.id!r} skipped: non-positive p_nom")
            continue
        max_e = float(st.max_e_mwh)
        soc_init = min(max_e, max(0.0, max_e * float(st.soc_percent) / 100.0))
        kwargs: dict[str, Any] = {
            "bus": st.bus,
            "p_nom": p_nom,
            "max_e": max_e,
            "efficiency_dispatch": 0.95,
            "efficiency_store": 0.95,
            "state_of_charge_initial": soc_init,
        }
        if expandable_storage:
            cap_cost = _cost_from(
                marginal_costs, st.id, "storage_capital", "storage", default=10000.0
            )
            kwargs.update(
                {
                    "p_nom_extendable": True,
                    "p_nom_max": 4.0 * p_nom,
                    "e_nom_max": 4.0 * max_e,
                    "capital_cost": cap_cost,
                }
            )
            notes.append(
                f"storage {st.id!r} expandable: p_nom_max/e_nom_max set to 4x with "
                f"capital_cost {cap_cost} (annualised, per MW/m unit as in PyPSA)"
            )
            try:
                n.add("StorageUnit", st.id, **kwargs)
            except Exception:
                kwargs.pop("e_nom_max", None)
                n.add("StorageUnit", st.id, **kwargs)
        else:
            n.add("StorageUnit", st.id, **kwargs)
        storage_ids.append(st.id)
        storage_max_e[st.id] = max_e

    weights = [1.0] * periods
    try:
        objective_weights = n.snapshot_weightings.objective
        candidate = [float(v) for v in objective_weights]
        if len(candidate) == periods and all(math.isfinite(v) for v in candidate):
            weights = candidate
    except Exception:
        pass

    return {
        "network": n,
        "notes": notes,
        "weights": weights,
        "gen_p_nom": gen_p_nom,
        "gen_bus_kind": gen_bus_kind,
        "renewable_available": renewable_available,
        "load_series": load_series,
        "storage_ids": storage_ids,
        "storage_max_e": storage_max_e,
        "total_peak_load_mw": total_peak_mw,
    }


def _solve(n, solver: str):
    try:
        result = n.optimize(
            solver_name=solver,
            log_to_console=False,
            include_objective_constant=False,
        )
    except TypeError:
        result = n.optimize(solver_name=solver, log_to_console=False)
    if isinstance(result, (tuple, list)) and len(result) >= 2:
        return str(result[0]), str(result[1])
    if isinstance(result, (tuple, list)) and len(result) == 1:
        return str(result[0]), ""
    return "", ""


def _series_as_lists(df, columns) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    if df is None:
        return out
    for col in columns:
        try:
            series = df[col]
            out[col] = [float(v) for v in series]
        except Exception:
            continue
    return out


def _max_loading_by_element(n) -> dict[str, float]:
    """Max apparent-power loading (%) per Line (lines + transformers-as-lines)."""
    try:
        p0 = n.lines_t.p0
    except Exception:
        return {}
    try:
        if p0 is None or len(getattr(p0, "columns", [])) == 0:
            return {}
    except Exception:
        return {}
    try:
        s_nom = n.lines.s_nom
    except Exception:
        return {}
    q0 = None
    try:
        q0 = n.lines_t.q0
    except Exception:
        q0 = None
    result: dict[str, float] = {}
    for name in p0.columns:
        try:
            denom = float(s_nom.loc[name]) if hasattr(s_nom, "loc") else float(s_nom[name])
        except Exception:
            continue
        if denom <= 0:
            continue
        p_vals = [float(v) for v in p0[name]]
        if q0 is not None and name in getattr(q0, "columns", []):
            q_vals = [float(v) for v in q0[name]]
            flows = [math.hypot(p, q) for p, q in zip(p_vals, q_vals)]
        else:
            flows = [abs(p) for p in p_vals]
        if flows:
            result[str(name)] = 100.0 * max(flows) / denom
    return result


def _weighted_sum(values, weights) -> float:
    return sum(float(v) * float(w) for v, w in zip(values, weights))


def _empty_result(periods: int, notes: list[str], messages: list[str], status: str) -> dict:
    return {
        "optimal": False,
        "status": status,
        "objective_currency": None,
        "hours": periods,
        "snapshots": periods,
        "dispatched_mw_by_generator": {},
        "total_generation_mwh": 0.0,
        "renewable_mwh": 0.0,
        "curtailed_mwh": 0.0,
        "storage": {},
        "load_mwh": 0.0,
        "unserved_mwh": 0.0,
        "peak_line_loading_percent": None,
        "notes": list(notes),
        "messages": list(messages),
    }


# --------------------------------------------------------------------------- public API


def run_der_optimization(
    grid,
    *,
    hours=8760,
    snapshots=None,
    load_profile=None,
    pv_profile=None,
    wind_profile=None,
    marginal_costs=None,
    expandable_storage=False,
    curtailment_cost=10.0,
    solver="highs",
) -> dict:
    """Run a PyPSA linear dispatch (DER optimisation) over hourly snapshots.

    Args:
        grid: A ``VoltGrid`` (CGM) instance.
        hours: Number of hourly snapshots (capped at 8760) when ``snapshots``
            is not given.
        snapshots: ``None`` (from ``hours``), an int count, or a sequence of
            ISO timestamp strings. One snapshot always counts as one hour.
        load_profile / pv_profile / wind_profile: Optional per-snapshot
            factors (length must equal the snapshot count, else ValueError).
            Missing profiles are synthesised deterministically (see notes).
        marginal_costs: Optional cost map. Recognised keys: per-element id,
            ``"grid"`` / ``"ext_grid"`` (default 80), ``"generator"``
            (default 50), ``"pv"`` / ``"wind"`` / ``"other"`` (default 0),
            ``"storage_capital"`` (default 10000, expandable storage only),
            plus nested ``generators`` / ``static_generators`` /
            ``external_grids`` dicts keyed by element id.
        expandable_storage: Allow PyPSA to expand storage power/energy to
            4x the rated values at a capital cost.
        curtailment_cost: Recorded for reporting only. Renewable marginal
            cost is 0 (or the map value), so the LP curtails only when it
            must; curtailment is post-computed as available - dispatched.
        solver: PyPSA solver name passed as ``solver_name`` (default "highs").

    Returns:
        Dict with ``optimal``, ``status``, ``objective_currency``,
        ``hours``, ``snapshots``, ``dispatched_mw_by_generator`` (mean MW),
        ``total_generation_mwh``, ``renewable_mwh``, ``curtailed_mwh``,
        ``storage`` (charge/discharge/final SOC/throughput per id),
        ``load_mwh``, ``unserved_mwh``, ``peak_line_loading_percent``,
        ``notes`` and ``messages``. A non-optimal solve returns
        ``optimal=False`` with messages instead of raising; malformed
        inputs (bad profile lengths, unknown bus references) raise
        ValueError.
    """
    _, pd = _import_pypsa()
    index, snap_notes = _resolve_snapshots(pd, hours, snapshots)
    periods = len(index)
    try:
        curtailment_cost_value = float(curtailment_cost)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"curtailment_cost must be a number, got {curtailment_cost!r}") from exc
    if curtailment_cost_value < 0:
        raise ValueError("curtailment_cost must be >= 0")

    load_prof, pv_prof, wind_prof, profile_notes = _resolve_profiles(
        index, load_profile, pv_profile, wind_profile
    )
    ctx = _build_network(
        grid,
        index,
        load_profile=load_prof,
        pv_profile=pv_prof,
        wind_profile=wind_prof,
        marginal_costs=marginal_costs,
        expandable_storage=expandable_storage,
    )
    n = ctx["network"]
    weights = ctx["weights"]
    notes = snap_notes + profile_notes + ctx["notes"]
    notes.append("one snapshot = 1 hour (weight 1.0); linear/active-power dispatch only (no Q, voltage or losses)")
    notes.append(
        f"curtailment_cost={curtailment_cost_value:g} recorded only; renewable marginal cost is 0 by default "
        "and curtailment is post-computed as available minus dispatched"
    )

    if not ctx["gen_p_nom"] and not ctx["storage_ids"]:
        if any(v > 0 for values in ctx["load_series"].values() for v in values):
            messages = ["no generator or storage in service to serve the load (islanded network)"]
            return _empty_result(periods, notes, messages, status="infeasible")

    try:
        status, condition = _solve(n, solver)
    except Exception as exc:
        messages = [f"optimisation failed: {exc}"]
        return _empty_result(periods, notes, messages, status="error")

    optimal = condition == "optimal" or (status == "ok" and condition == "optimal")
    if not optimal:
        messages = [f"solver did not reach optimality (status={status!r}, condition={condition!r})"]
        result = _empty_result(periods, notes, messages, status=condition or status or "unknown")
        return result

    total_weight = sum(weights) or float(periods)
    try:
        _gen_p = n.generators_t.p
    except Exception:
        _gen_p = None
    gen_lists = _series_as_lists(_gen_p, ctx["gen_p_nom"].keys())
    dispatched_mean: dict[str, float] = {}
    dispatched_mwh: dict[str, float] = {}
    for gid, values in gen_lists.items():
        mwh = _weighted_sum(values, weights)
        dispatched_mwh[gid] = mwh
        dispatched_mean[gid] = mwh / total_weight if total_weight > 0 else 0.0

    total_generation_mwh = sum(dispatched_mwh.values())
    renewable_ids = {
        gid for gid, (_bus, kind) in ctx["gen_bus_kind"].items() if kind in ("pv", "wind")
    }
    renewable_mwh = sum(dispatched_mwh.get(gid, 0.0) for gid in renewable_ids)
    curtailed_mwh = 0.0
    for gid in renewable_ids:
        available = ctx["renewable_available"].get(gid)
        if available is None:
            continue
        curtailed_mwh += max(0.0, _weighted_sum(available, weights) - dispatched_mwh.get(gid, 0.0))

    load_mwh = sum(_weighted_sum(values, weights) for values in ctx["load_series"].values())

    storage_summary: dict[str, dict[str, float]] = {}
    storage_p: dict[str, list[float]] = {}
    try:
        storage_p = _series_as_lists(n.storage_units_t.p, ctx["storage_ids"])
    except Exception:
        storage_p = {}
    soc_lists: dict[str, list[float]] = {}
    try:
        soc_lists = _series_as_lists(n.storage_units_t.state_of_charge, ctx["storage_ids"])
    except Exception:
        soc_lists = {}
    total_charge = 0.0
    total_discharge = 0.0
    for sid in ctx["storage_ids"]:
        values = storage_p.get(sid, [0.0] * periods)
        charge = sum(max(0.0, -float(v)) * float(w) for v, w in zip(values, weights))
        discharge = sum(max(0.0, float(v)) * float(w) for v, w in zip(values, weights))
        total_charge += charge
        total_discharge += discharge
        soc_values = soc_lists.get(sid)
        if soc_values:
            final_soc = float(soc_values[-1])
            if final_soc == 0.0:
                final_soc = 0.0
        else:
            final_soc = 0.0
            notes.append(f"storage {sid!r}: final state of charge unavailable, reported as 0.0")
        storage_summary[sid] = {
            "charge_mwh": charge,
            "discharge_mwh": discharge,
            "final_soc_mwh": final_soc,
            "throughput_mwh": charge + discharge,
            "max_e_mwh": float(ctx["storage_max_e"].get(sid, 0.0)),
        }

    served_mwh = total_generation_mwh + total_discharge - total_charge
    residual = load_mwh - served_mwh
    unserved_mwh = residual if residual > 1e-6 else 0.0
    if unserved_mwh > 0:
        notes.append("nodal-balance residual reported as unserved energy (LP normally enforces balance exactly)")

    loadings = _max_loading_by_element(n)
    peak_loading = max(loadings.values()) if loadings else None

    try:
        objective = float(n.objective)
    except Exception:
        objective = None
        notes.append("solver objective unavailable on the network object")

    return {
        "optimal": True,
        "status": condition or status,
        "objective_currency": objective,
        "hours": periods,
        "snapshots": periods,
        "dispatched_mw_by_generator": dispatched_mean,
        "total_generation_mwh": total_generation_mwh,
        "renewable_mwh": renewable_mwh,
        "curtailed_mwh": curtailed_mwh,
        "storage": storage_summary,
        "load_mwh": load_mwh,
        "unserved_mwh": unserved_mwh,
        "peak_line_loading_percent": peak_loading,
        "notes": notes,
        "messages": [],
    }


def hosting_capacity(
    grid,
    bus_id,
    *,
    hours=168,
    snapshots=None,
    load_profile=None,
    pv_profile=None,
    wind_profile=None,
    marginal_costs=None,
    solver="highs",
    iterations=12,
    upper_mw=None,
) -> dict:
    """Estimate additional PV hosting capacity (MW) at ``bus_id`` by bisection.

    For each candidate addition the full DER dispatch is re-solved with the
    candidate PV (and any existing PV at the same bus) priced at a very
    negative marginal cost (-1000), i.e. must-take in objective terms. A
    candidate is feasible when the LP is optimal, no line/transformer
    exceeds 100% loading, and bus PV is not curtailed (dispatched equals
    available within tolerance) - so curtailment is disallowed and export
    beyond local load plus storage charging counts against hosting.

    The search interval is ``[0, upper]`` with ``upper`` defaulting to
    ``3 * total grid peak load`` (minimum 0.1 MW), bisected ``iterations``
    times. The representative horizon defaults to 168 snapshots (one week);
    it is not a worst-case guarantee over a full year.

    Returns ``bus_id``, ``hosting_mw`` (additional PV), ``existing_pv_mw``
    at the bus, ``binding_element`` (element at >= 90% loading in the final
    feasible solve, else None), ``hours``, ``max_loading_percent``,
    ``upper_bound_mw``, ``iterations`` and ``notes``. Raises ValueError for
    an unknown bus or malformed profiles.
    """
    _, pd = _import_pypsa()
    bus_ids = {bus.id for bus in grid.buses}
    if bus_id not in bus_ids:
        raise ValueError(f"unknown bus_id {bus_id!r}")
    try:
        n_iter = int(iterations)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"iterations must be a positive integer, got {iterations!r}") from exc
    if n_iter < 1:
        raise ValueError("iterations must be >= 1")

    index, snap_notes = _resolve_snapshots(pd, hours, snapshots)
    periods = len(index)
    load_prof, pv_prof, wind_prof, profile_notes = _resolve_profiles(
        index, load_profile, pv_profile, wind_profile
    )
    notes = snap_notes + profile_notes
    notes.append("hosting search uses soft must-take PV (marginal cost -1000) and requires zero curtailment at the bus")

    existing_pv_mw = sum(
        float(sg.p_mw) * float(sg.scaling)
        for sg in grid.static_generators
        if sg.in_service and sg.kind == "pv" and sg.bus == bus_id
    )
    peak_load_mw = _total_peak_load_mw(grid, load_prof)
    if upper_mw is not None:
        try:
            upper = float(upper_mw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"upper_mw must be a number, got {upper_mw!r}") from exc
        if upper <= 0:
            raise ValueError("upper_mw must be > 0")
    else:
        upper = max(3.0 * peak_load_mw, 0.1)

    def _try(candidate_mw: float):
        extra = None
        if candidate_mw > 1e-12:
            extra = {"bus_id": bus_id, "p_mw": candidate_mw, "marginal_cost": -1000.0}
        ctx = _build_network(
            grid,
            index,
            load_profile=load_prof,
            pv_profile=pv_prof,
            wind_profile=wind_prof,
            marginal_costs=marginal_costs,
            expandable_storage=False,
            extra_pv=extra,
            pv_must_take_bus=bus_id,
        )
        net = ctx["network"]
        weights = ctx["weights"]
        status, condition = _solve(net, solver)
        if condition != "optimal":
            return False, None, None, 0.0, {}
        loadings = _max_loading_by_element(net)
        max_loading = max(loadings.values()) if loadings else 0.0
        bus_pv_ids = [
            gid
            for gid, (bus, kind) in ctx["gen_bus_kind"].items()
            if kind == "pv" and bus == bus_id
        ]
        try:
            _gen_p = net.generators_t.p
        except Exception:
            _gen_p = None
        gen_lists = _series_as_lists(_gen_p, bus_pv_ids)
        dispatched = sum(_weighted_sum(gen_lists.get(gid, []), weights) for gid in bus_pv_ids)
        available = sum(
            _weighted_sum(ctx["renewable_available"].get(gid, []), weights) for gid in bus_pv_ids
        )
        tolerance = 1e-6 + 1e-6 * max(1.0, available)
        curtailed = max(0.0, available - dispatched)
        feasible = max_loading <= 100.0 + 1e-6 and curtailed <= tolerance
        binding = max(loadings, key=lambda k: loadings[k]) if loadings else None
        return feasible, max_loading, binding, curtailed, loadings

    feasible0, max0, binding0, _curt0, _load0 = _try(0.0)
    if not feasible0:
        notes.append(
            "baseline (no additional PV) is already infeasible or curtails existing PV at this bus; "
            "hosting reported as 0 MW"
        )
        return {
            "bus_id": bus_id,
            "hosting_mw": 0.0,
            "existing_pv_mw": existing_pv_mw,
            "binding_element": binding0 if (max0 is not None and max0 >= 90.0) else None,
            "hours": periods,
            "max_loading_percent": max0,
            "upper_bound_mw": upper,
            "iterations": 0,
            "notes": notes,
        }

    best_max_loading = max0
    best_binding = binding0
    feasible_hi, max_hi, binding_hi, _curt_hi, _load_hi = _try(upper)
    if feasible_hi:
        notes.append("upper bound itself is feasible; true hosting capacity may exceed the search upper bound")
        return {
            "bus_id": bus_id,
            "hosting_mw": float(upper),
            "existing_pv_mw": existing_pv_mw,
            "binding_element": binding_hi if (max_hi is not None and max_hi >= 90.0) else None,
            "hours": periods,
            "max_loading_percent": max_hi,
            "upper_bound_mw": upper,
            "iterations": 0,
            "notes": notes,
        }

    lo = 0.0
    hi = float(upper)
    done = 0
    for _ in range(n_iter):
        mid = 0.5 * (lo + hi)
        feasible, max_loading, binding, _curt, _load = _try(mid)
        done += 1
        if feasible:
            lo = mid
            best_max_loading = max_loading
            best_binding = binding
        else:
            hi = mid

    binding_element = best_binding if (best_max_loading is not None and best_max_loading >= 90.0) else None
    notes.append(
        "external grid modelled as p >= 0 generation, so surplus that cannot be absorbed by load "
        "or storage charging is curtailed and bounds hosting before line ratings in radial layouts"
    )
    return {
        "bus_id": bus_id,
        "hosting_mw": float(lo),
        "existing_pv_mw": existing_pv_mw,
        "binding_element": binding_element,
        "hours": periods,
        "max_loading_percent": best_max_loading,
        "upper_bound_mw": upper,
        "iterations": done,
        "notes": notes,
    }
