"""LLM client interface and structured output schemas."""

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, Field


class GroundedClaim(BaseModel):
    """Single factual claim tied to a prompt chunk label and verbatim quote."""

    text: str = Field(description="Concise factual claim answering part of the user's question.")
    chunk_label: str = Field(description="Chunk label supplied in the context, e.g., C1.")
    quote: str = Field(
        description="Exact verbatim substring copied from that chunk supporting the claim."
    )


class GroundedAnswerSchema(BaseModel):
    """Structured RAG response schema enforced on the LLM."""

    found: bool = Field(
        description="True only if the provided chunks directly support answering the question."
    )
    claims: list[GroundedClaim] = Field(
        default_factory=list,
        description="List of grounded claims, each backed by chunk_label and verbatim quote.",
    )


@dataclass(frozen=True, slots=True)
class PromptChunk:
    """Verified chunk passed into the LLM prompt."""

    label: str
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    content: str


@dataclass(frozen=True, slots=True)
class ChatTurn:
    """Authorized prior conversation turn used for follow-up rewriting."""

    role: str
    content: str


@dataclass(frozen=True, slots=True)
class LLMGenerationResult:
    """Structured answer plus token accounting."""

    found: bool
    claims: list[GroundedClaim]
    prompt_tokens: int
    completion_tokens: int
    model_name: str


class LLMClient(Protocol):
    """Protocol for query rewriting and grounded RAG generation."""

    async def rewrite_query(self, question: str, history: list[ChatTurn]) -> str:
        """Rewrite a follow-up question into a standalone query using authorized history."""
        ...

    async def generate_grounded_answer(
        self, question: str, chunks: list[PromptChunk]
    ) -> LLMGenerationResult:
        """Generate structured claims with chunk_label and verbatim quote."""
        ...
