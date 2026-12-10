/** MCP tool catalogue mirrored in the in-app tools panel.

 * These are the same tool names the core MCP server (`volt-mcp`, see
 * core/src/voltengine/mcp_server.py) exposes to external agents over
 * stdio. In the UI each tool runs against the local solver API so the
 * engineer sees exactly what an agent would get. Kept in sync by test.
 */

export type McpToolAction =
  | "list_packs"
  | "run_load_flow"
  | "run_short_circuit"
  | "generate_bom"
  | "export_compliance_report";

export type McpTool = { name: McpToolAction; description: string };

export const MCP_TOOLS: McpTool[] = [
  { name: "list_packs", description: "List Standards Packs (id, version, SHA-256, currencies)" },
  { name: "run_load_flow", description: "Run load flow on the current grid" },
  { name: "run_short_circuit", description: "Run short-circuit study on the current grid" },
  { name: "generate_bom", description: "Bill of materials + costing from pack rates" },
  { name: "export_compliance_report", description: "Compliance report (HTML) from the pack template" },
];
