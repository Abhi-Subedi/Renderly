# AGENTS.md — working on Renderly

Read `README.md` (setup) and `ARCHITECTURE.md` (system map) first.
`docs/adr/` records why things are the way they are — don't contradict an
ADR without writing a new one.

## Non-negotiable rules

1. **Build in stages, stop at stage boundaries.** Current stage:
   Stage 1 (foundation). Do not implement Stage 2+ features (upload,
   viewer, scene prep, rendering, presets, AI, projects CRUD, real auth)
   until the owner approves that stage.
2. **No fake functionality.** Never hard-code success states, demo data,
   or placeholder renders and present them as real. Empty states must say
   what arrives later and when.
3. **Blender isolation (ADR-0002).** Celery/API code runs in regular
   Python and must never import Blender code. Blender scripts in
   `workers/blender/` must not import FastAPI, SQLAlchemy, Celery, or any
   `apps/api` dependency. The contract is JSON files via subprocess.
4. **Secrets only via environment.** `.env` is git-ignored; commit only
   `.env.example`. Health endpoints must never return URLs/credentials.
5. **Validate all inputs** with Pydantic (backend) / strict TypeScript
   (frontend). Rendering must stay asynchronous (Celery), never in-request.
6. **Ownership from day one:** every user-owned table gets `user_id` FK
   to `users.id` in its first migration (ADR-0003). Auth itself is Stage 7;
   until then the identity is the dev stub user, labelled as such in UI.
7. **Keep it simple.** Modular monolith, no microservices/Turborepo unless
   an ADR says so. Prefer editing existing files over adding new ones.
8. **Verify before claiming.** Run the test commands below and report
   actual output. If Docker Desktop is down, say Docker checks are blocked
   instead of implying they passed.

## Commands

Docker (primary dev path — requires Docker Desktop running):

```bat
copy .env.example .env
docker compose up --build
docker compose down
```

Backend (host, Python 3.12, from `apps/api`):

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
ruff check .
alembic upgrade head
uvicorn app.main:app --reload
```

Frontend (host, from `apps/web`; in PowerShell use `cmd` or `npm.cmd`
if `.ps1` execution is blocked):

```bat
npm install
npm run typecheck
npm run lint
npm test
npm run build
npm run dev
```

## Layout

- `apps/web` — Next.js (App Router). Marketing at `/`; dark app shell
  (`(app)` route group) for `/dashboard`, `/workspace/[projectId]`, `/settings`.
- `apps/api` — FastAPI modular monolith under `/api/v1`.
- `workers/blender` — headless Blender scripts (Stages 3–4), stdlib-only.
- `docs/adr/` — architecture decision records.
