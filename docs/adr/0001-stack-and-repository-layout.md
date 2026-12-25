# ADR-0001: Stack and repository layout

Status: Accepted (Stage 1)

## Context

Renderly is a SaaS: users upload GLB/GLTF models and generate product images
without learning Blender. Workflow: upload → automatic preparation → preset →
render → download.

## Decision

- Monorepo with two deployables: `apps/web` (Next.js App Router, strict
  TypeScript, Tailwind CSS, shadcn/ui) and `apps/api` (FastAPI modular
  monolith: Pydantic v2, SQLAlchemy 2 async, Alembic, Celery + Redis).
- No microservices, no Turborepo/Nx in Stage 1 — keep it simple.
- Docker Compose at the repo root is the local-dev entry point
  (`docker compose up --build`). Container images pin Node 22 LTS and
  Python 3.12; host versions (possibly newer) are not the source of truth.
- Postgres 16 and Redis 7 run as Compose services. Object storage is
  S3-compatible (ADR-0004); its local container arrives in Stage 2 after
  the MinIO image withdrawal documented there.

## Consequences

- One repo, one command to run everything; production later reuses the same
  images against managed Postgres/Redis/S3.
- Frontend server state will use TanStack Query (added in Stage 2 when real
  API calls exist); Zustand is reserved for client/viewer state, not API cache.
