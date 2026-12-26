/**
 * Shared scene configuration — TypeScript mirror of the backend schema
 * (`apps/api/app/schemas/scene.py`). ONE versioned config drives both the
 * live preview and the final render (Stage 4). Field names are identical
 * snake_case on the wire.
 *
 * Rotation convention (matches backend): `orientation.euler_deg` is
 * [x, y, z] degrees applied as R = Rz·Ry·Rx about the bbox center.
 */

export interface CameraAngle {
  name: string;
  azimuth_deg: number;
  elevation_deg: number;
}

export interface CameraConfig {
  type: "perspective" | "orthographic";
  fov_deg: number;
  margin: number;
}

export interface OrientationConfig {
  euler_deg: [number, number, number];
}

export interface LightingConfig {
  key_intensity: number;
  fill_intensity: number;
  rim_intensity: number;
  environment_intensity: number;
  shadows_enabled: boolean;
  key_color: string;
  fill_color: string;
  rim_color: string;
  key_azimuth_deg: number;
  key_elevation_deg: number;
  shadow_softness: number;
  exposure: number;
}

export interface EnvironmentConfig {
  hdri_id: string | null;
  hdri_url: string | null;
}

export interface BackgroundConfig {
  type: "solid" | "gradient" | "transparent" | "image";
  color: string;
  gradient_from: string;
  gradient_to: string;
  image_id: string | null;
  image_url: string | null;
}

export interface GroundConfig {
  enabled: boolean;
  color: string;
}

export interface OutputConfig {
  width: number;
  height: number;
  format: "png" | "jpeg";
}

export interface RenderQualityConfig {
  engine: "eevee" | "cycles";
  samples: number;
  denoising: boolean;
}

export interface SceneConfig {
  version: 1;
  preset_id: string | null;
  preset_version: string | null;
  environment: EnvironmentConfig;
  camera: CameraConfig;
  orientation: OrientationConfig;
  lighting: LightingConfig;
  background: BackgroundConfig;
  ground: GroundConfig;
  output: OutputConfig;
  quality: RenderQualityConfig;
  angles: CameraAngle[];
}

export const STANDARD_ANGLE_NAMES = [
  "three-quarter",
  "front",
  "back",
  "left",
  "right",
  "top",
] as const;

export function defaultSceneConfig(): SceneConfig {
  return {
    version: 1,
    preset_id: null,
    preset_version: null,
    environment: { hdri_id: null, hdri_url: null },
    camera: { type: "perspective", fov_deg: 40, margin: 1.2 },
    orientation: { euler_deg: [0, 0, 0] },
    lighting: {
      key_intensity: 2.5,
      fill_intensity: 0.8,
      rim_intensity: 1.5,
      environment_intensity: 0.6,
      shadows_enabled: true,
      key_color: "#ffffff",
      fill_color: "#dbeafe",
      rim_color: "#ffffff",
      key_azimuth_deg: 35,
      key_elevation_deg: 50,
      shadow_softness: 0.5,
      exposure: 0,
    },
    background: {
      type: "solid",
      color: "#18181b",
      gradient_from: "#27272a",
      gradient_to: "#09090b",
      image_id: null,
      image_url: null,
    },
    ground: { enabled: true, color: "#232326" },
    output: { width: 1024, height: 1024, format: "png" },
    quality: { engine: "eevee", samples: 64, denoising: true },
    angles: [
      { name: "three-quarter", azimuth_deg: 35, elevation_deg: 20 },
      { name: "front", azimuth_deg: 0, elevation_deg: 10 },
      { name: "back", azimuth_deg: 180, elevation_deg: 10 },
      { name: "left", azimuth_deg: -90, elevation_deg: 10 },
      { name: "right", azimuth_deg: 90, elevation_deg: 10 },
      { name: "top", azimuth_deg: 0, elevation_deg: 80 },
    ],
  };
}
