# Renderly deployment

## Local development (default)

```bat
copy .env.example .env
docker compose up --build
```

Services: web :3000, api :8000/docs, Postgres :5432, Redis :6379,
local S3-compatible storage (SeaweedFS) :8333, Celery + Blender workers.

Storage backends (ADR-0004):
- `STORAGE_BACKEND=local` (default): shared `storage_data` volume.
- `STORAGE_BACKEND=s3`: set `S3_ENDPOINT_URL` (locally
  `http://storage:8333` inside Compose; in production your managed
  S3/R2 endpoint) plus `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` /
  `S3_BUCKET`. The `storage-init` service creates the local bucket.

AI providers are optional and never required for the core workflow:
- `AI_PROVIDER=fake` (Compose default): deterministic local rules for
  scene proposals and procedural gradient backdrops — works offline.
- `AI_PROVIDER=openai` + `OPENAI_API_KEY`: real LLM/image models.
- `AI_PROVIDER=disabled`: AI endpoints return 503; everything else works.

## Production checklist

1. **HTTPS everywhere** and `COOKIE_SECURE=true` (session cookie).
   Put a reverse proxy (e.g. Caddy/NGINX) in front of web+api; restrict
   CORS_ORIGINS to your public frontend origin.
2. **Secrets** only via environment (`.env` on the host, never committed):
   strong `POSTGRES_PASSWORD`, `S3_SECRET_ACCESS_KEY`, `OPENAI_API_KEY`
   if used. Rotate the committed local-dev defaults.
3. **Database**: run migrations on deploy (`alembic upgrade head` —
   the API container already does this on start). Back up with scheduled
   `pg_dump` of the `postgres_data` volume / managed Postgres snapshots.
4. **Object storage**: use managed S3/R2 with bucket versioning; back up
   the `storage_data` / `storage_s3_data` volumes if self-hosting.
5. **Workers**: scale `celery-worker` horizontally freely (stateless);
   scale `blender-worker` by adding replicas (concurrency 1 per worker,
   memory limit 4g in Compose is a starting point).
6. **Rendering hardware**: no GPU required. Eevee renders via Mesa
   software GL (llvmpipe) in the Blender image; Cycles runs on CPU.
   Expect CPU renders to be slower — raise `RENDER_TIMEOUT_SECONDS`
   for very large scenes/high sample counts.
7. **Email**: password-reset links use SMTP when `EMAIL_PROVIDER=smtp`
   (+ `SMTP_HOST/PORT/USERNAME/PASSWORD/FROM`); the console provider
   only logs links (local dev).

## Health checks

- `GET /api/v1/health` — aggregate app+database+redis status.
- `docker compose ps` — container health (Postgres/Redis have healthchecks).
