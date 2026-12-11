import pandapower
import pandapower.networks as pn
from pandapower.networks import power_system_test_cases as _cases
from voltengine.solvers.import_pandapower import from_pandapower

# PyInstaller imports ``pandapower.__init__`` as a separate module, which can
# make the case loader resolve its JSON files under ``.../pandapower/__init__``.
# The package-level directory is correct in both source and frozen builds.
_cases.pp_dir = pandapower.pp_dir

_NAMES={'ieee9':'case9','ieee14':'case14','ieee30':'case30','ieee33bw':'case33bw'}
def list_benchmarks():
    """Return supported benchmark identifiers in stable order."""
    return list(_NAMES)

def load_benchmark(name):
    try: fn=getattr(pn,_NAMES[name.lower()])
    except KeyError: raise ValueError(f'Unknown benchmark {name!r}; available: {", ".join(_NAMES)}') from None
    return from_pandapower(fn(),grid_id=name.lower(),name=name)
