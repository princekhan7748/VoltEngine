import pandapower.networks as pn
from voltengine.solvers.import_pandapower import from_pandapower
_NAMES={'ieee9':'case9','ieee14':'case14','ieee30':'case30','ieee33bw':'case33bw'}
def list_benchmarks():
    """Return supported benchmark identifiers in stable order."""
    return list(_NAMES)

def load_benchmark(name):
    try: fn=getattr(pn,_NAMES[name.lower()])
    except KeyError: raise ValueError(f'Unknown benchmark {name!r}; available: {", ".join(_NAMES)}') from None
    return from_pandapower(fn(),grid_id=name.lower(),name=name)
