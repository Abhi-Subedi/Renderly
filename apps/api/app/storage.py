"""Object-storage abstraction (ADR-0004).

Two backends behind one small interface:

* ``LocalStorage`` — filesystem under ``STORAGE_LOCAL_ROOT`` (development).
* ``S3Storage``    — any S3-compatible service via boto3 (MinIO binaries,
  AWS S3, Cloudflare R2) selected with ``STORAGE_BACKEND=s3``.

Application code depends only on this interface, so production migration
is a configuration change. Keys are opaque (``models/<uuid>.glb``);
callers never build filesystem paths.
"""

import shutil
from pathlib import Path
from typing import Protocol

import boto3

from app.core.config import Settings, get_settings


class StorageBackend(Protocol):
    def save_file(self, source_path: str, key: str, content_type: str) -> None: ...

    def read_bytes(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...

    def exists(self, key: str) -> bool: ...


class LocalStorage:
    def __init__(self, root: str):
        self._root = Path(root)

    def _path(self, key: str) -> Path:
        # Keys are internally generated (uuid-based); still, refuse traversal.
        path = (self._root / key).resolve()
        if not str(path).startswith(str(self._root.resolve())):
            raise ValueError(f"Unsafe storage key: {key!r}")
        return path

    def save_file(self, source_path: str, key: str, content_type: str) -> None:
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_path, dest)

    def read_bytes(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


class S3Storage:
    def __init__(self, settings: Settings):
        self._bucket = settings.s3_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url or None,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
        )

    def save_file(self, source_path: str, key: str, content_type: str) -> None:
        self._client.upload_file(
            source_path, self._bucket, key, ExtraArgs={"ContentType": content_type}
        )

    def read_bytes(self, key: str) -> bytes:
        return self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=key)

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except ClientError:
            return False


def get_storage(settings: Settings | None = None) -> StorageBackend:
    settings = settings or get_settings()
    if settings.storage_backend.lower() == "s3":
        return S3Storage(settings)
    return LocalStorage(settings.storage_local_root)
