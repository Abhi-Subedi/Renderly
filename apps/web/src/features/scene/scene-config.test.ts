import { describe, expect, it } from "vitest";

import { defaultSceneConfig } from "./scene-config";
import {
  directionFromAngles,
  matFromEulerDeg,
  rotatedBounds,
} from "@/features/viewer/viewer-math";

describe("defaultSceneConfig", () => {
  it("is version 1 with Eevee default and 4 named angles", () => {
    const config = defaultSceneConfig();
    expect(config.version).toBe(1);
    expect(config.quality.engine).toBe("eevee");
    expect(config.camera.type).toBe("perspective");
    expect(config.angles.map((a) => a.name)).toEqual([
      "three-quarter",
      "front",
      "back",
      "left",
      "right",
      "top",
    ]);
  });

  it("returns independent copies", () => {
    const a = defaultSceneConfig();
    const b = defaultSceneConfig();
    a.camera.fov_deg = 99;
    expect(b.camera.fov_deg).not.toBe(99);
  });
});

describe("matFromEulerDeg", () => {
  it("zero rotation is identity", () => {
    const m = matFromEulerDeg([0, 0, 0]);
    expect(m[0]).toEqual([1, 0, 0]);
    expect(m[1]).toEqual([0, 1, 0]);
    expect(m[2]).toEqual([0, 0, 1]);
  });

  it("yaw 90° maps +X to -Z (right-handed, Y-up)", () => {
    const m = matFromEulerDeg([0, 90, 0]);
    // rotating vector (1,0,0): result is first column applied -> (cos90, 0, -sin90)
    expect(m[0][0]).toBeCloseTo(0);
    expect(m[2][0]).toBeCloseTo(-1);
  });
});

describe("rotatedBounds", () => {
  it("yaw 90° swaps X/Z extents, center unchanged", () => {
    const result = rotatedBounds([1, 0.5, 2], [2, 1, 4], [0, 90, 0]);
    expect(result.center).toEqual([1, 0.5, 2]);
    result.size.forEach((v, i) => expect(v).toBeCloseTo([4, 1, 2][i]));
    expect(result.min[1]).toBeCloseTo(0);
  });

  it("pitch -90° moves Z extent into Y (Z-up correction)", () => {
    const result = rotatedBounds([1, 0.5, 2], [2, 1, 4], [-90, 0, 0]);
    result.size.forEach((v, i) => expect(v).toBeCloseTo([2, 4, 1][i]));
    expect(result.min[1]).toBeCloseTo(0.5 - 2);
  });

  it("identity keeps bounds", () => {
    const result = rotatedBounds([5, 5, 5], [2, 2, 2], [0, 0, 0]);
    expect(result.min).toEqual([4, 4, 4]);
    expect(result.max).toEqual([6, 6, 6]);
  });
});

describe("directionFromAngles", () => {
  it("front is +Z, top is mostly +Y, side is +X", () => {
    const front = directionFromAngles(0, 0);
    expect(front[2]).toBeCloseTo(1);
    const top = directionFromAngles(0, 80);
    expect(top[1]).toBeGreaterThan(0.98);
    const side = directionFromAngles(90, 0);
    expect(side[0]).toBeCloseTo(1);
  });
});
