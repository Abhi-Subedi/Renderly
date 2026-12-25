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
  - `/dashboard` — projects home (dark app shell; empty state until Stage 2).
  - `/workspace/[projectId]` — workspace shell: assets / viewport / preset
    panels arrive in Stages 2–5.
  - `/settings` — read-only stub-user profile (real auth in Stage 7).
- `(app)/layout.tsx` is the dark shell: sidebar nav + a **real** server-side
  API health probe. TanStack Query (server state) and Zustand (viewer/UI
  state) join in Stage 2 when real data flows exist.

## Backend (`apps/api`)

Modular monolith, API versioned under `/api/v1`:

| Module | Responsibility |
|---|---|
| `app/core/config.py` | `pydantic-settings`; every secret/setting from env |
| `app/db/` | Declarative base, UUID/timestamp mixins, async session factory |
| `app/models/` | `User`, `Project` (owner via `user_id` FK, cascade delete) |
| `app/api/v1/` | Routers; currently health only |
| `app/worker.py`, `app/tasks.py` | Celery app (regular Python) + smoke task |

Health endpoints (no URLs/secrets in payloads):

- `GET /api/v1/health` — aggregate `{status, app, checks{database, redis}}`; 200 / 503.
- `GET /api/v1/health/live` — process liveness only.
- `GET /api/v1/health/ready` — dependency readiness; 200 / 503.

## Data model

```text
users ──< projects        (user_id FK, ON DELETE CASCADE)
  id UUID PK, email unique, display_name, is_active, created_at, updated_at
projects
  id UUID PK, user_id FK, name, description?, created_at, updated_at
```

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
`alembic upgrade head` on start), Celery worker, and web. No storage
service yet — MinIO's public images were withdrawn upstream (ADR-0004
amendment); the local S3-compatible backend is picked in Stage 2. Container images pin Python 3.12 / Node 22 — host versions are
not the source of truth. All credentials come from `.env` (see
`.env.example`); nothing secret is committed.
