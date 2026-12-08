"""Local filesystem object storage adapter for development and single-node runs."""

import asyncio
from pathlib import Path

from app.core.errors import NotFoundError, ValidationAppError


class LocalObjectStorage:
    """Stores uploaded documents under a confined root directory."""

    def __init__(self, root_dir: str) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, key: str) -> Path:
        clean = key.lstrip("/").replace("\\", "/")
        candidate = (self.root / clean).resolve()
        if not str(candidate).startswith(str(self.root)):
            raise ValidationAppError("Invalid storage key path.")
        return candidate

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        del content_type
        target = self._resolve_key(key)
        await asyncio.to_thread(self._write_sync, target, data)

    @staticmethod
    def _write_sync(target: Path, data: bytes) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    async def get_bytes(self, key: str) -> bytes:
        target = self._resolve_key(key)
        if not target.exists():
            raise NotFoundError("Stored document file was not found.")
        return await asyncio.to_thread(target.read_bytes)

    async def delete(self, key: str) -> None:
        target = self._resolve_key(key)
        if target.exists():
            await asyncio.to_thread(target.unlink)

    async def healthcheck(self) -> bool:
        return self.root.exists() and self.root.is_dir()
