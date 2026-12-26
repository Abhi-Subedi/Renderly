import { API_BASE_URL, ApiError, type ModelAsset } from "./api";

/** Mirror of the server default (MODEL_MAX_SIZE_BYTES=100 MiB). */
export const MAX_MODEL_SIZE_BYTES = 100 * 1024 * 1024;

/**
 * Client-side pre-checks only — the server re-validates everything
 * (extension, streaming size limit, real glTF content).
 * Returns a human-readable error, or null when the file looks acceptable.
 */
export function validateModelFile(file: File): string | null {
  const lower = file.name.toLowerCase();
  if (!lower.endsWith(".glb") && !lower.endsWith(".gltf")) {
    return "Unsupported file type. Please choose a .glb or .gltf file.";
  }
  if (file.size === 0) {
    return "This file is empty.";
  }
  if (file.size > MAX_MODEL_SIZE_BYTES) {
    return `File is ${formatBytes(file.size)} — the limit is ${formatBytes(MAX_MODEL_SIZE_BYTES)}.`;
  }
  return null;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KiB", "MiB", "GiB"];
  let value = bytes / 1024;
  let unit = units[0];
  for (let i = 1; i < units.length && value >= 1024; i++) {
    value /= 1024;
    unit = units[i];
  }
  return `${value >= 100 ? Math.round(value) : value.toFixed(1)} ${unit}`;
}

export interface UploadOptions {
  signal?: AbortSignal;
  onProgress?: (percent: number) => void;
}

/**
 * Upload via XMLHttpRequest (fetch has no upload-progress events).
 * Supports cancellation through AbortSignal. Resolves with the created
 * ModelAsset (status may still be "processing" — poll its GET endpoint).
 */
export function uploadModelFile(
  projectId: string,
  file: File,
  options: UploadOptions = {},
): Promise<ModelAsset> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("project_id", projectId);
    form.append("file", file);

    const onAbort = () => xhr.abort();
    options.signal?.addEventListener("abort", onAbort, { once: true });
    const cleanup = () => options.signal?.removeEventListener("abort", onAbort);

    xhr.open("POST", `${API_BASE_URL}/api/v1/models`);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        options.onProgress?.(Math.round((event.loaded / event.total) * 100));
      }
    };
    xhr.onload = () => {
      cleanup();
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        // fall through to generic error below
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(body as ModelAsset);
      } else {
        const detail =
          (body as { detail?: string } | null)?.detail ??
          `Upload failed (${xhr.status}). Is the API running?`;
        reject(new ApiError(xhr.status, detail));
      }
    };
    xhr.onerror = () => {
      cleanup();
      reject(new ApiError(0, "Upload failed — network error. Is the API running?"));
    };
    xhr.onabort = () => {
      cleanup();
      reject(new DOMException("Upload cancelled", "AbortError"));
    };
    xhr.send(form);
  });
}
