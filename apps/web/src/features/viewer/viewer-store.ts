import { create } from "zustand";

export type ViewerCommand = { type: "fit" | "reset"; nonce: number } | null;

/**
 * One-shot camera commands from toolbar buttons (outside the Canvas)
 * to the in-Canvas rig. `nonce` makes repeated clicks distinguishable.
 */
interface ViewerState {
  command: ViewerCommand;
  requestFit: () => void;
  requestReset: () => void;
  clearCommand: (nonce: number) => void;
}

export const useViewerStore = create<ViewerState>()((set) => ({
  command: null,
  requestFit: () => set((s) => ({ command: { type: "fit", nonce: (s.command?.nonce ?? 0) + 1 } })),
  requestReset: () =>
    set((s) => ({ command: { type: "reset", nonce: (s.command?.nonce ?? 0) + 1 } })),
  clearCommand: (nonce) =>
    set((s) => (s.command?.nonce === nonce ? { command: null } : s)),
}));
