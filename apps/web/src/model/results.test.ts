import { describe, expect, it } from "vitest";
import { loadingTone, voltageTone } from "./results";

describe("result color thresholds", () => {
  it("classifies voltage at normal, warning, and critical limits", () => {
    expect(voltageTone(0.99)).toBe("normal");
    expect(voltageTone(0.94)).toBe("warning");
    expect(voltageTone(0.92)).toBe("critical");
    expect(voltageTone(1.08)).toBe("critical");
  });

  it("classifies branch loading at 80% and 100%", () => {
    expect(loadingTone(79.9)).toBe("normal");
    expect(loadingTone(80)).toBe("warning");
    expect(loadingTone(100)).toBe("critical");
  });
});
