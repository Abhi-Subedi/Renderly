import { describe, expect, it } from "vitest";

import { MAX_MODEL_SIZE_BYTES, formatBytes, validateModelFile } from "./upload";

function fakeFile(name: string, size: number): File {
  return { name, size } as File;
}

describe("validateModelFile", () => {
  it("accepts .glb and .gltf (case-insensitive)", () => {
    expect(validateModelFile(fakeFile("chair.glb", 100))).toBeNull();
    expect(validateModelFile(fakeFile("table.GLTF", 100))).toBeNull();
  });

  it("rejects other extensions", () => {
    expect(validateModelFile(fakeFile("model.obj", 100))).toMatch(/Unsupported/);
    expect(validateModelFile(fakeFile("archive.zip", 100))).toMatch(/Unsupported/);
  });

  it("rejects empty and oversized files", () => {
    expect(validateModelFile(fakeFile("empty.glb", 0))).toMatch(/empty/);
    expect(validateModelFile(fakeFile("big.glb", MAX_MODEL_SIZE_BYTES + 1))).toMatch(/limit/);
  });
});

describe("formatBytes", () => {
  it("formats bytes and mebibytes", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1536)).toBe("1.5 KiB");
    expect(formatBytes(2 * 1024 * 1024)).toBe("2.0 MiB");
  });
});
