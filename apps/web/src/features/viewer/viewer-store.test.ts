import { beforeEach, describe, expect, it } from "vitest";

import { useViewerStore } from "./viewer-store";

describe("viewer store commands", () => {
  beforeEach(() => {
    useViewerStore.setState({ command: null });
  });

  it("fit then reset increments the nonce each time", () => {
    useViewerStore.getState().requestFit();
    expect(useViewerStore.getState().command).toEqual({ type: "fit", nonce: 1 });
    useViewerStore.getState().requestReset();
    expect(useViewerStore.getState().command).toEqual({ type: "reset", nonce: 2 });
  });

  it("clearCommand only clears its own nonce", () => {
    useViewerStore.getState().requestFit();
    useViewerStore.getState().clearCommand(999);
    expect(useViewerStore.getState().command?.type).toBe("fit");
    useViewerStore.getState().clearCommand(1);
    expect(useViewerStore.getState().command).toBeNull();
  });
});
