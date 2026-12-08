"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings for API, worker, storage, vector store, and AI providers."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "AI Knowledge Intelligence Platform"
    env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    request_timeout_seconds: float = 60.0

    # Security / Auth
    jwt_secret_key: str = "dev-insecure-secret-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    rate_limit_requests_per_minute: int = 120

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/knowledge_db"
    postgres_url: str | None = None
    database_pool_size: int = 10
    database_max_overflow: int = 20
    auto_create_tables: bool = False

    # Object storage
    storage_backend: Literal["local", "s3", "vercel_blob"] = "local"
    local_storage_dir: str = "./data/uploads"
    blob_read_write_token: str | None = None
    s3_bucket: str = "knowledge-documents"
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_region: str = "us-east-1"

    # Vector Store
    vector_store_backend: Literal["qdrant", "faiss", "postgres"] = "qdrant"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "knowledge_chunks"
    qdrant_timeout_seconds: float = 15.0
    faiss_index_dir: str = "./data/faiss"

    # Embeddings
    embedder_provider: Literal["openai", "sentence_transformers", "fake"] = "sentence_transformers"
    openai_api_key: str | None = None
    openai_embedding_model: str = "text-embedding-3-small"
    sentence_transformer_model: str = "all-MiniLM-L6-v2"
    embedding_dimension: int = 384
    embedding_max_tokens: int = 512
    embedding_timeout_seconds: float = 30.0

    # LLM
    llm_provider: Literal["openai", "gemini", "fake"] = "openai"
    openai_chat_model: str = "gpt-4o-mini"
    gemini_api_key: str | None = None
    gemini_chat_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 45.0
    llm_max_retries: int = 2

    # Retrieval & Reranking
    retrieval_top_k: int = 30
    reranker_provider: Literal["cross_encoder", "lexical", "none"] = "lexical"
    cross_encoder_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    rerank_top_n: int = 6
    rerank_score_threshold: float = 0.08
    enable_hybrid_search: bool = True

    # Ingestion & Chunking
    inline_ingestion: bool = False
    max_upload_size_mb: int = 25
    chunk_target_tokens: int = 500
    chunk_overlap_tokens: int = 80
    libreoffice_bin: str = "soffice"
    worker_poll_interval_seconds: float = 2.0
    worker_max_attempts: int = 3

    @property
    def effective_database_url(self) -> str:
        default_url = "postgresql+asyncpg://postgres:postgres@localhost:5432/knowledge_db"
        if self.database_url != default_url:
            return self.database_url
        if self.postgres_url:
            return self.postgres_url
        return self.database_url

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def active_embedding_model_name(self) -> str:
        if self.embedder_provider == "openai":
            return f"openai:{self.openai_embedding_model}"
        if self.embedder_provider == "sentence_transformers":
            return f"st:{self.sentence_transformer_model}"
        return "fake:deterministic-v1"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
