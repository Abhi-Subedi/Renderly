"use client";

import { RotateCcw, Save, SlidersHorizontal } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

import type { CameraRecommendation } from "@/lib/api";

import type { SceneConfig } from "./scene-config";

interface SceneControlsProps {
  config: SceneConfig;
  recommendations?: CameraRecommendation[];
  onConfigChange: (config: SceneConfig) => void;
  onAngle: (azimuthDeg: number, elevationDeg: number) => void;
  onReset: () => void;
  onSave: () => void;
  saving: boolean;
  disabled: boolean;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-neutral-800 bg-neutral-950/50 p-3">
      <h3 className="border-b border-neutral-800 pb-2 text-[11px] font-semibold tracking-wider text-neutral-300 uppercase">
        {title}
      </h3>
      <div className="mt-3 space-y-3">{children}</div>
    </section>
  );
}

function SliderRow({
  label,
  display,
  min,
  max,
  step,
  value,
  disabled,
  onChange,
}: {
  label: string;
  display: string;
  min: number;
  max: number;
  step: number;
  value: number;
  disabled?: boolean;
  onChange: (value: number) => void;
}) {
  return (
    <label className="block">
      <span className="flex items-center justify-between text-xs text-muted-foreground">
        <span>{label}</span>
        <span className="font-medium text-foreground">{display}</span>
      </span>
      <input
        type="range"
        className="mt-1 w-full accent-primary"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </label>
  );
}

function ToggleRow({
  label,
  checked,
  disabled,
  onChange,
}: {
  label: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-center justify-between text-sm">
      <span>{label}</span>
      <input
        type="checkbox"
        className="size-4 accent-primary"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
    </label>
  );
}

function ColorRow({
  label,
  value,
  disabled,
  onChange,
}: {
  label: string;
  value: string;
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-sm">{label}</span>
      <span className="flex items-center gap-2">
        <input
          type="color"
          className="size-8 cursor-pointer rounded border border-border bg-transparent"
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
        />
        <Input
          className="w-24 font-mono text-xs"
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
        />
      </span>
    </div>
  );
}

const selectClass =
  "flex h-9 w-full rounded-md border border-input bg-background px-2 text-sm shadow-sm disabled:opacity-50";

export function SceneControls({
  config,
  recommendations,
  onConfigChange,
  onAngle,
  onReset,
  onSave,
  saving,
  disabled,
}: SceneControlsProps) {
  const [azimuth, setAzimuth] = useState(35);
  const [elevation, setElevation] = useState(20);

  const set = (patch: Partial<SceneConfig>) => onConfigChange({ ...config, ...patch });
  const setEuler = (index: number, value: number) => {
    const euler = [...config.orientation.euler_deg] as [number, number, number];
    euler[index] = value;
    set({ orientation: { euler_deg: euler } });
  };
  const resolutionKey = `${config.output.width}x${config.output.height}`;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-sm font-medium">
          <SlidersHorizontal className="size-4" /> Scene
        </h2>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" disabled={disabled} onClick={onReset}>
            <RotateCcw /> Reset scene
          </Button>
          <Button size="sm" disabled={disabled || saving} onClick={onSave}>
            <Save /> {saving ? "Saving…" : "Save"}
          </Button>
        </div>
      </div>

      <Section title="Camera">
        <label className="block">
          <span className="text-xs text-muted-foreground">Type</span>
          <select
            className={cn(selectClass, "mt-1")}
            value={config.camera.type}
            disabled={disabled}
            onChange={(e) =>
              set({ camera: { ...config.camera, type: e.target.value as SceneConfig["camera"]["type"] } })
            }
          >
            <option value="perspective">Perspective</option>
            <option value="orthographic">Orthographic</option>
          </select>
        </label>
        {config.camera.type === "perspective" && (
          <SliderRow
            label="Field of view"
            display={`${config.camera.fov_deg}°`}
            min={15}
            max={90}
            step={1}
            value={config.camera.fov_deg}
            disabled={disabled}
            onChange={(v) => set({ camera: { ...config.camera, fov_deg: v } })}
          />
        )}
        <SliderRow
          label="Fit margin"
          display={`${config.camera.margin.toFixed(2)}×`}
          min={1}
          max={2}
          step={0.05}
          value={config.camera.margin}
          disabled={disabled}
          onChange={(v) => set({ camera: { ...config.camera, margin: v } })}
        />
        <div>
          <p className="mb-2 text-xs text-muted-foreground">Camera angles</p>
          <div className="flex flex-wrap gap-1.5">
            {config.angles.map((angle) => (
              <Button
                key={angle.name}
                size="sm"
                variant="outline"
                disabled={disabled}
                onClick={() => {
                  setAzimuth(angle.azimuth_deg);
                  setElevation(angle.elevation_deg);
                  onAngle(angle.azimuth_deg, angle.elevation_deg);
                }}
              >
                {angle.name}
              </Button>
            ))}
          </div>
        </div>
        {recommendations && recommendations.length > 0 && (
          <div>
            <p className="mb-2 text-xs text-muted-foreground">
              Recommended for this model&apos;s proportions (camera intelligence)
            </p>
            <div className="flex flex-wrap gap-1.5">
              {recommendations.slice(0, 3).map((rec) => (
                <button
                  key={rec.name}
                  type="button"
                  title={`${rec.reason} (score ${rec.score})`}
                  className="rounded-full border border-primary/50 px-2.5 py-1 text-[11px] font-medium hover:bg-primary/10"
                  disabled={disabled}
                  onClick={() => onAngle(rec.azimuth_deg, rec.elevation_deg)}
                >
                  {rec.name} · {Math.round(rec.score * 100)}%
                </button>
              ))}
            </div>
          </div>
        )}
        <SliderRow
          label="Azimuth"
          display={`${azimuth}°`}
          min={-180}
          max={180}
          step={1}
          value={azimuth}
          disabled={disabled}
          onChange={(v) => {
            setAzimuth(v);
            onAngle(v, elevation);
          }}
        />
        <SliderRow
          label="Elevation"
          display={`${elevation}°`}
          min={-10}
          max={90}
          step={1}
          value={elevation}
          disabled={disabled}
          onChange={(v) => {
            setElevation(v);
            onAngle(azimuth, v);
          }}
        />
      </Section>

      <Section title="Orientation">
        <p className="text-xs text-muted-foreground">
          Automatic orientation is ambiguous for some models — rotate manually if yours is
          sideways or upside down.
        </p>
        <div className="flex flex-wrap gap-1.5">
          <Button
            size="sm"
            variant="outline"
            disabled={disabled}
            onClick={() => set({ orientation: { euler_deg: [0, 0, 0] } })}
          >
            As authored (Y-up)
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={disabled}
            onClick={() => set({ orientation: { euler_deg: [-90, 0, 0] } })}
          >
            Z-up → Y-up
          </Button>
        </div>
        <SliderRow label="Pitch (X)" display={`${config.orientation.euler_deg[0]}°`} min={-180} max={180} step={1} value={config.orientation.euler_deg[0]} disabled={disabled} onChange={(v) => setEuler(0, v)} />
        <SliderRow label="Yaw (Y)" display={`${config.orientation.euler_deg[1]}°`} min={-180} max={180} step={1} value={config.orientation.euler_deg[1]} disabled={disabled} onChange={(v) => setEuler(1, v)} />
        <SliderRow label="Roll (Z)" display={`${config.orientation.euler_deg[2]}°`} min={-180} max={180} step={1} value={config.orientation.euler_deg[2]} disabled={disabled} onChange={(v) => setEuler(2, v)} />
      </Section>

      <Section title="Lighting">
        <SliderRow label="Key light" display={config.lighting.key_intensity.toFixed(1)} min={0} max={5} step={0.1} value={config.lighting.key_intensity} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, key_intensity: v } })} />
        <SliderRow label="Fill light" display={config.lighting.fill_intensity.toFixed(1)} min={0} max={5} step={0.1} value={config.lighting.fill_intensity} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, fill_intensity: v } })} />
        <SliderRow label="Rim light" display={config.lighting.rim_intensity.toFixed(1)} min={0} max={5} step={0.1} value={config.lighting.rim_intensity} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, rim_intensity: v } })} />
        <SliderRow label="Environment" display={config.lighting.environment_intensity.toFixed(1)} min={0} max={3} step={0.1} value={config.lighting.environment_intensity} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, environment_intensity: v } })} />
        <ToggleRow label="Shadows" checked={config.lighting.shadows_enabled} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, shadows_enabled: v } })} />
        <ColorRow label="Key color" value={config.lighting.key_color} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, key_color: v } })} />
        <ColorRow label="Fill color" value={config.lighting.fill_color} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, fill_color: v } })} />
        <ColorRow label="Rim color" value={config.lighting.rim_color} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, rim_color: v } })} />
        <SliderRow label="Key direction azimuth" display={`${config.lighting.key_azimuth_deg}°`} min={-180} max={180} step={1} value={config.lighting.key_azimuth_deg} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, key_azimuth_deg: v } })} />
        <SliderRow label="Key direction elevation" display={`${config.lighting.key_elevation_deg}°`} min={0} max={90} step={1} value={config.lighting.key_elevation_deg} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, key_elevation_deg: v } })} />
        <SliderRow label="Shadow softness" display={config.lighting.shadow_softness.toFixed(2)} min={0} max={1} step={0.05} value={config.lighting.shadow_softness} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, shadow_softness: v } })} />
        <SliderRow label="Exposure" display={`${config.lighting.exposure.toFixed(1)} EV`} min={-2} max={2} step={0.1} value={config.lighting.exposure} disabled={disabled} onChange={(v) => set({ lighting: { ...config.lighting, exposure: v } })} />
      </Section>

      <Section title="Background & ground">
        <label className="block">
          <span className="text-xs text-muted-foreground">Background</span>
          <select
            className={cn(selectClass, "mt-1")}
            value={config.background.type}
            disabled={disabled}
            onChange={(e) =>
              set({ background: { ...config.background, type: e.target.value as SceneConfig["background"]["type"] } })
            }
          >
            <option value="solid">Solid color</option>
            <option value="gradient">Gradient</option>
            <option value="transparent">Transparent</option>
            <option value="image">AI image</option>
          </select>
        </label>
        {config.background.type === "solid" && (
          <ColorRow label="Color" value={config.background.color} disabled={disabled} onChange={(v) => set({ background: { ...config.background, color: v } })} />
        )}
        {config.background.type === "image" && (
          <p className="text-xs text-muted-foreground">
            AI backdrop applied from the AI panel above. Generate or change it there.
          </p>
        )}
        {config.background.type === "gradient" && (
          <>
            <ColorRow label="Top" value={config.background.gradient_from} disabled={disabled} onChange={(v) => set({ background: { ...config.background, gradient_from: v } })} />
            <ColorRow label="Bottom" value={config.background.gradient_to} disabled={disabled} onChange={(v) => set({ background: { ...config.background, gradient_to: v } })} />
          </>
        )}
        <ToggleRow label="Ground plane" checked={config.ground.enabled} disabled={disabled} onChange={(v) => set({ ground: { ...config.ground, enabled: v } })} />
        {config.ground.enabled && (
          <ColorRow label="Ground color" value={config.ground.color} disabled={disabled} onChange={(v) => set({ ground: { ...config.ground, color: v } })} />
        )}
      </Section>

      <Section title="Output (final render in Stage 4)">
        <label className="block">
          <span className="text-xs text-muted-foreground">Resolution</span>
          <select
            className={cn(selectClass, "mt-1")}
            value={resolutionKey}
            disabled={disabled}
            onChange={(e) => {
              const [width, height] = e.target.value.split("x").map(Number);
              set({ output: { ...config.output, width, height } });
            }}
          >
            <option value="512x512">512 × 512</option>
            <option value="1024x1024">1024 × 1024</option>
            <option value="2048x2048">2048 × 2048</option>
            <option value="1920x1080">1920 × 1080</option>
            <option value="1024x768">1024 × 768</option>
          </select>
        </label>
        <label className="block">
          <span className="text-xs text-muted-foreground">Format</span>
          <select
            className={cn(selectClass, "mt-1")}
            value={config.output.format}
            disabled={disabled}
            onChange={(e) =>
              set({ output: { ...config.output, format: e.target.value as SceneConfig["output"]["format"] } })
            }
          >
            <option value="png">PNG</option>
            <option value="jpeg">JPEG</option>
          </select>
        </label>
        <label className="block">
          <span className="text-xs text-muted-foreground">Engine</span>
          <select
            className={cn(selectClass, "mt-1")}
            value={config.quality.engine}
            disabled={disabled}
            onChange={(e) =>
              set({ quality: { ...config.quality, engine: e.target.value as SceneConfig["quality"]["engine"] } })
            }
          >
            <option value="eevee">Eevee (default)</option>
            <option value="cycles">Cycles</option>
          </select>
        </label>
        <SliderRow
          label="Samples"
          display={String(config.quality.samples)}
          min={1}
          max={config.quality.engine === "eevee" ? 256 : 4096}
          step={1}
          value={Math.min(config.quality.samples, config.quality.engine === "eevee" ? 256 : 4096)}
          disabled={disabled}
          onChange={(v) => set({ quality: { ...config.quality, samples: v } })}
        />
      </Section>
    </div>
  );
}
