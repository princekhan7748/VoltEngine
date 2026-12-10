"""Bill of Materials (BOM) generation from a VoltGrid and Standards Pack."""

from __future__ import annotations

from typing import Any
from voltengine.cgm.models import VoltGrid, Line, Transformer2W, Switch, StaticGenerator
from voltengine.packs.loader import ResolvedPack, lookup_rate


def _get_element_quantity_and_unit(
    element: Line | Transformer2W | Switch | StaticGenerator,
    catalog_entry: dict[str, Any] | None,
) -> tuple[float, str]:
    """Determine quantity and unit for a BOM line item."""
    if isinstance(element, Line):
        # Line: length_km * 1000 * parallel -> meters
        qty = element.length_km * 1000 * element.parallel
        unit = "meter"
    elif isinstance(element, Transformer2W):
        # Transformer: parallel count
        qty = float(element.parallel)
        unit = "each"
    elif isinstance(element, Switch):
        # Switch: 1 each
        qty = 1.0
        unit = "each"
    elif isinstance(element, StaticGenerator):
        # StaticGenerator (inverter): 1 each
        qty = 1.0
        unit = "each"
    else:
        qty = 1.0
        unit = "each"

    # Override unit from catalog if present
    if catalog_entry and catalog_entry.get("unit"):
        unit = catalog_entry["unit"]

    return qty, unit


def _get_element_type_name(element: Line | Transformer2W | Switch | StaticGenerator) -> str:
    """Get the element type name for BOM output."""
    if isinstance(element, Line):
        return "Line"
    elif isinstance(element, Transformer2W):
        return "Transformer2W"
    elif isinstance(element, Switch):
        return "Switch"
    elif isinstance(element, StaticGenerator):
        return "StaticGenerator"
    return "Unknown"


def generate_bom(
    grid: VoltGrid,
    pack: ResolvedPack,
    currency: str,
) -> dict[str, Any]:
    """Generate a Bill of Materials from a VoltGrid using a ResolvedPack's catalog and rates.

    Args:
        grid: The VoltGrid containing elements with catalog_ref.
        pack: The ResolvedPack with catalog and rates for the currency.
        currency: Currency code (e.g., "USD", "BDT", "EUR").

    Returns:
        A dict with keys: pack_id, pack_version, currency, items, totals, skipped.

    Raises:
        ValueError: If the currency is not available in the pack's rates.
    """
    # Validate currency availability
    available_currencies = sorted(pack.rates.keys())
    if currency not in pack.rates:
        raise ValueError(
            f"Currency '{currency}' not available in pack '{pack.id}'. "
            f"Available currencies: {available_currencies}"
        )

    items: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    material_total = 0.0
    installation_total = 0.0

    # Process elements in deterministic order: lines, transformers, switches, static_generators
    element_collections = [
        ("lines", grid.lines),
        ("transformers", grid.transformers),
        ("switches", grid.switches),
        ("static_generators", grid.static_generators),
    ]

    for _collection_name, elements in element_collections:
        for element in elements:
            if not element.in_service:
                continue

            catalog_ref = element.catalog_ref
            if not catalog_ref:
                skipped.append({
                    "element_id": element.id,
                    "catalog_ref": None,
                    "reason": "No catalog_ref on element",
                })
                continue

            catalog_entry = pack.catalog.get(catalog_ref)
            if not catalog_entry:
                skipped.append({
                    "element_id": element.id,
                    "catalog_ref": catalog_ref,
                    "reason": f"Catalog reference '{catalog_ref}' not found in pack catalog",
                })
                continue

            rate = lookup_rate(pack, catalog_ref, currency)
            if not rate:
                skipped.append({
                    "element_id": element.id,
                    "catalog_ref": catalog_ref,
                    "reason": f"No rate for '{catalog_ref}' in currency '{currency}'",
                })
                continue

            qty, unit = _get_element_quantity_and_unit(element, catalog_entry)

            unit_material_cost = rate.get("material_cost", 0.0)
            unit_installation_cost = rate.get("installation_cost", 0.0)

            material_cost = round(qty * unit_material_cost, 2)
            installation_cost = round(qty * unit_installation_cost, 2)
            line_total = round(material_cost + installation_cost, 2)

            material_total += material_cost
            installation_total += installation_cost

            items.append({
                "element_id": element.id,
                "element_type": _get_element_type_name(element),
                "catalog_ref": catalog_ref,
                "description": catalog_entry.get("name", catalog_ref),
                "unit": unit,
                "quantity": round(qty, 3),
                "unit_material_cost": round(unit_material_cost, 2),
                "unit_installation_cost": round(unit_installation_cost, 2),
                "material_total": material_cost,
                "installation_total": installation_cost,
                "line_total": line_total,
            })

    grand_total = round(material_total + installation_total, 2)

    return {
        "pack_id": pack.id,
        "pack_version": pack.version,
        "currency": currency,
        "items": items,
        "totals": {
            "material": round(material_total, 2),
            "installation": round(installation_total, 2),
            "grand_total": grand_total,
            "currency": currency,
        },
        "skipped": skipped,
    }
