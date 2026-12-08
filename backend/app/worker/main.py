"""Background ingestion worker polling PostgreSQL queue with FOR UPDATE SKIP LOCKED."""

import asyncio
import os
import signal
import socket

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import get_session_factory
from app.providers.embeddings.factory import get_embedder
from app.providers.storage.s3 import get_object_storage
from app.providers.vector.factory import get_vector_store
from app.services.ingestion_service import IngestionService

logger = get_logger(__name__)


async def run_worker_loop(stop_event: asyncio.Event | None = None) -> None:
    """Continuously poll and execute queued ingestion jobs until stopped."""
    settings = get_settings()
    configure_logging("DEBUG" if settings.debug else "INFO")
    worker_id = f"{socket.gethostname()}-{os.getpid()}"
    logger.info("Ingestion worker started", extra={"extra_data": {"worker_id": worker_id}})

    storage = get_object_storage()
    embedder = get_embedder()
    vector_store = get_vector_store()
    session_factory = get_session_factory()
    stop = stop_event or asyncio.Event()

    while not stop.is_set():
        processed = False
        try:
            async with session_factory() as session:
                service = IngestionService(
                    session,
                    storage=storage,
                    embedder=embedder,
                    vector_store=vector_store,
                )
                processed = await service.process_next_job(worker_id)
        except Exception:
            logger.exception("Unhandled worker loop error")

        if not processed:
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.worker_poll_interval_seconds)
            except TimeoutError:
                pass

    logger.info("Ingestion worker shutting down")


def main() -> None:
    stop_event = asyncio.Event()

    def _signal_handler(*_: object) -> None:
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _signal_handler)
        except (ValueError, AttributeError):
            pass

    asyncio.run(run_worker_loop(stop_event))


if __name__ == "__main__":
    main()
