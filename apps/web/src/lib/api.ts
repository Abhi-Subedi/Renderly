import type { SceneConfig } from "@/features/scene/scene-config";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export interface Project {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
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
  const response = await fetch(`${API_BASE_URL}${path}`, init);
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

export function modelContentUrl(modelId: string): string {
  return `${API_BASE_URL}/api/v1/models/${modelId}/content`;
}
