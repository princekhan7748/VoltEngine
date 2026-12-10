"""Grid-to-grid diff reporting for VoltGrid documents.

Compares elements collection by collection using :meth:`BaseModel.model_dump`,
shallow field diffs (dump values compared with ``!=``). Canvas ``layout``
fields (positions, rotation, waypoints) describe *where* something is drawn,
not *what* it is electrically, so they are excluded by default.
"""

from __future__ import annotations

from typing import Any

from voltengine.cgm.models import VoltGrid

COLLECTIONS: tuple[str, ...] = (
    "buses",
    "lines",
    "transformers",
    "loads",
    "static_generators",
    "generators",
    "storages",
    "shunts",
    "switches",
    "external_grids",
)

_LAYOUT_EXCLUDE: frozenset[str] = frozenset({"layout"})


def compare_grids(
    a: VoltGrid,
    b: VoltGrid,
    ignore_layout: bool = True,
) -> dict[str, Any]:
    """Diff grid ``a`` against grid ``b``.

    Returns:
        {
            "added":     {collection: [ids in b not in a]},
            "removed":   {collection: [ids in a not in b]},
            "changed":   {collection: [{id, fields: {field: {"from":..,"to":..}}}]},
            "summary":   {"total_added": n, "total_removed": n, "total_changed": n},
        }

    ``ignore_layout`` keeps ``layout`` out of the diff (canvas moves are not
    engineering changes). Set ``ignore_layout=False`` to include positions and
    waypoints in the comparison.
    """
    exclude = _LAYOUT_EXCLUDE if ignore_layout else None

    added: dict[str, list[str]] = {}
    removed: dict[str, list[str]] = {}
    changed: dict[str, list[dict[str, Any]]] = {}

    for name in COLLECTIONS:
        a_elems = {el.id: el for el in getattr(a, name)}
        b_elems = {el.id: el for el in getattr(b, name)}
        a_ids = set(a_elems)
        b_ids = set(b_elems)

        adds = sorted(b_ids - a_ids)
        rems = sorted(a_ids - b_ids)
        if adds:
            added[name] = adds
        if rems:
            removed[name] = rems

        diffs: list[dict[str, Any]] = []
        for el_id in sorted(a_ids & b_ids):
            dump_a = a_elems[el_id].model_dump(exclude=exclude)
            dump_b = b_elems[el_id].model_dump(exclude=exclude)
            fields: dict[str, dict[str, Any]] = {}
            for key in dump_a:
                if dump_a[key] != dump_b.get(key):
                    fields[key] = {"from": dump_a[key], "to": dump_b.get(key)}
            if fields:
                diffs.append({"id": el_id, "fields": fields})
        if diffs:
            changed[name] = diffs

    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "summary": {
            "total_added": sum(len(v) for v in added.values()),
            "total_removed": sum(len(v) for v in removed.values()),
            "total_changed": sum(len(v) for v in changed.values()),
        },
    }

__all__ = ["compare_grids", "COLLECTIONS"]
