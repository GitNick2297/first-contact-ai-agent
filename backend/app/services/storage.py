from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from pathlib import Path

logger = logging.getLogger(__name__)


class StorageBackend(ABC):
    """Abstract storage backend – swap out for S3/Supabase/Cloud later."""

    @abstractmethod
    def save(self, filename: str, content: str) -> str:
        ...

    @abstractmethod
    def load(self, filename: str) -> str:
        ...


class LocalFileStorage(StorageBackend):

    def __init__(self, base_dir: str = "data/requests") -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save(self, filename: str, content: str) -> str:
        filepath = self.base_dir / filename
        filepath.write_text(content, encoding="utf-8")
        return str(filepath.resolve())

    def load(self, filename: str) -> str:
        filepath = self.base_dir / filename
        return filepath.read_text(encoding="utf-8")


class SupabaseStorage(StorageBackend):

    def __init__(self, bucket: str = "requests") -> None:
        from supabase import create_client

        url = os.getenv("SUPABASE_URL", "")
        key = os.getenv("SUPABASE_SERVICE_KEY", "")
        if not url or not key:
            raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_KEY must be set")
        self._client = create_client(url, key)
        self._bucket = bucket

    def save(self, filename: str, content: str) -> str:
        data = content.encode("utf-8")
        self._client.storage.from_(self._bucket).upload(
            path=filename,
            file=data,
            file_options={"content-type": "text/markdown; charset=utf-8"},
        )
        url = f"{os.getenv('SUPABASE_URL')}/storage/v1/object/{self._bucket}/{filename}"
        logger.info("Saved to Supabase: %s", url)
        return url

    def load(self, filename: str) -> str:
        response = self._client.storage.from_(self._bucket).download(filename)
        return response.decode("utf-8")


class NoStorage(StorageBackend):
    """Keeps nothing: the studio e-mail is the only copy of a request (GDPR-lean)."""

    def save(self, filename: str, content: str) -> str:
        return ""

    def load(self, filename: str) -> str:
        raise FileNotFoundError("STORAGE_BACKEND=none keeps no files")


def get_storage() -> StorageBackend:
    backend = (os.getenv("STORAGE_BACKEND") or "none").strip().lower()
    if backend == "none":
        return NoStorage()
    if backend == "local":
        base = os.getenv("STORAGE_PATH", "data/requests")
        return LocalFileStorage(base)
    if backend == "supabase":
        bucket = os.getenv("SUPABASE_BUCKET", "requests")
        return SupabaseStorage(bucket)
    raise ValueError(f"Unknown storage backend: {backend}")
