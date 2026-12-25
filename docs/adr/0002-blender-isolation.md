# ADR-0002: Blender isolation — Celery launches Blender as a subprocess

Status: Accepted (Stage 1, reaffirmed by project owner)

## Context

Blender ships its own Python interpreter whose packages conflict with (and
must not be entangled with) the application's Python environment. Blender
scripts that import FastAPI/SQLAlchemy/Celery create fragile, untestable
coupling and version lock-in.

## Decision

- Celery workers run in the **regular Python 3.12** environment
  (`apps/api/Dockerfile`) and never import Blender code.
- Rendering/preparation (Stages 3–4) runs Blender as an **isolated headless
  subprocess** in its own pinned image:
  `blender --background --python workers/blender/<script>.py -- --input job.json`
- The only contract between the two worlds is **JSON files**: validated
  config in, PNGs + JSON manifest out. Blender scripts use Blender's
  bundled stdlib only (`bpy`, `mathutils`, `json`, …).
- Blender worker concurrency is 1, with hard timeouts and resource limits.

## Consequences

- API/Celery code stays testable without Blender installed.
- Blender version upgrades touch only `workers/blender/`.
- Failures surface as exit codes + manifest JSON, which Celery maps onto the
  render-job state machine.
