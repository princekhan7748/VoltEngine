"""BOM spreadsheet/CSV export (E3): grouped cable schedule + switchgear quantities."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from typing import Any

from openpyxl import Workbook


def _group(items: list[dict[str, Any]], *, cables: bool) -> list[dict[str, Any]]:
    groups: dict[tuple, dict[str, Any]] = defaultdict(lambda: {"count": 0, "quantity": 0.0})
    for item in items:
        key = (item.get("catalog_ref"), item.get("description"), item.get("element_type"))
        group = groups[key]
        group["count"] += 1
        group["quantity"] += float(item.get("quantity") or 0.0)
        group["unit"] = item.get("unit")
        group["unit_material_cost"] = item.get("unit_material_cost")
        group["material_total"] = round(float(group.get("material_total", 0.0)) + float(item.get("material_total") or 0.0), 2)
    rows = []
    for (ref, description, element_type), group in sorted(groups.items(), key=lambda kv: str(kv[0][0])):
        rows.append(
            {
                "catalog_ref": ref,
                "description": description,
                "element_type": element_type,
                "circuits_or_units": group["count"],
                "total_quantity": round(group["quantity"], 3),
                "unit": group.get("unit"),
                "material_total": group["material_total"],
            }
        )
    return rows


def bom_cable_schedule(bom: dict[str, Any]) -> list[dict[str, Any]]:
    """Circuit cables grouped by catalogue reference (meters include parallel runs)."""
    return _group([i for i in bom.get("items", []) if i.get("element_type") == "Line"], cables=True)


def bom_equipment_schedule(bom: dict[str, Any]) -> list[dict[str, Any]]:
    """Non-cable equipment (transformers, switchgear, inverters) grouped by catalogue reference."""
    return _group([i for i in bom.get("items", []) if i.get("element_type") != "Line"], cables=False)


_BOM_COLUMNS = [
    ("element_id", "Element"),
    ("element_type", "Type"),
    ("catalog_ref", "Catalog ref"),
    ("description", "Description"),
    ("quantity", "Quantity"),
    ("unit", "Unit"),
    ("unit_material_cost", "Unit material"),
    ("unit_installation_cost", "Unit installation"),
    ("material_total", "Material total"),
    ("installation_total", "Installation total"),
    ("line_total", "Line total"),
]


def bom_csv_text(bom: dict[str, Any]) -> str:
    """Flat BOM items as CSV (one row per element)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["VoltEngine BOM", f"pack={bom.get('pack_id')}", f"currency={bom.get('currency')}"])
    writer.writerow([key for key, _ in _BOM_COLUMNS])
    for item in bom.get("items", []):
        writer.writerow([item.get(key, "") for key, _ in _BOM_COLUMNS])
    totals = bom.get("totals", {})
    writer.writerow([])
    writer.writerow(["TOTALS", f"currency={bom.get('currency')}", f"material={totals.get('material')}", f"installation={totals.get('installation')}", f"grand_total={totals.get('grand_total')}"])
    return buffer.getvalue()


def bom_workbook_bytes(bom: dict[str, Any]) -> bytes:
    """BOM workbook: BOM sheet, grouped cable schedule, equipment quantities, totals."""
    workbook = Workbook()
    totals = bom.get("totals", {})

    sheet = workbook.active
    sheet.title = "BOM"
    sheet.append(["VoltEngine BOM", bom.get("pack_id"), bom.get("currency")])
    sheet.append([label for _, label in _BOM_COLUMNS])
    for item in bom.get("items", []):
        sheet.append([item.get(key, "") for key, _ in _BOM_COLUMNS])

    schedule = workbook.create_sheet("Cable schedule")
    schedule.append(["Catalog ref", "Description", "Circuits", "Total quantity", "Unit", "Material total", bom.get("currency")])
    for row in bom_cable_schedule(bom):
        schedule.append([row["catalog_ref"], row["description"], row["circuits_or_units"], row["total_quantity"], row["unit"], row["material_total"]])

    equipment = workbook.create_sheet("Switchgear & equipment")
    equipment.append(["Catalog ref", "Description", "Type", "Units", "Total quantity", "Unit", "Material total", bom.get("currency")])
    for row in bom_equipment_schedule(bom):
        equipment.append([row["catalog_ref"], row["description"], row["element_type"], row["circuits_or_units"], row["total_quantity"], row["unit"], row["material_total"]])

    summary = workbook.create_sheet("Totals")
    summary.append(["Pack", bom.get("pack_id")])
    summary.append(["Pack version", bom.get("pack_version")])
    summary.append(["Currency", bom.get("currency")])
    summary.append(["Material", totals.get("material")])
    summary.append(["Installation", totals.get("installation")])
    summary.append(["Grand total", totals.get("grand_total")])
    summary.append(["Priced items", len(bom.get("items", []))])
    summary.append(["Skipped (no catalog_ref / no rate)", len(bom.get("skipped", []))])
    coverage = bom.get("coverage") or {}
    if coverage:
        considered = sum(s.get("considered", 0) for s in coverage.values())
        priced = sum(s.get("priced", 0) for s in coverage.values())
        summary.append(["Coverage (priced / considered costable)", f"{priced} / {considered}"])
    warnings = bom.get("warnings") or []
    summary.append(["Warnings", len(warnings)])
    if warnings:
        summary.append([])
        summary.append(["Warnings detail"])
        for warning in warnings:
            summary.append(["Warning", warning])

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
