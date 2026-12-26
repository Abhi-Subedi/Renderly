"use client";

import { OrbitControls, OrthographicCamera, useGLTF, useProgress } from "@react-three/drei";
import { Canvas, useThree } from "@react-three/fiber";
import { AlertTriangle, Loader2, RotateCcw } from "lucide-react";
import { Component, Suspense, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import * as THREE from "three";

import { Button } from "@/components/ui/button";
import { aiBackgroundUrl } from "@/lib/api";
import type { SceneConfig } from "@/features/scene/scene-config";

import {
  computeFit,
  directionFromAngles,
  matFromEulerDeg,
  rotatedBounds,
  type Vec3,
} from "./viewer-math";
import { useViewerStore } from "./viewer-store";

interface ControlsLike {
  target: THREE.Vector3;
  update: () => void;
}

interface HomeView {
  position: Vec3;
  target: Vec3;
  distance: number;
  zoom?: number;
}

/**
 * Camera rig: initial fit, fit/reset commands, preset-angle commands.
 * The initial fit waits for OrbitControls to register (makeDefault),
 * otherwise the controls reset the camera on mount and override it.
 */
function CameraRig({
  center,
  rotatedSize,
  radius,
  config,
}: {
  center: Vec3;
  rotatedSize: Vec3;
  radius: number;
  config: SceneConfig;
}) {
  const camera = useThree((s) => s.camera);
  const viewportSize = useThree((s) => s.size);
  const controls = useThree((s) => s.controls) as ControlsLike | null;
  const fov = camera instanceof THREE.PerspectiveCamera ? camera.fov : config.camera.fov_deg;
  const homeRef = useRef<HomeView | null>(null);
  const initialFitDoneRef = useRef(false);
  const command = useViewerStore((s) => s.command);
  const clearCommand = useViewerStore((s) => s.clearCommand);

  const applyFit = (azimuthDeg = 35, elevationDeg = 20) => {
    const aspect = viewportSize.height > 0 ? viewportSize.width / viewportSize.height : 1;
    if (camera instanceof THREE.OrthographicCamera) {
      const dir = directionFromAngles(azimuthDeg, elevationDeg);
      const distance = Math.max(radius * 3, 0.1);
      const position = center.map((c, i) => c + dir[i] * distance) as Vec3;
      const neededHeight = Math.max(2 * radius * config.camera.margin, 0.001);
      const zoom = viewportSize.height / neededHeight;
      camera.position.set(...position);
      camera.zoom = zoom;
      camera.updateProjectionMatrix();
      homeRef.current = { position, target: [...center], distance, zoom };
    } else {
      const fit = computeFit(center, rotatedSize, fov, aspect, config.camera.margin);
      const dir = directionFromAngles(azimuthDeg, elevationDeg);
      const position = center.map((c, i) => c + dir[i] * fit.distance) as Vec3;
      camera.position.set(...position);
      homeRef.current = { position, target: fit.target, distance: fit.distance };
    }
    if (controls) {
      controls.target.set(...center);
      controls.update();
    } else {
      camera.lookAt(...center);
    }
  };

  const applyHome = () => {
    const home = homeRef.current;
    if (!home) return;
    camera.position.set(...home.position);
    if (home.zoom !== undefined && camera instanceof THREE.OrthographicCamera) {
      camera.zoom = home.zoom;
      camera.updateProjectionMatrix();
    }
    if (controls) {
      controls.target.set(...home.target);
      controls.update();
    } else {
      camera.lookAt(...home.target);
    }
  };

  // Initial fit once controls are registered.
  useEffect(() => {
    if (controls && !initialFitDoneRef.current) {
      initialFitDoneRef.current = true;
      applyFit();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [controls]);

  // Refit (keeping the default hero angle) when framing inputs change.
  const framingKey = `${config.camera.type}|${config.camera.fov_deg}|${config.camera.margin}|${config.orientation.euler_deg.join(",")}`;
  useEffect(() => {
    if (initialFitDoneRef.current) applyFit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [framingKey]);

  useEffect(() => {
    if (!command) return;
    if (command.type === "fit") {
      applyFit();
    } else if (command.type === "reset") {
      applyHome();
    } else if (command.type === "angle") {
      const home = homeRef.current;
      if (home) {
        const dir = directionFromAngles(command.azimuthDeg, command.elevationDeg);
        const distance = home.distance;
        camera.position.set(
          home.target[0] + dir[0] * distance,
          home.target[1] + dir[1] * distance,
          home.target[2] + dir[2] * distance,
        );
        if (controls) {
          controls.target.set(...home.target);
          controls.update();
        } else {
          camera.lookAt(...home.target);
        }
      }
    }
    clearCommand(command.nonce);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [command]);

  return null;
}

/**
 * Fetches the model bytes through the credentialed API client (the
 * session cookie is required since Stage 7; Three's loader cannot send
 * it cross-origin), then hands GLTFLoader a blob URL.
 */
function SceneContent({ url, config }: { url: string; config: SceneConfig }) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [fetchError, setFetchError] = useState<Error | null>(null);

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    setBlobUrl(null);
    setFetchError(null);
    fetch(url, { credentials: "include" })
      .then(async (res) => {
        if (!res.ok) throw new Error(`Could not load the model (${res.status}).`);
        return res.blob();
      })
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setBlobUrl(objectUrl);
      })
      .catch((err: unknown) => {
        if (!cancelled) setFetchError(err instanceof Error ? err : new Error("Model load failed"));
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url]);

  if (fetchError) throw fetchError;
  if (!blobUrl) return null;
  return <SceneContentInner url={blobUrl} config={config} />;
}

function SceneContentInner({ url, config }: { url: string; config: SceneConfig }) {
  const gltf = useGLTF(url);
  const keyLightRef = useRef<THREE.DirectionalLight>(null);

  const { center, size } = useMemo(() => {
    gltf.scene.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(gltf.scene);
    const c = box.getCenter(new THREE.Vector3());
    const s = box.getSize(new THREE.Vector3());
    return {
      center: [c.x, c.y, c.z] as Vec3,
      size: [s.x, s.y, s.z] as Vec3,
    };
  }, [gltf.scene]);

  const rotated = useMemo(
    () => rotatedBounds(center, size, config.orientation.euler_deg),
    [center, size, config.orientation.euler_deg],
  );
  const radius = Math.max(Math.hypot(...rotated.size) / 2, 0.001);

  const quaternion = useMemo(() => {
    const m = matFromEulerDeg(config.orientation.euler_deg);
    const matrix = new THREE.Matrix4().set(
      m[0][0], m[0][1], m[0][2], 0,
      m[1][0], m[1][1], m[1][2], 0,
      m[2][0], m[2][1], m[2][2], 0,
      0, 0, 0, 1,
    );
    return new THREE.Quaternion().setFromRotationMatrix(matrix);
  }, [config.orientation.euler_deg]);

  // Shadows on the loaded meshes.
  useEffect(() => {
    gltf.scene.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        obj.castShadow = true;
        obj.receiveShadow = true;
      }
    });
  }, [gltf.scene]);

  // Key light aims at the model center with a shadow frustum sized to it.
  useEffect(() => {
    const light = keyLightRef.current;
    if (!light) return;
    const dir = directionFromAngles(
      config.lighting.key_azimuth_deg,
      config.lighting.key_elevation_deg,
    );
    light.position.set(
      center[0] + dir[0] * radius * 4,
      center[1] + dir[1] * radius * 4,
      center[2] + dir[2] * radius * 4,
    );
    light.target.position.set(...center);
    light.target.updateMatrixWorld();
    const cam = light.shadow.camera;
    cam.left = -radius * 1.6;
    cam.right = radius * 1.6;
    cam.top = radius * 1.6;
    cam.bottom = -radius * 1.6;
    cam.near = 0.1;
    cam.far = radius * 10;
    cam.updateProjectionMatrix();
  }, [center, radius, config.lighting.key_azimuth_deg, config.lighting.key_elevation_deg]);

  const { lighting, ground, background } = config;

  return (
    <>
      {background.type === "solid" && <color attach="background" args={[background.color]} />}
      <hemisphereLight args={["#ffffff", "#3f3f46", lighting.environment_intensity]} />
      <directionalLight
        ref={keyLightRef}
        intensity={lighting.key_intensity}
        color={lighting.key_color}
        castShadow={lighting.shadows_enabled}
        shadow-mapSize={[2048, 2048]}
        shadow-radius={lighting.shadow_softness * 8}
      />
      <directionalLight
        position={[center[0] - radius * 3, center[1] + radius, center[2] + radius * 2]}
        intensity={lighting.fill_intensity}
        color={lighting.fill_color}
      />
      <directionalLight
        position={[center[0] - radius * 2, center[1] + radius * 2, center[2] - radius * 3]}
        intensity={lighting.rim_intensity}
        color={lighting.rim_color}
      />
      <ExposureSetter exposure={lighting.exposure} />

      {/* Outer group at bbox center (rotation pivot), inner model recentered. */}
      <group position={center} quaternion={quaternion}>
        <group position={[-center[0], -center[1], -center[2]]}>
          <primitive object={gltf.scene} />
        </group>
      </group>

      {ground.enabled && (
        <mesh position={[center[0], rotated.min[1], center[2]]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <circleGeometry args={[radius * 4, 48]} />
          <meshStandardMaterial color={ground.color} roughness={1} metalness={0} />
        </mesh>
      )}

      <CameraRig center={center} rotatedSize={rotated.size} radius={radius} config={config} />
    </>
  );
}

function ExposureSetter({ exposure }: { exposure: number }) {
  const gl = useThree((s) => s.gl);
  useEffect(() => {
    gl.toneMappingExposure = Math.pow(2, exposure);
  }, [gl, exposure]);
  return null;
}

function LoadingOverlay() {
  const { active, progress } = useProgress();
  if (!active) return null;
  return (
    <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-2 bg-background/60">
      <Loader2 className="size-6 animate-spin text-muted-foreground" />
      <p className="text-sm text-muted-foreground">Loading model… {Math.round(progress)}%</p>
    </div>
  );
}

interface BoundaryState {
  error: Error | null;
  retryKey: number;
}

class ModelErrorBoundary extends Component<{ children: ReactNode }, BoundaryState> {
  state: BoundaryState = { error: null, retryKey: 0 };

  static getDerivedStateFromError(error: Error): Partial<BoundaryState> {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
          <AlertTriangle className="size-8 text-red-400" />
          <p className="text-sm font-medium">Could not display this model</p>
          <p className="max-w-sm text-xs text-muted-foreground">
            {this.state.error.message || "The file may be corrupt or use unsupported features."}
          </p>
          <Button
            size="sm"
            variant="outline"
            onClick={() => this.setState((s) => ({ error: null, retryKey: s.retryKey + 1 }))}
          >
            <RotateCcw /> Retry
          </Button>
        </div>
      );
    }
    return (
      <div key={this.state.retryKey} className="h-full">
        {this.props.children}
      </div>
    );
  }
}

export function ModelViewer({ url, config }: { url: string; config: SceneConfig }) {
  const isOrtho = config.camera.type === "orthographic";
  const bgImageUrl =
    config.background.type === "image"
      ? (config.background.image_url ??
        (config.background.image_id ? aiBackgroundUrl(config.background.image_id) : null))
      : null;
  const wrapperStyle =
    config.background.type === "gradient"
      ? {
          background: `linear-gradient(180deg, ${config.background.gradient_from}, ${config.background.gradient_to})`,
        }
      : bgImageUrl
        ? {
            backgroundImage: `url(${bgImageUrl})`,
            backgroundSize: "cover",
            backgroundPosition: "center",
          }
        : undefined;

  return (
    <ModelErrorBoundary>
      <div className="relative h-full w-full" style={wrapperStyle}>
        <Canvas
          key={config.camera.type}
          shadows
          camera={isOrtho ? undefined : { fov: config.camera.fov_deg, position: [3, 2, 4], near: 0.01, far: 1000 }}
          dpr={[1, 2]}
          gl={{ antialias: true, alpha: config.background.type !== "solid" }}
        >
          {isOrtho && <OrthographicCamera makeDefault position={[3, 2, 4]} zoom={100} near={-100} far={1000} />}
          <Suspense fallback={null}>
            <SceneContent url={url} config={config} />
          </Suspense>
          <OrbitControls makeDefault enableDamping dampingFactor={0.1} minDistance={0.01} />
        </Canvas>
        <LoadingOverlay />
      </div>
    </ModelErrorBoundary>
  );
}
