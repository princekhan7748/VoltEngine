/** Time–current characteristic (TCC) types and log-log plot scaling (A1/B5). */

export type CurvePoint = { current_a: number; time_s: number };

export type RelayRow = {
  id: string;
  name: string;
  bus: string;
  curve: string;
  ct_primary_a: number;
  ct_secondary_a: number;
  pickup_a: number;
  pickup_secondary_a: number;
  tms: number;
  fault_current_a: number | null;
  operating_time_s: number | null;
};

export type PairRow = {
  id: string;
  upstream_relay: string;
  downstream_relay: string;
  fault_bus: string;
  fault_current_a: number | null;
  downstream_time_s: number | null;
  upstream_time_s: number | null;
  margin_s: number | null;
  required_cti_s: number;
  pass: boolean;
};

export type TccReport = {
  relays: RelayRow[];
  pairs: PairRow[];
  curves: Record<string, CurvePoint[]>;
  all_pairs_pass: boolean;
};

export const RELAY_CURVES: { id: string; label: string }[] = [
  { id: "iec_standard_inverse", label: "IEC standard inverse" },
  { id: "iec_very_inverse", label: "IEC very inverse" },
  { id: "iec_extremely_inverse", label: "IEC extremely inverse" },
  { id: "definitive_time", label: "Definitive time" },
  { id: "ieee_moderately_inverse", label: "IEEE moderately inverse" },
  { id: "ieee_very_inverse", label: "IEEE very inverse" },
  { id: "ieee_extremely_inverse", label: "IEEE extremely inverse" },
];

export const TCC_PLOT_COLORS = [
  "var(--accent-ink)",
  "var(--blue)",
  "var(--warn)",
  "var(--purple)",
  "var(--teal)",
  "var(--bad)",
];

export type LogDomain = { min: number; max: number };

/** Plot domains (log10 decades) covering every curve point, with margin. */
export function curveDomains(report: TccReport): { x: LogDomain; y: LogDomain } {
  const currents = Object.values(report.curves).flatMap((points) => points.map((p) => p.current_a));
  const times = Object.values(report.curves).flatMap((points) => points.map((p) => p.time_s));
  const decade = (values: number[], fallback: LogDomain): LogDomain => {
    const finite = values.filter((v) => Number.isFinite(v) && v > 0);
    if (!finite.length) return fallback;
    return {
      min: Math.floor(Math.log10(Math.min(...finite))) - 0.3,
      max: Math.ceil(Math.log10(Math.max(...finite))) + 0.3,
    };
  };
  return {
    x: decade(currents, { min: 1, max: 5 }),
    y: decade(times, { min: -2, max: 2 }),
  };
}

/** Map a (current, time) point onto plot coordinates; null when outside the domains. */
export function plotPoint(
  current: number,
  time: number,
  domains: { x: LogDomain; y: LogDomain },
  width: number,
  height: number,
  pad: number,
): { x: number; y: number } | null {
  if (!(current > 0) || !(time > 0)) return null;
  const lx = Math.log10(current);
  const ly = Math.log10(time);
  if (lx < domains.x.min || lx > domains.x.max || ly < domains.y.min || ly > domains.y.max) return null;
  const innerW = width - pad * 2;
  const innerH = height - pad * 2;
  return {
    x: pad + ((lx - domains.x.min) / (domains.x.max - domains.x.min)) * innerW,
    y: pad + (1 - (ly - domains.y.min) / (domains.y.max - domains.y.min)) * innerH,
  };
}

/** SVG path for one curve; breaks the line where points leave the plot area. */
export function curvePath(
  points: CurvePoint[],
  domains: { x: LogDomain; y: LogDomain },
  width: number,
  height: number,
  pad: number,
): string {
  const segments: string[] = [];
  let penDown = false;
  for (const point of points) {
    const mapped = plotPoint(point.current_a, point.time_s, domains, width, height, pad);
    if (!mapped) {
      penDown = false;
      continue;
    }
    segments.push(`${penDown ? "L" : "M"}${mapped.x.toFixed(1)},${mapped.y.toFixed(1)}`);
    penDown = true;
  }
  return segments.join(" ");
}
