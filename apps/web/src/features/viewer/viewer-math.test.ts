import { describe, expect, it } from "vitest";

import { computeFit, formatDimensions } from "./viewer-math";

describe("computeFit", () => {
  it("places the camera farther away for larger models", () => {
    const small = computeFit([0, 0, 0], [1, 1, 1], 45);
    const large = computeFit([0, 0, 0], [10, 10, 10], 45);
    expect(large.distance).toBeGreaterThan(small.distance * 5);
    expect(large.distance).toBeLessThan(small.distance * 20);
  });

  it("targets the model center and offsets diagonally", () => {
    const fit = computeFit([10, 0, 0], [1, 2, 3], 45);
    expect(fit.target).toEqual([10, 0, 0]);
    expect(fit.position[0]).toBeGreaterThan(10);
    expect(fit.position[2]).toBeGreaterThan(0);
  });

  it("moves farther on portrait aspect ratios", () => {
    const square = computeFit([0, 0, 0], [1, 1, 1], 45, 1);
    const portrait = computeFit([0, 0, 0], [1, 1, 1], 45, 0.4);
    expect(portrait.distance).toBeGreaterThan(square.distance);
  });

  it("handles a zero-size bounding box without NaN", () => {
    const fit = computeFit([0, 0, 0], [0, 0, 0], 45);
    expect(fit.position.every(Number.isFinite)).toBe(true);
  });
});

describe("formatDimensions", () => {
  it("formats three components and falls back to a dash", () => {
    expect(formatDimensions([1, 2, 3.5])).toBe("1 × 2 × 3.50 units");
    expect(formatDimensions(null)).toBe("—");
    expect(formatDimensions(undefined)).toBe("—");
  });
});
