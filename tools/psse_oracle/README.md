# PSS®E oracle harness (V1)

Numerical-parity harness comparing VoltEngine against PSS®E 36.7.1 on
PSS®E's own example case (`savnw.sav`, 23 buses). Two interpreters are
involved because PSS®E 36.7's Python API (`psspy`) needs CPython 3.14 while
VoltEngine runs in the project venv (3.12).

## Run it

```powershell
# 1) Solve in PSS®E and export bus results + RAW (system Python 3.14).
#    Copy the .sav next to a writable dir first if needed; run from tools\psse_oracle.
$env:PATH = "C:\Program Files\PTI\PSSE36\36.7\PSSBIN;C:\Program Files\PTI\PSSE36\36.7\PSSLIB;C:\Program Files\PTI\PSSE36\36.7\PSSBIN32;C:\Program Files\PTI\PSSE36\36.7\PSSPY314;" + $env:PATH
C:\Python314\python.exe tools\psse_oracle\psse_run.py `
    "C:\Program Files\PTI\PSSE36\36.7\EXAMPLE\savnw.sav" psse_buses.json savnw.raw

# 2) Import the RAW in VoltEngine, solve, compare (project venv).
.\.venv\Scripts\python tools\psse_oracle\compare.py `
    --raw savnw.raw --psse psse_buses.json --out report.json
```

Notes learned from the local install:

- Prepend the PSS®E `PSSBIN/PSSLIB/PSSBIN32/PSSPY314` dirs to `PATH` (and
  `os.add_dll_directory`) before importing `psspy`, otherwise `psscommon`
  intermittently fails to load.
- Load the `.sav` by bare filename from its own directory (absolute paths
  with spaces fail with "Bad unit number").
- `abusreal(..., "ANGLE")` returns **radians**; `"KV"` returns kV magnitudes.
- `aflowreal(..., "O_P"/"O_Q")` returns per-end branch flows (MW/Mvar);
  branch-end identity APIs were not needed for the bus comparison.

## Result (2026-12-12, PSS®E Xplore 36.7.1, 50-bus starter license)

```
VoltEngine LF converged: True
Buses compared: 23 (missing in VoltEngine: [], missing in PSS(R)E: [])
Worst |dV|: 2.698533799749825e-06 p.u. (tol 0.005)
Worst |dAngle|: 4.803996498736751e-05 deg (tol 0.5)
PASS
```

The checked-in report is `evidence/savnw-report.json`. A regression version
of the same check (golden values, no PSS®E needed) lives in
`core/tests/test_psse_oracle_golden.py` with the exported RAW at
`core/tests/fixtures/savnw.raw`.

## Scope / limitations

- Bus voltage magnitude + angle only; branch-flow and short-circuit duty
  comparison are the next increments (harness extension points: `O_P`/`O_Q`
  dumps in `psse_run.py`, SC duties via PSS®E fault routines).
- The local license is a 50-bus starter; larger corpus cases need a bigger
  license (or `psseinit` sid tuning).
- Building PSS®E cases from VoltEngine grids needs RAW export (backlog D8);
  today the corpus flows PSS®E → VoltEngine only.
