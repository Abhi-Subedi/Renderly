# Renderly Architecture

Stage 1 foundation. Decisions live in `docs/adr/`; this document is the map.

## Product workflow

```text
UPLOAD 3D MODEL → AUTOMATIC PREPARATION → SELECT PRESET → GENERATE IMAGES → DOWNLOAD
(GLB/GLTF)        (Stage 3)               (Stage 5)        (Stages 4–5)      (Stage 2+)
```

## System overview

```text
Browser ── Next.js (apps/web)
             │  server components probe http://api:8000/api/v1/health/live
             ▼
          FastAPI (apps/api) ── PostgreSQL 16 (users, projects, jobs…)
             │                   Redis 7 ( Celery broker )
             ├─► S3-compatible storage (Stage 2+; local backend TBD — see ADR-0004)
             └─► Celery workers (regular Python 3.12)
                    └─► Blender subprocess, headless, JSON contract (Stage 4+)
```

## Frontend (`apps/web`)

- Next.js App Router + strict TypeScript + Tailwind CSS + shadcn/ui + Lucide.
- Routes:
  - `/` — light marketing landing page.
  - `/dashboard` — create/list projects (real API via TanStack Query).
  - `/workspace/[projectId]` — workspace: drag-and-drop GLB/GLTF upload
    (progress + cancel), model list, Three.js viewport (orbit/zoom/pan,
    fit, camera reset), Stage 3 scene controls (camera/angles/orientation/
    lighting/background/ground/shadows/output — live preview), status bar.
  - `/settings` — read-only stub-user profile (real auth in Stage 7).
- `(app)/layout.tsx` is the dark shell: sidebar nav + a **real** server-side
  API health probe. TanStack Query handles server state; Zustand holds
  one-shot viewer camera commands.

## Backend (`apps/api`)

Modular monolith, API versioned under `/api/v1`:

| Module | Responsibility |
|---|---|
| `app/core/config.py` | `pydantic-settings`; every secret/setting from env |
| `app/db/` | Declarative base, UUID/timestamp mixins, async session factory |
| `app/models/` | `User`, `Project`, `ModelAsset` (owner via `user_id` FK, cascade delete) |
| `app/api/v1/` | Health, projects, models routers |
| `app/worker.py`, `app/tasks.py` | Celery app (regular Python); `process_model` metadata task |
| `app/storage.py` | Storage abstraction: local filesystem now, S3-compatible via `STORAGE_BACKEND=s3` |
| `app/services/model_processing.py` | glTF/GLB content validation + bbox/dimension/count extraction (pure stdlib) |

Model endpoints: `POST /models` (multipart upload, streamed with size
limit + SHA-256, content-validated, then processed asynchronously),
`GET /models/{id}`, `GET /models/{id}/content`, `DELETE /models/{id}`,
`GET /projects/{id}/models`. Projects: `POST/GET /projects`,
`GET /projects/{id}`. All access is scoped to the stub user until
Stage 7 auth; other users' resources return 404.

Stage 3 scene preparation: one versioned `SceneConfig` (Pydantic in
`app/schemas/scene.py`, mirrored in `scene-config.ts`) drives preview now
and Blender renders from Stage 4. `GET /models/{id}/scene` returns the
prepared scene for the saved/default config; `POST
/models/{id}/scene-preparation` validates, computes (rotated bounds,
ground height, perspective/orthographic fit distance, per-angle camera
positions), and persists config + prepared scene on the asset.
Endpoints: `app/services/scene_preparation.py` (backend) and
`viewer-math.ts` (frontend) implement the same framing/rotation math.

Stage 4 rendering: `POST /render-jobs` (optional `Idempotency-Key` header
replays the existing job), `GET /render-jobs/{id}`,
`GET /render-jobs/{id}/results`, `GET .../outputs/{oid}/content`,
`POST /render-jobs/{id}/cancel`. Job states:
`queued → validating → processing → rendering → uploading → completed |
partially_completed | failed | cancelled`, with measurable progress parsed
from Blender stdout. The dedicated `blender-worker` service (own image,
Blender 4.5.18 pinned + checksum-verified, Mesa for headless Eevee,
memory/PID limits, concurrency 1) consumes the `rendering` queue; its
Celery task launches Blender as a subprocess with a scrubbed environment
(no app secrets) and a JSON contract (`workers/blender/render.py` →
PNG + manifest.json). Transient failures (crashes/OOM/storage) retry up
to `RENDER_MAX_ATTEMPTS` (default 2 total attempts); validation failures
do not. Jobs are claimed atomically so duplicate deliveries no-op.
Output is capped backend-side (`RENDER_MAX_PIXELS`, default 4096²;
Eevee ≤512 / Cycles ≤1024 samples).

Stage 5 presets & batches: six versioned presets (Studio, Luxury,
Minimal, Cinematic, Ecommerce, Lifestyle) live in
`app/services/presets.py` as complete validated SceneConfigs, served at
`GET /presets` (thumbnails are gradient/icon metadata rendered by the
UI). `POST /render-batches` creates one parent `RenderBatch` plus one
child job per selected standard angle (front/back/left/right/top/
three-quarter), all sharing the identical config snapshot (preset
version recorded on the batch). Children track independently:
`GET /render-batches/{id}` + `/results` (jobs + outputs),
`POST /{id}/cancel`, `POST /{id}/retry-failed` (resets + re-enqueues
failed children), `GET /{id}/download-zip` (PNGs + manifest.json), and
`DELETE /render-jobs/{job}/outputs/{oid}`. Batch status is recomputed
from children (`completed` | `partially_completed` | `failed` |
`cancelled` | `running` | `queued`). Regeneration = a new single-angle
batch with the original batch config.

Stage 6 AI: `POST /ai/scene-assistant` sends prompt + current config +
conversation history to a backend-only LLM provider (OpenAI-compatible,
or deterministic `fake` for local dev); output is a partial SceneConfig
that is normalized/clamped and validated before the UI shows a diff for
approval — the model never generates code or geometry. `POST
/ai/backgrounds` (Celery `preparation` queue) generates a backdrop image
stored via the storage abstraction; applying it sets
`background.type="image"` + `image_id`. Renders composite that image on
an unlit camera-facing backdrop plane behind the real model (geometry,
materials, and shadows stay Blender-rendered; shadow/perspective match
is best-effort and documented in the UI). Provider credentials live in
backend env (`OPENAI_API_KEY`, `AI_PROVIDER`); with no provider
configured the endpoints return 503. The deterministic `fake` provider
is a local-dev/test stand-in, not a real model.

Stage 7 projects/auth/history: projects support rename/delete (explicit
child cleanup + storage removal) and `GET /projects/{id}/history`
(models, jobs, batches, AI backgrounds, AI proposals — persisted in
Postgres with files only in object storage). Authentication is
email/password (Argon2id) with server-side sessions (random token,
SHA-256 hash stored, httpOnly cookie), login throttling/lockout, and
single-use hashed password-reset tokens delivered via a console/SMTP
email provider. Every project/model/job/batch/background operation
checks ownership against the session user (404 on mismatch). The legacy
stub user survives only behind `ALLOW_STUB_USER` (default off; tests
override the dependency). AI proposals are persisted per model.

Health endpoints (no URLs/secrets in payloads):

- `GET /api/v1/health` — aggregate `{status, app, checks{database, redis}}`; 200 / 503.
- `GET /api/v1/health/live` — process liveness only.
- `GET /api/v1/health/ready` — dependency readiness; 200 / 503.

## Data model

```text
users ──< projects        (user_id FK, ON DELETE CASCADE)
  id UUID PK, email unique, display_name, is_active, created_at, updated_at
projects ──< model_assets (project_id FK CASCADE; user_id FK CASCADE)
  id UUID PK, user_id FK, name, description?, created_at, updated_at
model_assets
  id UUID PK, project_id, user_id, original_filename, format (glb|gltf),
  content_type, size_bytes, sha256, storage_key, status
  (processing|ready|failed), mesh/primitive/material/texture/node counts,
  bounding_box_min/max, dimensions, error_message?, scene_config?,
  prepared_scene?, timestamps
render_jobs ──< render_outputs
  jobs: id, model_id, user_id, status (9-state machine above), config
  (JSON snapshot), angle_name, engine, width/height, progress?,
  attempt_count, idempotency_key (unique per user), blender_version?,
  error_message?, started/finished timestamps
  outputs: id, job_id, user_id, angle_name, filename, format, size_bytes,
  sha256, storage_key, timestamps
```

Uploads stream to a temp file (size-capped, hashed), are content-validated
(parser checks magic/JSON, rejects external GLTF resources and mesh-less
files), stored via the storage abstraction, and processed by the Celery
`preparation` queue into the metadata fields above. The viewer loads the
actual stored bytes from `GET /models/{id}/content`.

Future stages add assets, scene configs/presets, render jobs, and outputs —
each with `user_id` ownership from its first migration (ADR-0003).

## Async rendering design (Stages 3–5, designed now, built later)

API creates a render job (state machine `queued → preparing → rendering →
uploading → succeeded | failed | cancelled`) → Celery queues
(`preparation`, `rendering`) → worker launches Blender as an isolated
headless subprocess with a JSON config → Blender returns PNGs + JSON
manifest → outputs stored in S3, served via presigned URLs. Blender code
never imports application packages (ADR-0002). Default engine: Eevee.

## Infrastructure

Root `docker-compose.yml` runs Postgres 16, Redis 7, API (runs
`alembic upgrade head` on start), Celery worker (system + preparation
queues), and web. Stage 2 storage is the shared `storage_data` volume
(API + worker); set `STORAGE_BACKEND=s3` for an S3-compatible backend
(ADR-0004 amendment: MinIO's public images were withdrawn upstream). Container images pin Python 3.12 / Node 22 — host versions are
not the source of truth. All credentials come from `.env` (see
`.env.example`); nothing secret is committed.
