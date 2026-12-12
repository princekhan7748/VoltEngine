"""V1 PSS(R)E oracle runner: solve a .sav case in PSS(R)E, dump bus results + RAW.

Run with the PSS(R)E 36.7 Python interpreter (NOT the project venv), from a
working directory containing (or able to reference) the .sav file:

    C:\\Python314\\python.exe psse_run.py savnw.sav psse_buses.json savnw.raw

PSS(R)E prints its banner and solve report to stdout; redirect to a log file
when calling this from scripts. Requires a PSS(R)E license (the local install
is a 50-bus starter license, plenty for savnw's 23 buses).
"""

import argparse
import json
import os
import sys

PSSE_ROOT = r"C:\Program Files\PTI\PSSE36\36.7"


def _init_psse_path() -> None:
    for name in ("PSSBIN", "PSSLIB", "PSSBIN32", "PSSPY314"):
        path = os.path.join(PSSE_ROOT, name)
        if os.path.isdir(path):
            try:
                os.add_dll_directory(path)
            except OSError:
                pass
    bin_dirs = os.pathsep.join(
        os.path.join(PSSE_ROOT, name) for name in ("PSSBIN", "PSSLIB", "PSSBIN32", "PSSPY314")
    )
    os.environ["PATH"] = bin_dirs + os.pathsep + os.environ.get("PATH", "")
    sys.path.insert(0, os.path.join(PSSE_ROOT, "PSSPY314"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sav", help="Path to the .sav case PSS(R)E should load and solve")
    parser.add_argument("out_json", help="Where to write bus results JSON")
    parser.add_argument("out_raw", help="Where PSS(R)E should write the RAW export")
    parser.add_argument("--sid", type=int, default=2400, help="psseinit max-bus sid (default 2400)")
    args = parser.parse_args()

    _init_psse_path()
    import psspy

    workdir = os.path.dirname(os.path.abspath(args.sav)) or "."
    os.chdir(workdir)
    sav_name = os.path.basename(args.sav)

    checks = []
    ierr = psspy.psseinit(args.sid)
    checks.append(("psseinit", ierr))
    ierr = psspy.case(sav_name)
    checks.append(("case", ierr))
    ierr = psspy.fnsl([0, 0, 0, 1, 1, 1, 0])
    checks.append(("fnsl", ierr))

    ierr, numbers = psspy.abusint(-1, 1, "NUMBER")
    checks.append(("abusint NUMBER", ierr))
    ierr, volts_kv = psspy.abusreal(-1, 1, "KV")
    checks.append(("abusreal KV", ierr))
    ierr, angles = psspy.abusreal(-1, 1, "ANGLE")
    checks.append(("abusreal ANGLE", ierr))
    ierr, names = psspy.abuschar(-1, 1, "NAME")
    checks.append(("abuschar NAME", ierr))

    raw_name = os.path.basename(args.out_raw)
    ierr = psspy.rawd_2(0, 1, [0, 0, 0, 0, 0, 0, 0], 0, raw_name)
    checks.append(("rawd_2", ierr))

    failed = [(name, code) for name, code in checks if code != 0]
    if failed:
        print("PSS(R)E steps failed:", failed, file=sys.stderr)
        return 1

    buses = [
        {
            "number": int(num),
            "name": str(name).strip(),
            "kv": float(kv),
            "angle_deg": float(ang) * 180.0 / 3.141592653589793,
        }
        for num, name, kv, ang in zip(numbers[0], names[0], volts_kv[0], angles[0])
    ]
    payload = {
        "source_sav": os.path.basename(args.sav),
        "psse_version": [str(x).strip() for x in psspy.psseversion()[1:4]],
        "steps": {name: code for name, code in checks},
        "buses": buses,
    }
    out_json = os.path.abspath(args.out_json)
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    print(f"Wrote {len(buses)} buses to {out_json}")
    print(f"RAW export: {raw_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
