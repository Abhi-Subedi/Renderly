import { describe, expect, it } from "vitest";

import { cn } from "./utils";

describe("cn", () => {
  it("merges conditional classes", () => {
    expect(cn("p-2", false && "p-4", "px-4")).toBe("p-2 px-4");
  });

  it("resolves Tailwind conflicts in favor of the last class", () => {
    expect(cn("bg-red-500", "bg-blue-500")).toBe("bg-blue-500");
  });
});
