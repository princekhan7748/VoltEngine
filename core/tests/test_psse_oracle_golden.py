"""V1/V4: PSS(R)E oracle golden — VoltEngine LF on PSS(R)E-exported savnw.raw.

The fixture is the RAW v36 export of PSS(E)'s example savnw case (produced by
tools/psse_oracle/psse_run.py under PSS(R)E 36.7.1). Golden bus voltages and
slack-aligned angles are PSS(R)E's own solved values; the live oracle
comparison (tools/psse_oracle/compare.py) measured worst |dV| = 2.7e-6 p.u.
and worst |dAngle| = 4.8e-5 deg. This test keeps that parity regression-free
without needing PSS(R)E installed.
"""

from pathlib import Path

from voltengine.solvers.raw_import import load_raw_file
from voltengine.solvers.studies import run_load_flow

GOLDEN = {
    'bus-101': (1.020000, 16.546260),
    'bus-102': (1.020000, 16.546260),
    'bus-151': (1.011883, 10.888316),
    'bus-152': (1.016986, -1.116529),
    'bus-153': (0.993466, -3.235721),
    'bus-154': (0.939183, -9.882353),
    'bus-201': (1.040000, 6.159422),
    'bus-202': (1.008785, -1.317973),
    'bus-203': (0.966645, -6.916693),
    'bus-204': (0.978892, -3.732511),
    'bus-205': (0.949253, -9.176868),
    'bus-206': (1.023837, -2.969895),
    'bus-211': (1.040339, 12.920568),
    'bus-3001': (1.029836, -1.372663),
    'bus-3002': (1.027961, -1.825230),
    'bus-3003': (1.023397, -2.253440),
    'bus-3004': (1.016548, -3.429268),
    'bus-3005': (0.994947, -5.179103),
    'bus-3006': (0.994425, -3.791932),
    'bus-3007': (0.963904, -8.535737),
    'bus-3008': (0.958837, -9.046255),
    'bus-3011': (1.040000, 0.000000),
    'bus-3018': (1.021980, -4.079883),
}


def test_savnw_matches_psse_golden():
    fixture = Path(__file__).parent / "fixtures" / "savnw.raw"
    grid, _info = load_raw_file(fixture)
    assert len(grid.buses) == 23
    results = run_load_flow(grid)
    assert results.converged, results.messages
    slack_angle = results.buses["bus-3011"].va_degree
    for bus_id, (vm_golden, va_golden) in GOLDEN.items():
        got = results.buses[bus_id]
        assert abs(got.vm_pu - vm_golden) < 1e-3, bus_id
        assert abs((got.va_degree - slack_angle) - va_golden) < 0.05, bus_id
