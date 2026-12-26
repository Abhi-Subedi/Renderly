# Renderly

Upload a 3D model (GLB/GLTF) → automatic scene preparation → pick a preset →
generate professional product images → download. No Blender knowledge required
from the user.

**Current stage: Stage 1 — Project foundation.** Upload, viewer, and rendering
do not exist yet and are not faked anywhere. See `docs/adr/` for decisions.

## Beginner setup (Windows 11 + Docker Desktop)

You only need **Docker Desktop** and **Git**. Node/Python on your machine are
*not* needed to run the app — everything runs in containers. (They are only
needed if you want to run tests/linters directly on the host; see below.)

### 1. Start Docker Desktop

Docker must be running before any `docker compose` command works. If you see
`failed to connect to the docker API ... pipe/dockerDesktopLinuxEngine`, this
is the cause — it is not a code error.

1. Install [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/)
   if needed (during install, keep the default **WSL 2** backend).
2. Launch **Docker Desktop** from the Start menu and wait until it shows
   “Docker Desktop is running” (the whale icon in the system tray stops animating).
3. Verify in a terminal (explained below): `docker ps` should print an empty
   table header, not an error.

### 2. Create your local environment file

Open a terminal in this repo folder (`Clone`/open `Renderly`) and run **one** of:

| Terminal | Command | What it does |
|---|---|---|
| Command Prompt (`cmd`) | `copy .env.example .env` | Creates your private `.env` with local-dev defaults |
| PowerShell | `Copy-Item .env.example .env` | Same result |

`.env` is git-ignored — never commit it. The defaults work unchanged for local
development; `docker-compose.yml` overrides hostnames for container networking,
so you do not need to edit anything.

### 3. Start everything

```bat
docker compose up --build
```

What this does, step by step:

- Builds the `web` (Next.js) and `api`/`celery-worker` (FastAPI, Python 3.12) images.
- Starts PostgreSQL and Redis, waiting for their health checks.
  (Object storage joins in Stage 2 — MinIO's public Docker images were
  withdrawn upstream; see the amendment in `docs/adr/0004-storage-s3-abstraction.md`.)
- Runs database migrations (`alembic upgrade head`) inside the API container.
- Starts the API, the Celery worker, and the web app.

Then open:

| URL | What |
|---|---|
| http://localhost:3000 | Landing page (light marketing page) |
| http://localhost:3000/dashboard | User dashboard (dark app shell) |
| http://localhost:3000/workspace/<projectId> | 3D workspace shell |
| http://localhost:3000/settings | Settings (stub user until Stage 7) |
| http://localhost:8000/docs | API interactive docs (Swagger UI) |
| http://localhost:8000/api/v1/health | Aggregate health → `{status, app, checks}` (no secrets) |
| http://localhost:8000/api/v1/health/live | Liveness probe → `{"status":"ok"}` |
| http://localhost:8000/api/v1/health/ready | Readiness probe (checks Postgres + Redis) |

Stop everything with `docker compose down` (add `-v` to also delete the local
database and stored files).

### Troubleshooting

- **`failed to connect to the docker API`** → Docker Desktop is not running.
  Start it (step 1) and retry. `docker ps` is the quick check.
- **`port is already allocated`** → something else uses 3000/5432/6379/8000/9000.
  Stop that program (often another Docker stack: `docker ps`, then stop it),
  or change the left-hand port in `docker-compose.yml`.
- **PowerShell blocks `npm`/`pnpm`** (`running scripts is disabled`): this only
  affects running Node tools *on the host*. Use `cmd` (Command Prompt), or run
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once in PowerShell.
  Docker-based development is unaffected.
- **First build is slow** → normal: images and npm/pip packages download once,
  then cached.

## Repository layout

```text
apps/
  web/        Next.js frontend (App Router, strict TypeScript, Tailwind, shadcn/ui)
  api/        FastAPI backend (SQLAlchemy async, Alembic, Celery app)
workers/
  blender/    Headless Blender scripts (Stage 3–4; JSON contract, ADR-0002)
docs/adr/     Architecture decision records — read these first
ARCHITECTURE.md  System map (routes, data model, async rendering design)
AGENTS.md     Rules + commands for AI/human contributors
docker-compose.yml   Local development stack (root level on purpose: one command)
.env.example  All configuration names; copy to .env (never commit .env)
```

## Running tests without Docker (optional, host tools)

Containers pin Python 3.12 and Node 22. If you also have those on the host:

```bat
rem Backend (from apps\api) — creates an isolated venv, installs deps, runs tests + linter
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
ruff check .

rem Frontend (from apps\web)
npm install
npm run typecheck
npm run lint
npm test
npm run build
```

## Stage status

- [x] Stage 1 — Foundation
- [x] Stage 2 — 3D upload & viewer (GLB/GLTF only; local storage behind the S3 abstraction)
- [x] Stage 3 — Automatic scene preparation (shared SceneConfig, auto framing, orientation, lighting/background controls)
- [x] Stage 4 — Blender rendering engine (real headless Blender renders, Eevee default)
- [x] Stage 5 — Presets & multi-angle generation (6 presets, batch renders, ZIP download)
- [x] Stage 6 — AI scene assistant & AI backgrounds (structured proposals, approval flow, composited backdrops)
- [x] Stage 7 — Projects, history, real authentication (register/login/logout/reset, sessions)
- [ ] Stage 8 — Testing hardening & deployment
