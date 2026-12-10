"""Minimal MCP-compatible stdio server for VoltEngine.

Implements JSON-RPC 2.0 over newline-delimited stdin/stdout.
Methods: initialize, notifications/initialized, ping, tools/list, tools/call.
Tools: list_packs, run_load_flow, run_short_circuit, generate_bom, export_compliance_report.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from voltengine.cgm.models import VoltGrid
from voltengine.packs.loader import list_packs as _list_packs, load_pack, DEFAULT_STANDARDS
from voltengine.solvers.studies import run_load_flow, run_short_circuit
from voltengine.reporting import generate_bom, render_compliance_report


PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "voltengine", "version": "0.1.0"}

TOOLS = [
    {
        "name": "list_packs",
        "description": "List available standards packs with metadata",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "run_load_flow",
        "description": "Run load flow study on a grid",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grid": {"type": "object", "description": "VoltGrid object"},
                "pack_id": {"type": "string", "description": "Standards pack ID (optional)"},
                "options": {"type": "object", "description": "Solver options (optional)"},
            },
            "required": ["grid"],
        },
    },
    {
        "name": "run_short_circuit",
        "description": "Run short circuit study on a grid",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grid": {"type": "object", "description": "VoltGrid object"},
                "pack_id": {"type": "string", "description": "Standards pack ID (optional)"},
                "fault": {"type": "string", "enum": ["3ph", "1ph", "2ph"], "default": "3ph"},
                "case": {"type": "string", "enum": ["max", "min"], "default": "max"},
            },
            "required": ["grid"],
        },
    },
    {
        "name": "generate_bom",
        "description": "Generate Bill of Materials for a grid",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grid": {"type": "object", "description": "VoltGrid object"},
                "pack_id": {"type": "string", "description": "Standards pack ID (optional)"},
                "currency": {"type": "string", "description": "Currency code (optional, defaults to pack default)"},
            },
            "required": ["grid"],
        },
    },
    {
        "name": "export_compliance_report",
        "description": "Generate HTML compliance report for a grid",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grid": {"type": "object", "description": "VoltGrid object"},
                "pack_id": {"type": "string", "description": "Standards pack ID (optional)"},
            },
            "required": ["grid"],
        },
    },
]


def _resolve_pack(pack_id: str | None, grid: VoltGrid | None = None):
    """Resolve pack by ID, or use grid's standards_pack, or first available."""
    if pack_id:
        return load_pack(pack_id)
    if grid and grid.standards_pack and grid.standards_pack.id:
        try:
            return load_pack(grid.standards_pack.id)
        except FileNotFoundError:
            pass
    available = _list_packs()
    if not available:
        raise ValueError("No standards packs available")
    return load_pack(available[0]["id"])


def _default_currency(pack):
    default = pack.grid_defaults.get("default_currency")
    if default and default in pack.rates:
        return default
    if pack.rates:
        return sorted(pack.rates.keys())[0]
    raise ValueError(f"Pack '{pack.id}' has no rate currencies defined")


def handle_list_packs(_args: dict[str, Any]) -> dict[str, Any]:
    packs = _list_packs()
    result = []
    for item in packs:
        try:
            pack = load_pack(item["id"])
            result.append({
                "id": pack.id,
                "version": pack.version,
                "sha256": pack.sha256,
                "currencies": sorted(pack.rates.keys()),
            })
        except Exception as e:
            result.append({"id": item["id"], "version": item["version"], "error": str(e)})
    return {"packs": result}


def handle_run_load_flow(args: dict[str, Any]) -> dict[str, Any]:
    grid = VoltGrid.model_validate(args["grid"])
    pack = _resolve_pack(args.get("pack_id"), grid)
    options = args.get("options", {})
    result = run_load_flow(grid, rules=pack.rules, **options)
    return result.model_dump()


def handle_run_short_circuit(args: dict[str, Any]) -> dict[str, Any]:
    grid = VoltGrid.model_validate(args["grid"])
    pack = _resolve_pack(args.get("pack_id"), grid)
    fault = args.get("fault", "3ph")
    case = args.get("case", "max")
    result = run_short_circuit(grid, rules=pack.rules, fault=fault, case=case)
    return result.model_dump()


def handle_generate_bom(args: dict[str, Any]) -> dict[str, Any]:
    grid = VoltGrid.model_validate(args["grid"])
    pack = _resolve_pack(args.get("pack_id"), grid)
    currency = args.get("currency") or _default_currency(pack)
    return generate_bom(grid, pack, currency)


def handle_export_compliance_report(args: dict[str, Any]) -> dict[str, Any]:
    grid = VoltGrid.model_validate(args["grid"])
    pack = _resolve_pack(args.get("pack_id"), grid)
    html = render_compliance_report(grid, pack)
    return {"html": html}


TOOL_HANDLERS = {
    "list_packs": handle_list_packs,
    "run_load_flow": handle_run_load_flow,
    "run_short_circuit": handle_run_short_circuit,
    "generate_bom": handle_generate_bom,
    "export_compliance_report": handle_export_compliance_report,
}


def _make_error_response(id_: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": id_, "error": err}


def _make_success_response(id_: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Handle a single JSON-RPC message. Returns response dict or None for notifications."""
    method = msg.get("method")
    params = msg.get("params", {})
    id_ = msg.get("id")

    # Notifications have no id
    is_notification = id_ is None

    try:
        if method == "initialize":
            return _make_success_response(id_, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            })

        elif method == "notifications/initialized":
            # Notification, no response
            return None

        elif method == "ping":
            return _make_success_response(id_, {})

        elif method == "tools/list":
            return _make_success_response(id_, {"tools": TOOLS})

        elif method == "tools/call":
            tool_name = params.get("name")
            tool_args = params.get("arguments", {})
            handler = TOOL_HANDLERS.get(tool_name)
            if not handler:
                return _make_error_response(id_, -32601, f"Unknown tool: {tool_name}")
            try:
                result = handler(tool_args)
                return _make_success_response(id_, {
                    "content": [{"type": "text", "text": json.dumps(result)}]
                })
            except Exception as e:
                return _make_error_response(id_, -32603, f"Tool execution failed: {e}")

        else:
            return _make_error_response(id_, -32601, f"Method not found: {method}")

    except Exception as e:
        return _make_error_response(id_, -32603, f"Internal error: {e}")


def main(stdin_grid_loader=None) -> None:
    """Main loop reading JSON-RPC from stdin, writing responses to stdout."""
    # stdin_grid_loader is a hook for tests to inject a grid loader
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as e:
            err = _make_error_response(None, -32700, f"Parse error: {e}")
            print(json.dumps(err), flush=True)
            continue

        response = handle_message(msg)
        if response is not None:
            print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
