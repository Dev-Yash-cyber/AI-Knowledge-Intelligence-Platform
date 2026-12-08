"""Vercel Blob private object storage adapter."""

import os

from app.core.errors import ExternalServiceError, NotFoundError


class VercelBlobObjectStorage:
    """Persists uploaded documents in a private Vercel Blob store via vercel.blob."""

    def __init__(self, token: str | None = None) -> None:
        self.token = token or os.getenv("BLOB_READ_WRITE_TOKEN")
        if self.token and not os.getenv("BLOB_READ_WRITE_TOKEN"):
            os.environ["BLOB_READ_WRITE_TOKEN"] = self.token

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        from vercel import blob

        try:
            await blob.put_blob(
                key,
                data,
                access="private",
                content_type=content_type,
                allow_overwrite=True,
            )
        except Exception as exc:
            raise ExternalServiceError("Failed to upload file to Vercel Blob.") from exc

    async def get_bytes(self, key: str) -> bytes:
        from vercel import blob

        try:
            result = await blob.get_blob(key, access="private")
            return bytes(result.body)
        except Exception as exc:
            if "not found" in str(exc).lower() or "404" in str(exc):
                raise NotFoundError("Stored document file was not found.") from exc
            raise ExternalServiceError("Failed to read file from Vercel Blob.") from exc

    async def delete(self, key: str) -> None:
        from vercel import blob

        try:
            await blob.delete_blob(key)
        except Exception:
            pass

    async def healthcheck(self) -> bool:
        return bool(self.token or os.getenv("BLOB_READ_WRITE_TOKEN"))
