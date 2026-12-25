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
  margin = 1.15,
): CameraFit {
  const radius = Math.max(0.001, Math.hypot(size[0], size[1], size[2]) / 2);
  const vFov = (fovDegrees * Math.PI) / 180;
  // Horizontal FOV shrinks on portrait viewports — fit to the tighter axis.
  const hFov = 2 * Math.atan(Math.tan(vFov / 2) * Math.max(aspect, 0.01));
  const fitFov = Math.min(vFov, hFov);
  const distance = (radius / Math.tan(fitFov / 2)) * margin;
  const direction: Vec3 = [1, 0.55, 1.35];
  const length = Math.hypot(...direction) || 1;
  const unit = direction.map((v) => v / length) as Vec3;
  const position = center.map((c, i) => c + unit[i] * distance) as Vec3;
  return { position, target: [...center] as Vec3, distance };
}

type Mat3 = [[number, number, number], [number, number, number], [number, number, number]];

/** Rotation matrix R = Rz·Ry·Rx for [x, y, z] degrees (matches backend). */
export function matFromEulerDeg(eulerDeg: [number, number, number]): Mat3 {
  const [x, y, z] = eulerDeg.map((d) => (d * Math.PI) / 180) as [number, number, number];
  const [cx, sx] = [Math.cos(x), Math.sin(x)];
  const [cy, sy] = [Math.cos(y), Math.sin(y)];
  const [cz, sz] = [Math.cos(z), Math.sin(z)];
  const rx: Mat3 = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]];
  const ry: Mat3 = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]];
  const rz: Mat3 = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]];
  const mul = (a: Mat3, b: Mat3): Mat3 => {
    const out: Mat3 = [
      [0, 0, 0],
      [0, 0, 0],
      [0, 0, 0],
    ];
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j < 3; j++) {
        out[i][j] = a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j];
      }
    }
    return out;
  };
  return mul(rz, mul(ry, rx));
}

export interface RotatedBounds {
  min: Vec3;
  max: Vec3;
  size: Vec3;
  center: Vec3;
}

/** Bounds after rotating about the bbox center (matches backend service). */
export function rotatedBounds(center: Vec3, size: Vec3, eulerDeg: [number, number, number]): RotatedBounds {
  const m = matFromEulerDeg(eulerDeg);
  const min: Vec3 = [Infinity, Infinity, Infinity];
  const max: Vec3 = [-Infinity, -Infinity, -Infinity];
  for (const dx of [-size[0] / 2, size[0] / 2]) {
    for (const dy of [-size[1] / 2, size[1] / 2]) {
      for (const dz of [-size[2] / 2, size[2] / 2]) {
        const rotated: Vec3 = [
          m[0][0] * dx + m[0][1] * dy + m[0][2] * dz,
          m[1][0] * dx + m[1][1] * dy + m[1][2] * dz,
          m[2][0] * dx + m[2][1] * dy + m[2][2] * dz,
        ];
        for (let i = 0; i < 3; i++) {
          const world = center[i] + rotated[i];
          min[i] = Math.min(min[i], world);
          max[i] = Math.max(max[i], world);
        }
      }
    }
  }
  const rotatedSize: Vec3 = [max[0] - min[0], max[1] - min[1], max[2] - min[2]];
  return { min, max, size: rotatedSize, center };
}

/** Unit direction from target toward camera. az 0 = +Z, el 0 = horizon. */
export function directionFromAngles(azimuthDeg: number, elevationDeg: number): Vec3 {
  const az = (azimuthDeg * Math.PI) / 180;
  const el = (elevationDeg * Math.PI) / 180;
  return [Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el)];
}

export function formatDimensions(dimensions: number[] | null | undefined): string {
  if (!dimensions || dimensions.length !== 3) return "—";
  const fmt = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(2));
  return `${dimensions.map(fmt).join(" × ")} units`;
}
