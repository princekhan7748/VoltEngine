import json
import math
from pathlib import Path

from voltengine.cgm.models import VoltGrid
from voltengine.checks.rules import evaluate_short_circuit
from voltengine.solvers.studies import run_short_circuit


def test_hand_calculated_11kv_fault():
    grid = VoltGrid.model_validate({"id": "hand", "buses": [{"id": "b", "vn_kv": 11}], "external_grids": [{"id": "source", "bus": "b", "s_sc_max_mva": 250, "rx_max": 0.1}]})
    result = run_short_circuit(grid)
    # IEC 60909: Z_Q = c * Un^2 / S''kQ, so at the infeed bus
    # Ik'' = c * Un / (sqrt(3) * Z_Q) = S''kQ / (sqrt(3) * Un); c cancels and
    # R/X only splits |Z_Q|. 250 MVA at 11 kV -> 13.122 kA.
    expected = 250 / (math.sqrt(3) * 11)
    assert result.converged, result.messages
    assert abs(result.short_circuit["b"].ikss_ka - expected) <= 1e-3


def test_example_short_circuit_and_breaker_duty():
    path = Path(__file__).parents[2] / "examples" / "factory_substation.volt.json"
    grid = VoltGrid.model_validate(json.loads(path.read_text(encoding="utf-8")))
    result = run_short_circuit(grid, rules={"short_circuit": {"breaker_duty_safety_margin_percent": 10, "require_peak_making_check": True}})
    assert result.converged, result.messages
    assert 15 < result.short_circuit["bus-04kv"].ikss_ka < 30
    assert not result.violations
    low = grid.model_copy(deep=True)
    breaker = next(item for item in low.switches if item.id == "cb-tr1-lv")
    breaker.rated_breaking_ka = result.short_circuit["bus-04kv"].ikss_ka - 0.1
    violated = run_short_circuit(low, rules={"short_circuit": {"require_peak_making_check": True}})
    assert any(v.rule == "short_circuit.breaker_duty" and v.severity == "critical" for v in violated.violations)
    breaker.rated_making_ka = result.short_circuit["bus-04kv"].ip_ka - 0.1
    peak = run_short_circuit(low, rules={"short_circuit": {"require_peak_making_check": True}})
    assert any(v.rule == "short_circuit.peak_making" and v.severity == "critical" for v in peak.violations)

