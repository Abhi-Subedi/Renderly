export type Vec3 = [number, number, number];

export interface CameraFit {
  position: Vec3;
  target: Vec3;
  /** Straight-line distance from target to fit the whole bounding sphere. */
  distance: number;
}

/**
 * Compute a camera position that frames a bounding sphere
 * (center + size) for a given vertical FOV, along a pleasant
 * three-quarter view direction. Pure math — unit-testable without WebGL.
 */
export function computeFit(
  center: Vec3,
  size: Vec3,
  fovDegrees: number,
  aspect = 1,
): CameraFit {
  const radius = Math.max(0.001, Math.hypot(size[0], size[1], size[2]) / 2);
  const vFov = (fovDegrees * Math.PI) / 180;
  // Horizontal FOV shrinks on portrait viewports — fit to the tighter axis.
  const hFov = 2 * Math.atan(Math.tan(vFov / 2) * Math.max(aspect, 0.01));
  const fitFov = Math.min(vFov, hFov);
  const distance = (radius / Math.tan(fitFov / 2)) * 1.15;
  const direction: Vec3 = [1, 0.55, 1.35];
  const length = Math.hypot(...direction) || 1;
  const unit = direction.map((v) => v / length) as Vec3;
  const position = center.map((c, i) => c + unit[i] * distance) as Vec3;
  return { position, target: [...center] as Vec3, distance };
}

export function formatDimensions(dimensions: number[] | null | undefined): string {
  if (!dimensions || dimensions.length !== 3) return "—";
  const fmt = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(2));
  return `${dimensions.map(fmt).join(" × ")} units`;
}
