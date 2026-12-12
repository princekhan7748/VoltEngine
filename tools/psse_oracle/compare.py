"""V1 PSS(R)E oracle comparison: PSS(R)E bus results vs VoltEngine load flow.

Run with the project venv Python:

    .venv\\Scripts\\python tools\\psse_oracle\\compare.py ^
        --raw savnw.raw --psse psse_buses.json --out report.json

Imports the PSS(R)E-exported RAW with VoltEngine's RAW importer, solves AC
load flow, aligns both angle sets on the slack bus, and compares bus voltage
magnitude (p.u.) and angle (degrees). Exit code 0 = within tolerance.
"""

import argparse
import json
import sys

TOL_V_PU_DEFAULT = 0.005
TOL_ANGLE_DEG_DEFAULT = 0.5


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, help="RAW file exported by psse_run.py")
    parser.add_argument("--psse", required=True, help="Bus-results JSON from psse_run.py")
    parser.add_argument("--out", required=True, help="Comparison report JSON to write")
    parser.add_argument("--tol-v", type=float, default=TOL_V_PU_DEFAULT)
    parser.add_argument("--tol-angle", type=float, default=TOL_ANGLE_DEG_DEFAULT)
    args = parser.parse_args()

    from voltengine.solvers.raw_import import load_raw_file
    from voltengine.solvers.studies import run_load_flow

    grid, import_info = load_raw_file(args.raw)
    results = run_load_flow(grid)
    with open(args.psse, encoding="utf-8") as fh:
        psse = json.load(fh)

    slack_bus = grid.external_grids[0].bus if grid.external_grids else None
    bus_vn_kv = {bus.id: bus.vn_kv for bus in grid.buses}

    psse_by_id = {}
    for entry in psse["buses"]:
        bus_id = f"bus-{entry['number']}"
        if bus_id in bus_vn_kv:
            psse_by_id[bus_id] = {
                "name": entry["name"],
                "v_pu": entry["kv"] / bus_vn_kv[bus_id] if bus_vn_kv[bus_id] else None,
                "angle_deg": entry["angle_deg"],
            }

    rows = []
    missing_in_volt = sorted(set(psse_by_id) - set(results.buses))
    missing_in_psse = sorted(set(results.buses) - set(psse_by_id))
    slack_shift_psse = psse_by_id[slack_bus]["angle_deg"] if slack_bus in psse_by_id else 0.0
    slack_shift_volt = results.buses[slack_bus].va_degree if slack_bus in results.buses else 0.0

    for bus_id in sorted(set(psse_by_id) & set(results.buses)):
        p = psse_by_id[bus_id]
        v = results.buses[bus_id]
        dv = abs(p["v_pu"] - v.vm_pu)
        da = abs((p["angle_deg"] - slack_shift_psse) - (v.va_degree - slack_shift_volt))
        rows.append(
            {
                "bus": bus_id,
                "name": p["name"],
                "psse_v_pu": p["v_pu"],
                "volt_v_pu": v.vm_pu,
                "dv_pu": dv,
                "psse_angle_deg": p["angle_deg"] - slack_shift_psse,
                "volt_angle_deg": v.va_degree - slack_shift_volt,
                "dangle_deg": da,
                "ok": dv <= args.tol_v and da <= args.tol_angle,
            }
        )

    worst_dv = max((r["dv_pu"] for r in rows), default=None)
    worst_da = max((r["dangle_deg"] for r in rows), default=None)
    passed = (
        results.converged
        and not missing_in_volt
        and not missing_in_psse
        and all(r["ok"] for r in rows)
    )
    report = {
        "raw": args.raw,
        "psse_source": psse.get("source_sav"),
        "psse_version": psse.get("psse_version"),
        "volt_converged": results.converged,
        "volt_messages": results.messages,
        "import_warnings": import_info.get("warnings", []),
        "import_skipped_sections": import_info.get("skipped_sections", []),
        "tolerances": {"v_pu": args.tol_v, "angle_deg": args.tol_angle},
        "buses_compared": len(rows),
        "missing_in_volt": missing_in_volt,
        "missing_in_psse": missing_in_psse,
        "worst_dv_pu": worst_dv,
        "worst_dangle_deg": worst_da,
        "pass": passed,
        "rows": rows,
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    print(f"VoltEngine LF converged: {results.converged}")
    print(f"Buses compared: {len(rows)} (missing in VoltEngine: {missing_in_volt}, "
          f"missing in PSS(R)E: {missing_in_psse})")
    print(f"Worst |dV|: {worst_dv} p.u. (tol {args.tol_v})")
    print(f"Worst |dAngle|: {worst_da} deg (tol {args.tol_angle})")
    print("PASS" if passed else "FAIL", f"-> {args.out}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
