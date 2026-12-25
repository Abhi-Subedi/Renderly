# Blender worker (Stages 3–4)

This folder will hold the headless Blender scripts. **Nothing renders yet —
Stage 1 is foundation only.** No fake rendering exists anywhere in this repo.

## Isolation contract (ADR-0002)

- Blender scripts here use **only Blender's bundled Python standard library**
  (`bpy`, `mathutils`, `json`, `sys`, …).
- They must **never** import FastAPI, SQLAlchemy, Celery, or any application
  dependency from `apps/api`.
- Celery workers (regular Python, `apps/api/app/worker.py`) launch Blender as
  an isolated subprocess and exchange **JSON files**:

  ```text
  blender --background --python workers/blender/render.py -- --input job.json --output-dir out/
  ```

  Input: a validated scene/render config JSON (produced by Pydantic schemas
  in the API). Output: rendered PNGs + a JSON manifest with metadata.

- Blender gets its own pinned Docker image (Stage 4), separate from the API
  image, with CPU/time limits and no network egress.

## MVP scope notes (approved decisions)

- Input formats: **GLB / GLTF only**.
- Default render engine: **Eevee** (Cycles stays architecturally possible).

## Environment check (real, not a render)

`check_environment.py` prints the Blender version when executed *inside*
Blender. It is syntax-checked in Stage 1 and becomes a CI smoke test once
Blender is available (Stage 4).
