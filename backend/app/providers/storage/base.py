"""Object storage abstraction for uploaded documents."""

from typing import Protocol


class ObjectStorage(Protocol):
    """Protocol for storing and retrieving raw uploaded document bytes."""

    async def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        """Persist document bytes under storage key."""
        ...

    async def get_bytes(self, key: str) -> bytes:
        """Load document bytes by storage key."""
        ...

    async def delete(self, key: str) -> None:
        """Remove document bytes if present."""
        ...

    async def healthcheck(self) -> bool:
        """Check storage availability."""
        ...
