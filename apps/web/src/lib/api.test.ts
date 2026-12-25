import { describe, expect, it } from "vitest";

import { isActiveJobStatus } from "./api";

describe("isActiveJobStatus", () => {
  it("treats queued/in-progress states as active", () => {
    for (const s of ["queued", "validating", "processing", "rendering", "uploading"]) {
      expect(isActiveJobStatus(s)).toBe(true);
    }
  });

  it("treats terminal states as inactive", () => {
    for (const s of ["completed", "partially_completed", "failed", "cancelled"]) {
      expect(isActiveJobStatus(s)).toBe(false);
    }
  });
});
