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
  | "export_compliance_report"
  | "check_model"
  | "run_contingency"
  | "run_time_series"
  | "run_opf"
  | "pv_curve"
  | "qv_curve"
  | "run_dynamics"
  | "harmonic_scan"
  | "motor_starting"
  | "arc_flash"
  | "breaker_duty"
  | "size_cables";

export type McpTool = { name: McpToolAction; description: string };

export const MCP_TOOLS: McpTool[] = [
  { name: "list_packs", description: "List Standards Packs (id, version, SHA-256, currencies)" },
  { name: "run_load_flow", description: "Run load flow on the current grid" },
  { name: "run_short_circuit", description: "Run short-circuit study on the current grid" },
  { name: "generate_bom", description: "Bill of materials + costing from pack rates" },
  { name: "export_compliance_report", description: "Compliance report (HTML) from the pack template" },
  { name: "check_model", description: "PSS/E-style model data check (islands, dangling refs)" },
  { name: "run_contingency", description: "N-1 contingency analysis vs the base case" },
  { name: "run_time_series", description: "Load flow over load-scaling snapshots" },
  { name: "run_opf", description: "Optimal power flow (cost-minimised dispatch)" },
  { name: "pv_curve", description: "PV curve to voltage collapse (nose factor)" },
  { name: "qv_curve", description: "QV curve at a bus (voltage vs Mvar injection)" },
  { name: "run_dynamics", description: "Classical transient stability (swing equations)" },
  { name: "harmonic_scan", description: "Harmonic frequency scan → voltage THD" },
  { name: "motor_starting", description: "Motor starting voltage dip at a bus" },
  { name: "arc_flash", description: "IEEE 1584-2018 incident-energy estimate per bus" },
  { name: "breaker_duty", description: "Breaker duty table from a short-circuit run" },
  { name: "size_cables", description: "Auto-size cables: ampacity + voltage drop + SC withstand" },
];
