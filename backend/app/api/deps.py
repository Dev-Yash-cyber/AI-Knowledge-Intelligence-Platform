"""FastAPI dependency injection helpers for auth and swappable providers."""

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import UnauthorizedError
from app.core.security import decode_access_token
from app.db.models import User
from app.db.session import get_db_session
from app.providers.embeddings.base import Embedder
from app.providers.embeddings.factory import get_embedder
from app.providers.llm.base import LLMClient
from app.providers.llm.langchain_llm import get_llm_client
from app.providers.reranker.base import Reranker
from app.providers.reranker.factory import get_reranker
from app.providers.storage.base import ObjectStorage
from app.providers.storage.s3 import get_object_storage
from app.providers.vector.base import VectorStore
from app.providers.vector.factory import get_vector_store
from app.repositories.user_repo import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


def provide_storage() -> ObjectStorage:
    return get_object_storage()


def provide_embedder() -> Embedder:
    return get_embedder()


def provide_vector_store() -> VectorStore:
    return get_vector_store()


def provide_reranker() -> Reranker:
    return get_reranker()


def provide_llm_client() -> LLMClient:
    return get_llm_client()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> User:
    """Validate Bearer JWT and return active User from database."""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Authentication credentials were not provided.")

    payload = decode_access_token(credentials.credentials)
    user_id = str(payload["sub"])
    user = await UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("User account is invalid or disabled.")
    return user
