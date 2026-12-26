# ADR-0004: S3-compatible object storage (local S3-compatible, S3/R2 in production)

> **Amendment 2 (v0):** MinIO binaries also return 410 Gone, so the local
> Compose S3 service is SeaweedFS (`storage` service, S3 API on :8333,
> bucket auto-created by `storage-init`). The abstraction and production
> S3/R2 targeting are unchanged; local default remains the filesystem
> backend (`STORAGE_BACKEND=local`), opt in with `STORAGE_BACKEND=s3`.
>
> **Amendment (Stage 1, during Docker verification):** MinIO's public
> container images were withdrawn upstream — `minio/minio` no longer
> exists on Docker Hub ("repository does not exist"), old tags fail too,
> and `quay.io/minio/*` returns 401. Since no Stage 1 code uses storage,
> the local Compose stack omits the storage service for now; the `S3_*`
> settings stay. The local backend (MinIO binary, Garage, SeaweedFS, or
> hosted S3/R2) is chosen in Stage 2 before upload code is written. The
> original decision below stands for the S3 abstraction itself.

Status: Accepted (Stage 1)

## Context

Renderly stores user models, textures, and rendered outputs. Local
development must work offline with zero cloud credentials, while production
needs durable, cheap object storage.

## Decision

- All storage access goes through an S3-compatible API (`boto3`) configured
  by environment variables: `S3_ENDPOINT_URL`, `S3_REGION`,
  `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET`.
- Locally, MinIO serves that API in Docker Compose, and a one-off
  `minio-init` service creates the `renderly-assets` bucket.
- Production points the same variables at AWS S3 or Cloudflare R2 — no code
  change, only configuration.
- Access is private by default: the API issues short-lived presigned URLs;
  buckets are never public.

## Consequences

- One storage code path for dev and prod; migration is a config change.
- Requires discipline: no direct MinIO/Postgres-volume file access in app code.
