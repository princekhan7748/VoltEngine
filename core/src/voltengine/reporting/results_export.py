"""Export study results to xlsx workbooks via openpyxl."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from voltengine.cgm.models import StudyResults, VoltGrid
from voltengine.reporting.compare import COLLECTIONS

STUDY_SHEETS: tuple[str, ...] = (
    "buses_LF",
    "lines_LF",
    "transformers_LF",
    "buses_SC",
)


def _bus_rows(results: StudyResults) -> list[dict[str, Any]]:
    return [
        {
            "id": bus_id,
            "vm_pu": res.vm_pu,
            "va_degree": res.va_degree,
            "p_mw": res.p_mw,
            "q_mvar": res.q_mvar,
        }
        for bus_id, res in results.buses.items()
    ]


def _branch_rows(branch_results: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "id": el_id,
            "loading_percent": res.loading_percent,
            "i_ka": res.i_ka,
            "p_from_mw": res.p_from_mw,
            "q_from_mvar": res.q_from_mvar,
            "p_to_mw": res.p_to_mw,
            "q_to_mvar": res.q_to_mvar,
            "pl_mw": res.pl_mw,
            "ql_mvar": res.ql_mvar,
        }
        for el_id, res in branch_results.items()
    ]


def _sc_bus_rows(results: StudyResults) -> list[dict[str, Any]]:
    return [
        {
            "id": bus_id,
            "ikss_ka": res.ikss_ka,
            "ip_ka": res.ip_ka,
            "ith_ka": res.ith_ka,
            "skss_mw": res.skss_mw,
        }
        for bus_id, res in results.short_circuit.items()
    ]


def results_to_rows(results_list: dict[str, StudyResults]) -> dict[str, list[dict]]:
    """Convert study results into plain-dict rows keyed by sheet name.

    Load-flow results contribute ``buses_LF``, ``lines_LF``, ``transformers_LF``;
    short-circuit results contribute ``buses_SC``.
    """
    rows: dict[str, list[dict]] = {name: [] for name in STUDY_SHEETS}
    for results in results_list.values():
        if results.study == "load_flow":
            rows["buses_LF"] = _bus_rows(results)
            rows["lines_LF"] = _branch_rows(results.lines)
            rows["transformers_LF"] = _branch_rows(results.transformers)
        elif results.study == "short_circuit":
            rows["buses_SC"] = _sc_bus_rows(results)
    return rows


def _write_sheet(ws, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    header = list(rows[0].keys())
    ws.append(header)
    for row in rows:
        ws.append([row.get(col) for col in header])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for index, col in enumerate(header, 1):
        width = len(str(col))
        for row in rows:
            value = row.get(col)
            if value is not None:
                width = max(width, len(str(value)))
        ws.column_dimensions[get_column_letter(index)].width = min(max(width + 2, 8), 60)


def export_results_xlsx(
    grid: VoltGrid | dict[str, Any],
    results_by_study: dict[str, StudyResults],
    path: str | Path,
) -> Path:
    """Write an xlsx workbook with sheets:
    ``buses_LF``, ``lines_LF``, ``transformers_LF``, ``buses_SC``,
    ``violations`` (union across studies) and ``summary`` (grid id/name,
    per-study converged/solver/elapsed, pack/violation counts).
    """
    from voltengine.cgm.models import VoltGrid as _VG

    if isinstance(grid, dict):
        grid = _VG.model_validate(grid)

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    rows_by_sheet = results_to_rows(results_by_study)

    wb = Workbook()
    for name in STUDY_SHEETS:
        _write_sheet(wb.create_sheet(name), rows_by_sheet.get(name, []))

    # violations: union across studies
    viol_rows: list[dict[str, Any]] = []
    for study_name, results in results_by_study.items():
        for violation in results.violations:
            viol_rows.append(
                {
                    "study": study_name,
                    "rule": violation.rule,
                    "element": violation.element,
                    "severity": violation.severity,
                    "value": violation.value,
                    "limit": violation.limit,
                    "message": violation.message,
                }
            )
    _write_sheet(wb.create_sheet("violations"), viol_rows)

    # summary
    ws = wb.create_sheet("summary")
    ws.append(["grid_id", grid.id])
    ws.append(["grid_name", grid.name])
    ws.append([])
    ws.append(
        [
            "study",
            "converged",
            "solver",
            "elapsed_ms",
            "pack_id",
            "pack_version",
            "violations",
        ]
    )
    for study_name, results in results_by_study.items():
        ws.append(
            [
                study_name,
                results.converged,
                results.solver,
                round(results.elapsed_ms, 2) if results.elapsed_ms is not None else None,
                results.pack_id,
                results.pack_version,
                len(results.violations),
            ]
        )
    _autosize(ws)

    # drop the default empty sheet
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]

    wb.save(out)
    return out


def _autosize(ws) -> None:
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is not None:
                column = get_column_letter(cell.column)
                width = len(str(cell.value))
                current = ws.column_dimensions[column].width or 8
                ws.column_dimensions[column].width = min(max(current, width + 2), 60)

__all__ = ["results_to_rows", "export_results_xlsx", "STUDY_SHEETS"]
