import type { SceneConfig } from "@/features/scene/scene-config";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export interface Project {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  model_count: number;
  render_count: number;
  created_at: string;
  updated_at: string;
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string | null;
  created_at: string;
}

export interface ProjectHistory {
  project: Project;
  models: ModelAsset[];
  render_jobs: RenderJob[];
  render_batches: RenderBatch[];
  ai_backgrounds: AIBackground[];
  ai_proposals: { id: string; model_id: string | null; prompt: string; summary: string; created_at: string }[];
}

export interface ModelAsset {
  id: string;
  project_id: string;
  user_id: string;
  original_filename: string;
  format: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  status: "processing" | "ready" | "failed";
  mesh_count: number | null;
  primitive_count: number | null;
  material_count: number | null;
  texture_count: number | null;
  node_count: number | null;
  bounding_box_min: number[] | null;
  bounding_box_max: number[] | null;
  dimensions: number[] | null;
  error_message: string | null;
  scene_config: SceneConfig | null;
  created_at: string;
  updated_at: string;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    credentials: "include",
    ...init,
  });
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // keep generic detail
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function listProjects(): Promise<Project[]> {
  return apiFetch<Project[]>("/api/v1/projects");
}

export function createProject(name: string): Promise<Project> {
  return apiFetch<Project>("/api/v1/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
}

export function getProject(projectId: string): Promise<Project> {
  return apiFetch<Project>(`/api/v1/projects/${projectId}`);
}

export function renameProject(projectId: string, name: string): Promise<Project> {
  return apiFetch<Project>(`/api/v1/projects/${projectId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
}

export function deleteProject(projectId: string): Promise<void> {
  return apiFetch<void>(`/api/v1/projects/${projectId}`, { method: "DELETE" });
}

export function getProjectHistory(projectId: string): Promise<ProjectHistory> {
  return apiFetch<ProjectHistory>(`/api/v1/projects/${projectId}/history`);
}

export function registerUser(email: string, password: string): Promise<AuthUser> {
  return apiFetch<AuthUser>("/api/v1/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export function loginUser(email: string, password: string): Promise<AuthUser> {
  return apiFetch<AuthUser>("/api/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export function logoutUser(): Promise<void> {
  return apiFetch<void>("/api/v1/auth/logout", { method: "POST" });
}

export function getMe(): Promise<AuthUser> {
  return apiFetch<AuthUser>("/api/v1/auth/me");
}

export function forgotPassword(email: string): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/api/v1/auth/forgot-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
}

export function resetPassword(token: string, password: string): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/api/v1/auth/reset-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, password }),
  });
}

export function listProjectModels(projectId: string): Promise<ModelAsset[]> {
  return apiFetch<ModelAsset[]>(`/api/v1/projects/${projectId}/models`);
}

export function getModel(modelId: string): Promise<ModelAsset> {
  return apiFetch<ModelAsset>(`/api/v1/models/${modelId}`);
}

export function deleteModel(modelId: string): Promise<void> {
  return apiFetch<void>(`/api/v1/models/${modelId}`, { method: "DELETE" });
}

export interface PreparedScene {
  model_id: string;
  config: SceneConfig;
  center: number[];
  size: number[];
  dimensions: number[];
  bounding_box_min: number[];
  bounding_box_max: number[];
  ground_y: number;
}

/** Persist + validate a SceneConfig for a model (Stage 3 endpoint). */
export function saveScenePreparation(
  modelId: string,
  config: SceneConfig,
): Promise<PreparedScene> {
  return apiFetch<PreparedScene>(`/api/v1/models/${modelId}/scene-preparation`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
}

export interface RenderJob {
  id: string;
  model_id: string;
  user_id: string;
  status: string;
  angle_name: string;
  preset_id: string | null;
  preset_version: string | null;
  project_id: string | null;
  output_count: number;
  thumbnail_url: string | null;
  engine: string;
  width: number;
  height: number;
  progress: number | null;
  progress_detail: string | null;
  attempt_count: number;
  blender_version: string | null;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RenderOutput {
  id: string;
  job_id: string;
  angle_name: string;
  filename: string;
  format: string;
  width: number;
  height: number;
  size_bytes: number;
  sha256: string;
  download_url: string;
  created_at: string;
}

export interface RenderResults {
  job_id: string;
  status: string;
  outputs: RenderOutput[];
}

const ACTIVE_JOB_STATUSES = new Set([
  "queued",
  "validating",
  "processing",
  "rendering",
  "uploading",
]);

export function isActiveJobStatus(status: string): boolean {
  return ACTIVE_JOB_STATUSES.has(status);
}

export function createRenderJob(modelId: string, config: SceneConfig): Promise<RenderJob> {
  return apiFetch<RenderJob>("/api/v1/render-jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model_id: modelId, config }),
  });
}

export function getRenderJob(jobId: string): Promise<RenderJob> {
  return apiFetch<RenderJob>(`/api/v1/render-jobs/${jobId}`);
}

export function getRenderResults(jobId: string): Promise<RenderResults> {
  return apiFetch<RenderResults>(`/api/v1/render-jobs/${jobId}/results`);
}

export function cancelRenderJob(jobId: string): Promise<RenderJob> {
  return apiFetch<RenderJob>(`/api/v1/render-jobs/${jobId}/cancel`, { method: "POST" });
}

export function renderOutputUrl(output: RenderOutput): string {
  return `${API_BASE_URL}${output.download_url}`;
}

export interface Preset {
  id: string;
  name: string;
  description: string;
  category: string;
  version: string;
  source: string;
  thumbnail: {
    icon: string;
    background_color: string;
    gradient_from: string;
    gradient_to: string;
  };
  config: SceneConfig;
}

export interface RenderBatch {
  id: string;
  model_id: string;
  user_id: string;
  status: string;
  preset_id: string | null;
  preset_version: string | null;
  total_count: number;
  completed_count: number;
  failed_count: number;
  config: SceneConfig;
  job_ids: string[];
  created_at: string;
  updated_at: string;
  finished_at: string | null;
}

export interface RenderBatchResults {
  batch: RenderBatch;
  jobs: RenderJob[];
  outputs: RenderOutput[];
}

export function isActiveBatchStatus(status: string): boolean {
  return status === "queued" || status === "running";
}

export function listPresets(): Promise<Preset[]> {
  return apiFetch<Preset[]>("/api/v1/presets");
}

export function createRenderBatch(payload: {
  model_id: string;
  config: SceneConfig;
  preset_id?: string | null;
  angle_names: string[];
}): Promise<RenderBatch> {
  return apiFetch<RenderBatch>("/api/v1/render-batches", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function listModelBatches(modelId: string): Promise<RenderBatch[]> {
  return apiFetch<RenderBatch[]>(`/api/v1/render-batches/by-model/${modelId}`);
}

export function getRenderBatch(batchId: string): Promise<RenderBatch> {
  return apiFetch<RenderBatch>(`/api/v1/render-batches/${batchId}`);
}

export function getRenderBatchResults(batchId: string): Promise<RenderBatchResults> {
  return apiFetch<RenderBatchResults>(`/api/v1/render-batches/${batchId}/results`);
}

export function cancelRenderBatch(batchId: string): Promise<RenderBatch> {
  return apiFetch<RenderBatch>(`/api/v1/render-batches/${batchId}/cancel`, {
    method: "POST",
  });
}

export function retryFailedBatch(batchId: string): Promise<RenderBatch> {
  return apiFetch<RenderBatch>(`/api/v1/render-batches/${batchId}/retry-failed`, {
    method: "POST",
  });
}

export function deleteRenderOutput(jobId: string, outputId: string): Promise<void> {
  return apiFetch<void>(`/api/v1/render-jobs/${jobId}/outputs/${outputId}`, {
    method: "DELETE",
  });
}

export function batchZipUrl(batchId: string): string {
  return `${API_BASE_URL}/api/v1/render-batches/${batchId}/download-zip`;
}

export interface ConversationMessage {
  role: "user" | "assistant";
  content: string;
}

export interface SceneProposal {
  summary: string;
  config: SceneConfig;
  changes: { path: string; from: unknown; to: unknown }[];
  warnings: string[];
}

export interface AIBackground {
  id: string;
  user_id: string;
  model_id: string | null;
  prompt: string;
  provider: string;
  kind: string;
  status: string;
  width: number | null;
  height: number | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export function proposeScene(payload: {
  prompt: string;
  current_config: SceneConfig;
  messages: ConversationMessage[];
  model_id?: string | null;
}): Promise<SceneProposal> {
  return apiFetch<SceneProposal>("/api/v1/ai/scene-assistant", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function createAIBackground(payload: {
  model_id?: string | null;
  prompt: string;
}): Promise<AIBackground> {
  return apiFetch<AIBackground>("/api/v1/ai/backgrounds", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getAIBackground(backgroundId: string): Promise<AIBackground> {
  return apiFetch<AIBackground>(`/api/v1/ai/backgrounds/${backgroundId}`);
}

export function cancelAIBackground(backgroundId: string): Promise<AIBackground> {
  return apiFetch<AIBackground>(`/api/v1/ai/backgrounds/${backgroundId}/cancel`, {
    method: "POST",
  });
}

export function aiBackgroundUrl(backgroundId: string): string {
  return `${API_BASE_URL}/api/v1/ai/backgrounds/${backgroundId}/content`;
}

export interface BackgroundLibraryEntry {
  id: string;
  name: string;
  category: string;
  kind: string;
  description: string;
  width: number;
  height: number;
}

export interface CameraRecommendation {
  name: string;
  azimuth_deg: number;
  elevation_deg: number;
  score: number;
  reason: string;
}

export interface CameraRecommendations {
  center: number[];
  size: number[];
  shape_class: string;
  hero_angle: string;
  recommendations: CameraRecommendation[];
}

export function listBackgroundLibrary(): Promise<BackgroundLibraryEntry[]> {
  return apiFetch<BackgroundLibraryEntry[]>("/api/v1/backgrounds/library");
}

export function libraryContentUrl(entryId: string): string {
  return `${API_BASE_URL}/api/v1/backgrounds/library/${entryId}/content`;
}

export function materializeBackground(
  entryId: string,
  modelId?: string | null,
): Promise<AIBackground> {
  return apiFetch<AIBackground>(`/api/v1/backgrounds/library/${entryId}/materialize`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model_id: modelId ?? null }),
  });
}

export function listMyBackgrounds(): Promise<AIBackground[]> {
  return apiFetch<AIBackground[]>("/api/v1/backgrounds");
}

export async function uploadBackground(
  file: File,
  modelId: string | null,
  kind = "backdrop",
): Promise<AIBackground> {
  const form = new FormData();
  form.append("file", file);
  if (modelId) form.append("model_id", modelId);
  form.append("kind", kind);
  const response = await fetch(`${API_BASE_URL}/api/v1/backgrounds/upload`, {
    method: "POST",
    credentials: "include",
    body: form,
  });
  if (!response.ok) {
    let detail = `Upload failed (${response.status})`;
    try {
      detail = ((await response.json()) as { detail?: string }).detail ?? detail;
    } catch {
      // keep generic
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as AIBackground;
}

export function deleteBackground(backgroundId: string): Promise<void> {
  return apiFetch<void>(`/api/v1/backgrounds/${backgroundId}`, { method: "DELETE" });
}

export function createCustomPreset(name: string, config: SceneConfig): Promise<Preset> {
  return apiFetch<Preset>("/api/v1/presets/custom", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, config }),
  });
}

export function deleteCustomPreset(presetId: string): Promise<void> {
  return apiFetch<void>(`/api/v1/presets/custom/${presetId}`, { method: "DELETE" });
}

export function listRenderJobs(limit = 20): Promise<RenderJob[]> {
  return apiFetch<RenderJob[]>(`/api/v1/render-jobs?limit=${limit}`);
}

export function getCameraRecommendations(modelId: string): Promise<CameraRecommendations> {
  return apiFetch<CameraRecommendations>(`/api/v1/models/${modelId}/camera-recommendations`);
}

export function modelContentUrl(modelId: string): string {
  return `${API_BASE_URL}/api/v1/models/${modelId}/content`;
}
