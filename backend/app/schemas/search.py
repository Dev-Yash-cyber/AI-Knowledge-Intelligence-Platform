"""Semantic / hybrid search schemas."""

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    document_ids: list[str] | None = None
    top_k: int = Field(default=10, ge=1, le=30)
    use_reranker: bool = True


class SearchHitResponse(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    score: float
    content: str


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHitResponse]
