"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Box,
  Camera,
  Download,
  Layers,
  Loader2,
  Maximize2,
  RotateCcw,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  cancelRenderJob,
  createRenderJob,
  deleteModel,
  getProject,
  getRenderJob,
  getRenderResults,
  isActiveJobStatus,
  listProjectModels,
  modelContentUrl,
  renderOutputUrl,
  saveScenePreparation,
  type ModelAsset,
} from "@/lib/api";
import { cn } from "@/lib/utils";
import { formatBytes, uploadModelFile, validateModelFile } from "@/lib/upload";
import { SceneControls } from "@/features/scene/scene-controls";
import { defaultSceneConfig, type SceneConfig } from "@/features/scene/scene-config";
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
  const [renderJobId, setRenderJobId] = useState<string | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);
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
      setSceneConfig({ ...defaultSceneConfig(), ...selected.scene_config });
    } else {
      setSceneConfig(defaultSceneConfig());
    }
    setSceneNotice(null);
    setRenderJobId(null);
    setRenderError(null);
    // Only on model switch, not on every poll refetch of the same model.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected?.id]);

  const renderJobQuery = useQuery({
    queryKey: ["render-job", renderJobId],
    queryFn: () => getRenderJob(renderJobId as string),
    enabled: renderJobId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && isActiveJobStatus(status) ? 1500 : false;
    },
  });
  const renderJob = renderJobQuery.data;
  const renderResultsQuery = useQuery({
    queryKey: ["render-results", renderJobId],
    queryFn: () => getRenderResults(renderJobId as string),
    enabled: renderJobId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && isActiveJobStatus(status) ? 1500 : false;
    },
  });
  const renderOutput = renderResultsQuery.data?.outputs[0];

  async function handleRender() {
    if (!selected || selected.status !== "ready") return;
    setRenderError(null);
    try {
      const job = await createRenderJob(selected.id, sceneConfig);
      setRenderJobId(job.id);
    } catch (error) {
      setRenderError(error instanceof Error ? error.message : "Could not start the render.");
    }
  }

  const cancelMutation = useMutation({
    mutationFn: (jobId: string) => cancelRenderJob(jobId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["render-job", renderJobId] });
      void queryClient.invalidateQueries({ queryKey: ["render-results", renderJobId] });
    },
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
          <SceneControls
            config={sceneConfig}
            onConfigChange={setSceneConfig}
            onAngle={requestAngle}
            onReset={() => {
              setSceneConfig(defaultSceneConfig());
              requestReset();
            }}
            onSave={() => void handleSaveScene()}
            saving={sceneSaving}
            disabled={selected?.status !== "ready"}
          />
          {sceneNotice && <p className="px-1 text-xs text-muted-foreground">{sceneNotice}</p>}

          <div className="rounded-xl border border-border p-4">
            <h2 className="flex items-center gap-2 text-sm font-medium">
              <Camera className="size-4" /> Final render
            </h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Renders in Blender (headless) using the scene above.{" "}
              {sceneConfig.output.width}×{sceneConfig.output.height} ·{" "}
              {sceneConfig.quality.engine} · {sceneConfig.quality.samples} samples
            </p>
            <div className="mt-3 flex gap-2">
              <Button
                size="sm"
                disabled={
                  selected?.status !== "ready" ||
                  (renderJob !== undefined && renderJob !== null && isActiveJobStatus(renderJob.status))
                }
                onClick={() => void handleRender()}
              >
                <Camera /> Render PNG
              </Button>
              {renderJob && isActiveJobStatus(renderJob.status) && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={cancelMutation.isPending}
                  onClick={() => cancelMutation.mutate(renderJob.id)}
                >
                  Cancel
                </Button>
              )}
            </div>

            {renderError && <p className="mt-2 text-xs text-red-400">{renderError}</p>}
            {renderJob && (
              <div className="mt-3 space-y-2">
                <p className="text-xs text-muted-foreground">
                  Status: <span className="font-medium text-foreground">{renderJob.status}</span>
                  {renderJob.progress_detail ? ` — ${renderJob.progress_detail}` : ""}
                  {renderJob.attempt_count > 1 ? ` (attempt ${renderJob.attempt_count})` : ""}
                  {renderJob.blender_version ? ` · Blender ${renderJob.blender_version}` : ""}
                </p>
                {renderJob.progress !== null && isActiveJobStatus(renderJob.status) && (
                  <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full bg-primary transition-all"
                      style={{ width: `${Math.round(renderJob.progress * 100)}%` }}
                    />
                  </div>
                )}
                {renderJob.status === "failed" && renderJob.error_message && (
                  <p className="text-xs text-red-400">{renderJob.error_message}</p>
                )}
                {renderOutput && (
                  <div className="space-y-2">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={renderOutputUrl(renderOutput)}
                      alt={`Rendered ${renderOutput.angle_name} view`}
                      className="w-full rounded-lg border border-border"
                    />
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-xs text-muted-foreground">
                        {renderOutput.filename} · {renderOutput.width}×{renderOutput.height} ·{" "}
                        {formatBytes(renderOutput.size_bytes)}
                      </span>
                      <Button size="sm" variant="outline" asChild>
                        <a href={renderOutputUrl(renderOutput)} download={renderOutput.filename}>
                          <Download /> PNG
                        </a>
                      </Button>
                    </div>
                  </div>
                )}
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
