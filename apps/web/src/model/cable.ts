/** Automatic cable sizing report types (A5), mirroring `checks/cable_sizing.py`. */

import type { Grid } from "./flow";

export type CableCandidate = {
  catalog_ref: string | null;
  size_mm2: number;
  conductor: string | null;
  insulation: string | null;
  rated_kv: number | null;
  r_ohm_per_km: number;
  x_ohm_per_km: number;
  c_nf_per_km: number;
  max_i_ka: number;
};

export type CableChecks = {
  ampacity_a: number;
  ampacity_ok: boolean;
  drop_percent: number | null;
  drop_ok: boolean;
  min_sc_mm2: number | null;
  sc_ok: boolean | null;
  passes: boolean;
};

export type CableSizingRow = {
  line_id: string;
  from_bus: string;
  to_bus: string;
  length_km: number;
  parallel: number;
  vn_kv: number;
  current_a: number | null;
  cos_phi: number | null;
  fault_current_a: number | null;
  current_cable: CableCandidate;
  current_checks: CableChecks | null;
  required_cable: CableCandidate | null;
  proposed_cable: CableCandidate | null;
  status: "ok" | "undersized" | "no_candidate" | "no_load_data";
  reasons: string[];
};

export type CableSizingReport = {
  rows: CableSizingRow[];
  undersized_count: number;
  max_drop_percent: number;
  clearing_s: number;
  pack_id?: string;
  notes?: string[];
};

/** Apply a proposed cable to a line, returning a new grid (undo handled by the store). */
export function applyCableProposal(grid: Grid, lineId: string, proposed: CableCandidate): Grid {
  return {
    ...grid,
    lines: (grid.lines ?? []).map((line) =>
      line.id === lineId
        ? {
            ...line,
            catalog_ref: proposed.catalog_ref ?? line.catalog_ref,
            r_ohm_per_km: proposed.r_ohm_per_km,
            x_ohm_per_km: proposed.x_ohm_per_km,
            c_nf_per_km: proposed.c_nf_per_km,
            max_i_ka: proposed.max_i_ka,
          }
        : line,
    ),
  };
}
