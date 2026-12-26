"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Archive,
  Box,
  Camera,
  Download,
  Layers,
  Loader2,
  Maximize2,
  RefreshCw,
  RotateCcw,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  batchZipUrl,
  cancelRenderBatch,
  createCustomPreset,
  createRenderBatch,
  deleteCustomPreset,
  deleteModel,
  deleteRenderOutput,
  getProject,
  getCameraRecommendations,
  getProjectHistory,
  getRenderBatch,
  getRenderBatchResults,
  isActiveBatchStatus,
  listModelBatches,
  listPresets,
  listProjectModels,
  modelContentUrl,
  renderOutputUrl,
  retryFailedBatch,
  saveScenePreparation,
  type ModelAsset,
  type Preset,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { formatBytes, uploadModelFile, validateModelFile } from "@/lib/upload";
import { SceneControls } from "@/features/scene/scene-controls";
import { AIPanel } from "@/features/ai/ai-panel";
import { PresetGallery } from "@/features/presets/preset-gallery";
import {
  STANDARD_ANGLE_NAMES,
  defaultSceneConfig,
  type SceneConfig,
} from "@/features/scene/scene-config";
import { formatDimensions } from "@/features/viewer/viewer-math";
import { useViewerStore } from "@/features/viewer/viewer-store";

const ModelViewer = dynamic(
  () => import("@/features/viewer/model-viewer").then((m) => m.ModelViewer),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-full items-center justify-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="size-5 animate-spin" /> Preparing viewer…
      </div>
    ),
  },
);

const ANGLE_LABELS: Record<string, string> = {
  "three-quarter": "Three-quarter",
  front: "Front",
  back: "Back",
  left: "Left",
  right: "Right",
  top: "Top",
};

function StatusBadge({ status }: { status: ModelAsset["status"] }) {
  const styles = {
    ready: "bg-emerald-500/15 text-emerald-300",
    processing: "bg-amber-500/15 text-amber-300",
    failed: "bg-red-500/15 text-red-300",
  } as const;
  return (
    <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-medium", styles[status])}>
      {status}
    </span>
  );
}

export function WorkspaceClient({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [sceneConfig, setSceneConfig] = useState<SceneConfig>(() => defaultSceneConfig());
  const [sceneSaving, setSceneSaving] = useState(false);
  const [sceneNotice, setSceneNotice] = useState<string | null>(null);
  const [batchId, setBatchId] = useState<string | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);
  const [selectedAngles, setSelectedAngles] = useState<string[]>([...STANDARD_ANGLE_NAMES]);
  const [appliedPreset, setAppliedPreset] = useState<{
    id: string;
    name: string;
    version: string;
    customized: boolean;
  } | null>(null);
  const appliedSnapshotRef = useRef<string>("");

  const presetsQuery = useQuery({ queryKey: ["presets"], queryFn: listPresets });
  const saveCustomMutation = useMutation({
    mutationFn: (presetName: string) => createCustomPreset(presetName, sceneConfig),
    onSuccess: () => {
      setSceneNotice("Preset saved to your library.");
      void queryClient.invalidateQueries({ queryKey: ["presets"] });
    },
  });
  const deleteCustomMutation = useMutation({
    mutationFn: (presetId: string) => deleteCustomPreset(presetId),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["presets"] }),
  });
  const requestFit = useViewerStore((s) => s.requestFit);
  const requestAngle = useViewerStore((s) => s.requestAngle);
  const requestReset = useViewerStore((s) => s.requestReset);

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => getProject(projectId),
  });
  const modelsQuery = useQuery({
    queryKey: ["models", projectId],
    queryFn: () => listProjectModels(projectId),
    refetchInterval: (query) =>
      query.state.data?.some((m) => m.status === "processing") ? 2000 : false,
  });
  const models = modelsQuery.data ?? [];
  const selected = models.find((m) => m.id === selectedId) ?? models[0];

  useEffect(() => () => abortRef.current?.abort(), []);

  // Restore the selected model's saved scene config (or defaults) on switch.
  useEffect(() => {
    if (selected?.scene_config && selected.scene_config.version === 1) {
      const d = defaultSceneConfig();
      const s = selected.scene_config;
      setSceneConfig({
        ...d,
        ...s,
        camera: { ...d.camera, ...(s.camera ?? {}) },
        lighting: { ...d.lighting, ...(s.lighting ?? {}) },
        background: { ...d.background, ...(s.background ?? {}) },
        ground: { ...d.ground, ...(s.ground ?? {}) },
        environment: { ...d.environment, ...(s.environment ?? {}) },
        orientation: { ...d.orientation, ...(s.orientation ?? {}) },
        output: { ...d.output, ...(s.output ?? {}) },
        quality: { ...d.quality, ...(s.quality ?? {}) },
        angles: s.angles?.length ? s.angles : d.angles,
      });
    } else {
      setSceneConfig(defaultSceneConfig());
    }
    setSceneNotice(null);
    setBatchId(null);
    setRenderError(null);
    setAppliedPreset(null);
    appliedSnapshotRef.current = "";
    setSelectedAngles([...STANDARD_ANGLE_NAMES]);
    // Only on model switch, not on every poll refetch of the same model.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected?.id]);

  const batchQuery = useQuery({
    queryKey: ["render-batch", batchId],
    queryFn: () => getRenderBatch(batchId as string),
    enabled: batchId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && isActiveBatchStatus(status) ? 1500 : false;
    },
  });
  const batch = batchQuery.data;
  const latestBatchQuery = useQuery({
    queryKey: ["latest-batch", selected?.id],
    queryFn: () => listModelBatches(selected?.id as string),
    enabled: selected?.status === "ready",
  });
  useEffect(() => {
    const latest = latestBatchQuery.data?.[0];
    if (latest && batchId === null) setBatchId(latest.id);
  }, [latestBatchQuery.data, batchId]);
  const batchActive = batch !== undefined && batch !== null && isActiveBatchStatus(batch.status);
  const batchResultsQuery = useQuery({
    queryKey: ["render-batch-results", batchId],
    queryFn: () => getRenderBatchResults(batchId as string),
    enabled: batchId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.batch.status;
      return status && isActiveBatchStatus(status) ? 1500 : false;
    },
  });
  const batchResults = batchResultsQuery.data;
  const cameraRecsQuery = useQuery({
    queryKey: ["camera-recs", selected?.id],
    queryFn: () => getCameraRecommendations(selected?.id as string),
    enabled: selected?.status === "ready",
  });
  const historyQuery = useQuery({
    queryKey: ["project-history", projectId],
    queryFn: () => getProjectHistory(projectId),
  });
  const history = historyQuery.data;

  function handleConfigChange(next: SceneConfig) {
    setSceneConfig(next);
    if (appliedPreset && JSON.stringify(next) !== appliedSnapshotRef.current) {
      setAppliedPreset((p) => (p ? { ...p, customized: true } : p));
    }
  }

  function handleApplyPreset(preset: Preset) {
    const config = JSON.parse(JSON.stringify(preset.config)) as SceneConfig;
    setSceneConfig(config);
    appliedSnapshotRef.current = JSON.stringify(config);
    setAppliedPreset({ id: preset.id, name: preset.name, version: preset.version, customized: false });
    setSceneNotice(`${preset.name} preset applied — customize freely, then render.`);
  }

  function handleResetScene() {
    setSceneConfig(defaultSceneConfig());
    setAppliedPreset(null);
    appliedSnapshotRef.current = "";
    setSelectedAngles([...STANDARD_ANGLE_NAMES]);
    requestReset();
  }

  async function handleRenderBatch() {
    if (!selected || selected.status !== "ready" || selectedAngles.length === 0) return;
    setRenderError(null);
    try {
      const created = await createRenderBatch({
        model_id: selected.id,
        config: sceneConfig,
        preset_id: appliedPreset?.id ?? null,
        angle_names: selectedAngles,
      });
      setBatchId(created.id);
    } catch (error) {
      setRenderError(error instanceof Error ? error.message : "Could not start the render.");
    }
  }

  async function handleRegenerate(angleName: string) {
    if (!selected || !batchResults) return;
    setRenderError(null);
    try {
      const created = await createRenderBatch({
        model_id: selected.id,
        config: batchResults.batch.config,
        preset_id: batchResults.batch.preset_id,
        angle_names: [angleName],
      });
      setBatchId(created.id);
    } catch (error) {
      setRenderError(error instanceof Error ? error.message : "Could not regenerate this view.");
    }
  }

  const invalidateBatch = () => {
    void queryClient.invalidateQueries({ queryKey: ["render-batch", batchId] });
    void queryClient.invalidateQueries({ queryKey: ["render-batch-results", batchId] });
  };

  const cancelMutation = useMutation({
    mutationFn: (id: string) => cancelRenderBatch(id),
    onSuccess: invalidateBatch,
  });
  const retryMutation = useMutation({
    mutationFn: (id: string) => retryFailedBatch(id),
    onSuccess: invalidateBatch,
  });
  const deleteOutputMutation = useMutation({
    mutationFn: ({ jobId, outputId }: { jobId: string; outputId: string }) =>
      deleteRenderOutput(jobId, outputId),
    onSuccess: invalidateBatch,
  });

  async function handleSaveScene() {
    if (!selected || selected.status !== "ready") return;
    setSceneSaving(true);
    setSceneNotice(null);
    try {
      await saveScenePreparation(selected.id, sceneConfig);
      setSceneNotice("Scene saved for this model.");
      void queryClient.invalidateQueries({ queryKey: ["models", projectId] });
    } catch (error) {
      setSceneNotice(error instanceof Error ? `Save failed: ${error.message}` : "Save failed.");
    } finally {
      setSceneSaving(false);
    }
  }

  const deleteMutation = useMutation({
    mutationFn: (modelId: string) => deleteModel(modelId),
    onSuccess: (_data, modelId) => {
      if (selectedId === modelId) setSelectedId(null);
      void queryClient.invalidateQueries({ queryKey: ["models", projectId] });
    },
  });

  async function handleFile(file: File) {
    setUploadError(null);
    setUploadNotice(null);
    const validationError = validateModelFile(file);
    if (validationError) {
      setUploadError(validationError);
      return;
    }
    const controller = new AbortController();
    abortRef.current = controller;
    setUploadProgress(0);
    try {
      const created = await uploadModelFile(projectId, file, {
        signal: controller.signal,
        onProgress: setUploadProgress,
      });
      setSelectedId(created.id);
      setUploadNotice(
        created.status === "ready"
          ? `${created.original_filename} uploaded and processed.`
          : `${created.original_filename} uploaded — processing on the server…`,
      );
      void queryClient.invalidateQueries({ queryKey: ["models", projectId] });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        setUploadNotice("Upload cancelled.");
      } else {
        setUploadError(error instanceof Error ? error.message : "Upload failed.");
      }
    } finally {
      abortRef.current = null;
      setUploadProgress(null);
    }
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) void handleFile(file);
  };

  return (
    <div className="flex min-h-screen flex-col">
      <div className="border-b border-border px-6 py-4">
        <h1 className="truncate text-lg font-semibold tracking-tight">
          {projectQuery.data?.name ?? "Workspace"}
        </h1>
        <p className="truncate font-mono text-xs text-muted-foreground">{projectId}</p>
        {projectQuery.isError && (
          <p className="mt-1 text-xs text-red-400">
            Could not load this project — it may not exist for the stub user.
          </p>
        )}
      </div>

      <div className="grid flex-1 grid-cols-1 gap-4 p-4 lg:grid-cols-[280px_minmax(0,1fr)_300px]">
        {/* Left: upload + model navigation */}
        <section aria-label="Models" className="flex flex-col gap-4">
          <div
            role="button"
            tabIndex={0}
            aria-label="Upload a GLB or GLTF model"
            className={cn(
              "rounded-xl border border-dashed p-4 text-center transition-colors",
              dragOver ? "border-primary bg-primary/10" : "border-border",
            )}
            onClick={() => fileInputRef.current?.click()}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
            }}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
          >
            <Upload className="mx-auto size-6 text-muted-foreground" />
            <p className="mt-2 text-sm font-medium">Drop a GLB / GLTF model here</p>
            <p className="text-xs text-muted-foreground">or click to browse · max 100 MiB</p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".glb,.gltf,model/gltf-binary,model/gltf+json"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void handleFile(file);
                e.target.value = "";
              }}
            />
          </div>

          {uploadProgress !== null && (
            <div className="space-y-2 rounded-lg border border-border p-3">
              <div className="flex items-center justify-between text-xs">
                <span>Uploading… {uploadProgress}%</span>
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-red-300 hover:text-red-200"
                  onClick={() => abortRef.current?.abort()}
                >
                  <X className="size-3.5" /> Cancel
                </button>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full bg-primary transition-all"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            </div>
          )}
          {uploadError && <p className="text-xs text-red-400">{uploadError}</p>}
          {uploadNotice && <p className="text-xs text-emerald-300">{uploadNotice}</p>}

          <div className="rounded-xl border border-border p-3">
            <h2 className="flex items-center gap-2 px-1 text-sm font-medium">
              <Layers className="size-4" /> Models
              <span className="text-xs text-muted-foreground">({models.length})</span>
            </h2>
            {modelsQuery.isLoading ? (
              <p className="flex items-center gap-2 px-1 py-4 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" /> Loading models…
              </p>
            ) : modelsQuery.isError ? (
              <p className="px-1 py-4 text-sm text-red-400">
                Could not load models. Is the API running on port 8000?
              </p>
            ) : models.length === 0 ? (
              <p className="px-1 py-4 text-sm text-muted-foreground">
                No models yet — upload your first GLB or GLTF above.
              </p>
            ) : (
              <ul className="mt-2 space-y-1">
                {models.map((model) => (
                  <li key={model.id} className="group flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => setSelectedId(model.id)}
                      className={cn(
                        "min-w-0 flex-1 rounded-md px-2 py-2 text-left",
                        selected?.id === model.id
                          ? "bg-primary text-primary-foreground"
                          : "hover:bg-muted",
                      )}
                    >
                      <span className="flex items-center justify-between gap-2">
                        <span className="truncate text-sm font-medium">
                          {model.original_filename}
                        </span>
                        <StatusBadge status={model.status} />
                      </span>
                      <span
                        className={cn(
                          "text-xs",
                          selected?.id === model.id ? "text-primary-foreground/70" : "text-muted-foreground",
                        )}
                      >
                        {model.format.toUpperCase()} · {formatBytes(model.size_bytes)}
                      </span>
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete ${model.original_filename}`}
                      className="rounded-md p-2 text-muted-foreground hover:bg-muted hover:text-red-300"
                      onClick={() => {
                        if (window.confirm(`Delete ${model.original_filename}?`)) {
                          deleteMutation.mutate(model.id);
                        }
                      }}
                    >
                      <Trash2 className="size-4" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        {/* Center: viewport */}
        <section
          aria-label="3D viewport"
          className="relative flex min-h-[420px] flex-col overflow-hidden rounded-xl border border-border bg-gradient-to-b from-muted/30 to-transparent lg:min-h-0"
        >
          <div className="absolute top-3 right-3 z-10 flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={selected?.status !== "ready"}
              onClick={requestFit}
            >
              <Maximize2 /> Fit
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={selected?.status !== "ready"}
              onClick={requestReset}
            >
              <RotateCcw /> Reset camera
            </Button>
          </div>

          <div className="min-h-0 flex-1">
            {!selected ? (
              <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
                <Box className="size-12 text-muted-foreground" strokeWidth={1.25} />
                <p className="text-sm font-medium">No model selected</p>
                <p className="max-w-xs text-sm text-muted-foreground">
                  Upload a GLB or GLTF model to view it here with orbit, zoom, and pan controls.
                </p>
              </div>
            ) : selected.status === "processing" ? (
              <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
                <Loader2 className="size-8 animate-spin text-muted-foreground" />
                <p className="text-sm font-medium">Processing model…</p>
                <p className="max-w-xs text-sm text-muted-foreground">
                  The server is extracting dimensions and mesh metadata.
                </p>
              </div>
            ) : selected.status === "failed" ? (
              <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
                <AlertTriangle className="size-8 text-red-400" />
                <p className="text-sm font-medium">Processing failed</p>
                <p className="max-w-sm text-sm text-red-300">{selected.error_message}</p>
              </div>
            ) : (
              <ModelViewer
                key={selected.id}
                url={modelContentUrl(selected.id)}
                config={sceneConfig}
              />
            )}
          </div>
        </section>

        {/* Right: scene controls (Stage 3) + processed details */}
        <section aria-label="Scene controls and model details" className="flex flex-col gap-4">
          <AIPanel
            modelId={selected?.id ?? null}
            config={sceneConfig}
            disabled={selected?.status !== "ready"}
            onApplyConfig={handleConfigChange}
          />
          <PresetGallery
            presets={presetsQuery.data ?? []}
            loading={presetsQuery.isLoading}
            error={presetsQuery.isError}
            appliedPresetId={appliedPreset?.id ?? null}
            customized={appliedPreset?.customized ?? false}
            disabled={selected?.status !== "ready"}
            onApply={handleApplyPreset}
            onReset={handleResetScene}
            onSaveCustom={(presetName) => saveCustomMutation.mutate(presetName)}
            onDeleteCustom={(presetId) => deleteCustomMutation.mutate(presetId)}
            savingCustom={saveCustomMutation.isPending}
          />
          <SceneControls
            config={sceneConfig}
            recommendations={cameraRecsQuery.data?.recommendations}
            onConfigChange={handleConfigChange}
            onAngle={requestAngle}
            onReset={handleResetScene}
            onSave={() => void handleSaveScene()}
            saving={sceneSaving}
            disabled={selected?.status !== "ready"}
          />
          {sceneNotice && <p className="px-1 text-xs text-muted-foreground">{sceneNotice}</p>}

          <div className="rounded-xl border border-border p-4">
            <h2 className="flex items-center gap-2 text-sm font-medium">
              <Camera className="size-4" /> Render batch
            </h2>
            <p className="mt-1 text-xs text-muted-foreground">
              One Blender batch for all selected angles — same preset, lighting, and
              background; only the camera moves. {sceneConfig.output.width}×
              {sceneConfig.output.height} · {sceneConfig.quality.engine} ·{" "}
              {sceneConfig.quality.samples} samples
              {appliedPreset
                ? ` · Preset: ${appliedPreset.name} v${appliedPreset.version}${appliedPreset.customized ? " (customized)" : ""}`
                : " · No preset (custom scene)"}
            </p>
            <div className="mt-3 grid grid-cols-2 gap-1.5">
              {STANDARD_ANGLE_NAMES.map((name) => (
                <label key={name} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    className="size-4 accent-primary"
                    checked={selectedAngles.includes(name)}
                    disabled={selected?.status !== "ready" || batchActive}
                    onChange={(e) =>
                      setSelectedAngles((prev) =>
                        e.target.checked
                          ? [...prev, name]
                          : prev.filter((a) => a !== name),
                      )
                    }
                  />
                  {ANGLE_LABELS[name] ?? name}
                </label>
              ))}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                size="sm"
                disabled={
                  selected?.status !== "ready" || batchActive || selectedAngles.length === 0
                }
                onClick={() => void handleRenderBatch()}
              >
                <Camera /> Render {selectedAngles.length} angle
                {selectedAngles.length === 1 ? "" : "s"}
              </Button>
              {batch && batchActive && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={cancelMutation.isPending}
                  onClick={() => cancelMutation.mutate(batch.id)}
                >
                  Cancel batch
                </Button>
              )}
              {batch && !batchActive && batch.failed_count > 0 && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={retryMutation.isPending}
                  onClick={() => retryMutation.mutate(batch.id)}
                >
                  Retry failed ({batch.failed_count})
                </Button>
              )}
            </div>

            {renderError && <p className="mt-2 text-xs text-red-400">{renderError}</p>}
            {batch && (
              <div className="mt-3 space-y-2">
                <p className="text-xs text-muted-foreground">
                  Status: <span className="font-medium text-foreground">{batch.status}</span> ·{" "}
                  {batch.completed_count}/{batch.total_count} completed
                  {batch.failed_count > 0 ? ` · ${batch.failed_count} failed` : ""}
                </p>
                {batch.total_count > 0 && (
                  <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full bg-primary transition-all"
                      style={{
                        width: `${Math.round(
                          ((batch.completed_count + batch.failed_count) / batch.total_count) * 100,
                        )}%`,
                      }}
                    />
                  </div>
                )}
                {batchResults && batchResults.jobs.length > 0 && (
                  <ul className="space-y-1 text-xs text-muted-foreground">
                    {batchResults.jobs.map((job) => (
                      <li key={job.id} className="flex items-center justify-between gap-2">
                        <span>{ANGLE_LABELS[job.angle_name] ?? job.angle_name}</span>
                        <span>
                          {job.status}
                          {job.blender_version ? ` · Blender ${job.blender_version}` : ""}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
                {batchResults?.jobs
                  .filter((j) => j.status === "failed" && j.error_message)
                  .map((j) => (
                    <p key={j.id} className="text-xs text-red-400">
                      {ANGLE_LABELS[j.angle_name] ?? j.angle_name}: {j.error_message}
                    </p>
                  ))}
              </div>
            )}
          </div>
          <div className="rounded-xl border border-border p-4">
            <h2 className="text-sm font-medium">Model details</h2>
            {selected ? (
              <dl className="mt-3 space-y-2 text-sm">
                {[
                  ["File", selected.original_filename],
                  ["Format", selected.format.toUpperCase()],
                  ["Size", formatBytes(selected.size_bytes)],
                  ["Dimensions", formatDimensions(selected.dimensions)],
                  ["Meshes", selected.mesh_count ?? "—"],
                  ["Primitives", selected.primitive_count ?? "—"],
                  ["Materials", selected.material_count ?? "—"],
                  ["Textures", selected.texture_count ?? "—"],
                  ["Nodes", selected.node_count ?? "—"],
                ].map(([label, value]) => (
                  <div key={label} className="flex items-center justify-between gap-3">
                    <dt className="text-muted-foreground">{label}</dt>
                    <dd className="truncate font-medium">{value}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="mt-2 text-sm text-muted-foreground">
                Select or upload a model to see its processed metadata.
              </p>
            )}
          </div>
        </section>
      </div>

      {/* Results gallery (Stage 5) */}
      {batch && batchResults && batchResults.outputs.length > 0 && (
        <section aria-label="Render results" className="border-t border-border px-4 py-4">
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <h2 className="text-sm font-medium">Results</h2>
            <span className="text-xs text-muted-foreground">
              {batch.status} · {batch.completed_count}/{batch.total_count} renders
              {batch.preset_id
                ? ` · ${batch.preset_id} v${batch.preset_version ?? ""}`
                : " · custom scene"}
            </span>
            <span className="ml-auto flex gap-2">
              <Button size="sm" variant="outline" asChild>
                <a href={batchZipUrl(batch.id)} download>
                  <Archive /> Download ZIP
                </a>
              </Button>
              {batch.failed_count > 0 && !batchActive && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={retryMutation.isPending}
                  onClick={() => retryMutation.mutate(batch.id)}
                >
                  <RefreshCw /> Retry failed
                </Button>
              )}
            </span>
          </div>
          <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            {batchResults.outputs.map((output) => (
              <li key={output.id} className="overflow-hidden rounded-xl border border-border">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={renderOutputUrl(output)}
                  alt={`Rendered ${output.angle_name} view`}
                  className="aspect-square w-full object-cover"
                />
                <div className="space-y-1 p-2">
                  <p className="flex items-center justify-between text-xs font-medium">
                    <span>{ANGLE_LABELS[output.angle_name] ?? output.angle_name}</span>
                    <span className="text-muted-foreground">
                      {output.width}×{output.height}
                    </span>
                  </p>
                  <p className="truncate text-[11px] text-muted-foreground">
                    {formatBytes(output.size_bytes)}
                  </p>
                  <div className="flex items-center gap-1 pt-1">
                    <Button size="sm" variant="outline" className="flex-1" asChild>
                      <a href={renderOutputUrl(output)} download={output.filename}>
                        <Download /> PNG
                      </a>
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`Regenerate ${output.angle_name} view`}
                      title="Regenerate this angle"
                      onClick={() => void handleRegenerate(output.angle_name)}
                    >
                      <RefreshCw />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label={`Delete ${output.filename}`}
                      title="Delete this render"
                      disabled={deleteOutputMutation.isPending}
                      onClick={() => {
                        if (window.confirm(`Delete ${output.filename}?`)) {
                          deleteOutputMutation.mutate({
                            jobId: output.job_id,
                            outputId: output.id,
                          });
                        }
                      }}
                    >
                      <Trash2 className="text-red-300" />
                    </Button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Project history (Stage 7) */}
      {history && (
        <section aria-label="Project history" className="border-t border-border px-4 py-4">
          <h2 className="text-sm font-medium">Project history</h2>
          <div className="mt-3 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <div>
              <h3 className="text-xs font-medium text-muted-foreground">Render jobs ({history.render_jobs.length})</h3>
              {history.render_jobs.length === 0 ? (
                <p className="mt-1 text-xs text-muted-foreground">No renders yet.</p>
              ) : (
                <ul className="mt-1 space-y-1 text-xs text-muted-foreground">
                  {history.render_jobs.slice(0, 8).map((job) => (
                    <li key={job.id} className="truncate">
                      {ANGLE_LABELS[job.angle_name] ?? job.angle_name} · {job.status} ·{" "}
                      {new Date(job.created_at).toLocaleDateString()}
                      {job.preset_id ? ` · ${job.preset_id}` : ""}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h3 className="text-xs font-medium text-muted-foreground">Batches ({history.render_batches.length})</h3>
              {history.render_batches.length === 0 ? (
                <p className="mt-1 text-xs text-muted-foreground">No batches yet.</p>
              ) : (
                <ul className="mt-1 space-y-1 text-xs text-muted-foreground">
                  {history.render_batches.slice(0, 8).map((b) => (
                    <li key={b.id} className="truncate">
                      {b.preset_id ? `${b.preset_id} v${b.preset_version ?? ""}` : "Custom"} ·{" "}
                      {b.status} ({b.completed_count}/{b.total_count}) ·{" "}
                      {new Date(b.created_at).toLocaleDateString()}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h3 className="text-xs font-medium text-muted-foreground">AI backgrounds ({history.ai_backgrounds.length})</h3>
              {history.ai_backgrounds.length === 0 ? (
                <p className="mt-1 text-xs text-muted-foreground">None generated yet.</p>
              ) : (
                <ul className="mt-1 space-y-1 text-xs text-muted-foreground">
                  {history.ai_backgrounds.slice(0, 8).map((bg) => (
                    <li key={bg.id} className="truncate">
                      {bg.status} · {bg.prompt} · {new Date(bg.created_at).toLocaleDateString()}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h3 className="text-xs font-medium text-muted-foreground">AI proposals ({history.ai_proposals.length})</h3>
              {history.ai_proposals.length === 0 ? (
                <p className="mt-1 text-xs text-muted-foreground">No AI proposals yet.</p>
              ) : (
                <ul className="mt-1 space-y-1 text-xs text-muted-foreground">
                  {history.ai_proposals.slice(0, 8).map((p) => (
                    <li key={p.id} className="truncate" title={p.prompt}>
                      “{p.prompt}” · {new Date(p.created_at).toLocaleDateString()}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </section>
      )}

      {/* Bottom status bar */}
      <footer className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-border px-4 py-2.5 text-xs text-muted-foreground">
        {selected ? (
          <>
            <span className="flex items-center gap-2">
              <span
                className={cn(
                  "size-2 rounded-full",
                  selected.status === "ready" && "bg-emerald-500",
                  selected.status === "processing" && "bg-amber-500",
                  selected.status === "failed" && "bg-red-500",
                )}
              />
              {selected.status}
            </span>
            <span className="truncate">{selected.original_filename}</span>
            <span>Dimensions: {formatDimensions(selected.dimensions)}</span>
            <span>Meshes: {selected.mesh_count ?? "—"}</span>
            <span>Materials: {selected.material_count ?? "—"}</span>
            <span>{formatBytes(selected.size_bytes)}</span>
          </>
        ) : (
          <span>No model selected</span>
        )}
        <span className="ml-auto hidden sm:inline">
          Drag to orbit · scroll to zoom · right-drag to pan
        </span>
      </footer>
    </div>
  );
}
