"use client";

import { OrbitControls, useGLTF, useProgress } from "@react-three/drei";
import { Canvas, useThree } from "@react-three/fiber";
import { AlertTriangle, Loader2, RotateCcw } from "lucide-react";
import { Component, Suspense, useEffect, useRef, type ReactNode, type RefObject } from "react";
import * as THREE from "three";

import { Button } from "@/components/ui/button";

import { computeFit, type CameraFit } from "./viewer-math";
import { useViewerStore } from "./viewer-store";

interface ControlsLike {
  target: THREE.Vector3;
  update: () => void;
}

/** Fit camera to the loaded model's bounding box; handle fit/reset commands. */
function CameraRig({ groupRef }: { groupRef: RefObject<THREE.Group | null> }) {
  const camera = useThree((s) => s.camera);
  const viewportSize = useThree((s) => s.size);
  const controls = useThree((s) => s.controls) as ControlsLike | null;
  const fov = camera instanceof THREE.PerspectiveCamera ? camera.fov : 45;
  const homeRef = useRef<CameraFit | null>(null);
  const initialFitDoneRef = useRef(false);
  const command = useViewerStore((s) => s.command);
  const clearCommand = useViewerStore((s) => s.clearCommand);

  const applyFit = () => {
    const group = groupRef.current;
    if (!group) return;
    group.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(group);
    if (box.isEmpty()) return;
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const aspect = viewportSize.height > 0 ? viewportSize.width / viewportSize.height : 1;
    const fit = computeFit(
      [center.x, center.y, center.z],
      [size.x, size.y, size.z],
      fov,
      aspect,
    );
    homeRef.current = fit;
    camera.position.set(...fit.position);
    if (controls) {
      controls.target.set(...fit.target);
      controls.update();
    }
    camera.lookAt(fit.target[0], fit.target[1], fit.target[2]);
  };

  // Initial fit — must wait until OrbitControls has registered itself
  // (makeDefault), otherwise the controls reset the camera on mount and
  // override the fit. Re-run when controls become available.
  useEffect(() => {
    if (controls && !initialFitDoneRef.current) {
      initialFitDoneRef.current = true;
      applyFit();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [controls]);

  useEffect(() => {
    if (!command) return;
    if (command.type === "fit") {
      applyFit();
    } else if (command.type === "reset" && homeRef.current) {
      const home = homeRef.current;
      camera.position.set(...home.position);
      if (controls) {
        controls.target.set(...home.target);
        controls.update();
      }
      camera.lookAt(home.target[0], home.target[1], home.target[2]);
    }
    clearCommand(command.nonce);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [command]);

  return null;
}

function ModelScene({ url }: { url: string }) {
  const gltf = useGLTF(url);
  const groupRef = useRef<THREE.Group>(null);
  return (
    <>
      <group ref={groupRef}>
        <primitive object={gltf.scene} />
      </group>
      <CameraRig groupRef={groupRef} />
    </>
  );
}

function LoadingOverlay() {
  const { active, progress } = useProgress();
  if (!active) return null;
  return (
    <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-2 bg-background/60">
      <Loader2 className="size-6 animate-spin text-muted-foreground" />
      <p className="text-sm text-muted-foreground">
        Loading model… {Math.round(progress)}%
      </p>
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
    return <div key={this.state.retryKey} className="h-full">{this.props.children}</div>;
  }
}

export function ModelViewer({ url }: { url: string }) {
  return (
    <ModelErrorBoundary>
      <div className="relative h-full w-full">
        <Canvas
          camera={{ fov: 45, position: [3, 2, 4], near: 0.01, far: 1000 }}
          dpr={[1, 2]}
          gl={{ antialias: true }}
        >
          <ambientLight intensity={0.9} />
          <directionalLight position={[5, 8, 5]} intensity={2} />
          <directionalLight position={[-6, 3, -4]} intensity={0.6} />
          <Suspense fallback={null}>
            <ModelScene url={url} />
          </Suspense>
          <gridHelper args={[20, 20, "#52525b", "#27272a"]} position={[0, 0, 0]} />
          <OrbitControls makeDefault enableDamping dampingFactor={0.1} minDistance={0.05} />
        </Canvas>
        <LoadingOverlay />
      </div>
    </ModelErrorBoundary>
  );
}
