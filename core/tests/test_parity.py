import pandapower as pp
import pandapower.networks as pn
import pytest

from voltengine.benchmarks import load_benchmark
from voltengine.solvers.import_pandapower import from_pandapower
from voltengine.solvers.pandapower_bridge import to_pandapower


@pytest.mark.parametrize("name, factory", [("ieee9", pn.case9), ("ieee14", pn.case14), ("ieee30", pn.case30), ("ieee33bw", pn.case33bw)])
def test_round_trip_matches_pandapower(name, factory, record_property):
    original = factory()
    pp.runpp(original)
    grid = from_pandapower(original, grid_id=name, name=name)
    rebuilt, _ = to_pandapower(grid)
    pp.runpp(rebuilt)

    vm = (original.res_bus.vm_pu - rebuilt.res_bus.vm_pu).abs().max()
    va = (original.res_bus.va_degree - rebuilt.res_bus.va_degree).abs().max()
    record_property("max_abs_dvm_pu", float(vm))
    record_property("max_abs_dva_degree", float(va))
    assert vm <= 1e-5
    assert va <= 1e-4
    for table in ("line", "trafo"):
        if len(original[table]):
            delta = (original[f"res_{table}"].loading_percent - rebuilt[f"res_{table}"].loading_percent).abs().max()
            record_property(f"max_abs_{table}_loading_percent", float(delta))
            assert delta <= 1e-4

