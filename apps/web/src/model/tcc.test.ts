import { describe, expect, it } from "vitest";
import { curveDomains, curvePath, plotPoint, type TccReport } from "./tcc";

const report: TccReport = {
  relays: [],
  pairs: [],
  all_pairs_pass: true,
  curves: {
    "r-lv": [
      { current_a: 100, time_s: 100 },
      { current_a: 1000, time_s: 1 },
      { current_a: 10000, time_s: 0.1 },
    ],
  },
};

describe("TCC log-log plot scaling", () => {
  it("computes decade domains covering all points", () => {
    const domains = curveDomains(report);
    expect(domains.x.min).toBeLessThanOrEqual(2);
    expect(domains.x.max).toBeGreaterThanOrEqual(4);
    expect(domains.y.min).toBeLessThanOrEqual(-1);
    expect(domains.y.max).toBeGreaterThanOrEqual(2);
  });

  it("maps larger currents right and longer times up", () => {
    const domains = curveDomains(report);
    const low = plotPoint(100, 100, domains, 720, 360, 40);
    const high = plotPoint(10000, 0.1, domains, 720, 360, 40);
    expect(low).not.toBeNull();
    expect(high).not.toBeNull();
    expect(high!.x).toBeGreaterThan(low!.x);
    expect(high!.y).toBeGreaterThan(low!.y);
  });

  it("returns null outside the domain and breaks the path there", () => {
    const domains = curveDomains(report);
    expect(plotPoint(1, 1, domains, 720, 360, 40)).toBeNull();
    const path = curvePath(
      [
        { current_a: 1000, time_s: 1 },
        { current_a: 1, time_s: 1 },
        { current_a: 10000, time_s: 0.1 },
      ],
      domains,
      720,
      360,
      40,
    );
    expect(path.match(/M/g) ?? []).toHaveLength(2);
    expect(path.match(/L/g) ?? []).toHaveLength(0);
  });
});
