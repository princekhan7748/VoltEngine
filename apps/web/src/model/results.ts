export type ResultTone = "normal" | "warning" | "critical";

export function voltageTone(value: number): ResultTone {
  if (value < 0.93 || value > 1.07) return "critical";
  if (value < 0.95 || value > 1.05) return "warning";
  return "normal";
}

export function loadingTone(value: number): ResultTone {
  if (value >= 100) return "critical";
  if (value >= 80) return "warning";
  return "normal";
}

