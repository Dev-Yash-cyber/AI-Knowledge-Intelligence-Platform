"""Server-side citation and quote verification engine."""

import re
from dataclasses import dataclass

from app.providers.llm.base import GroundedClaim, PromptChunk

NOT_FOUND_MESSAGE = (
    "Not found in documents. The selected documents do not contain sufficient "
    "verified evidence to answer this question."
)

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "are",
        "but",
        "not",
        "you",
        "all",
        "can",
        "had",
        "her",
        "was",
        "one",
        "our",
        "out",
        "has",
        "his",
        "how",
        "its",
        "may",
        "new",
        "now",
        "old",
        "see",
        "way",
        "who",
        "did",
        "get",
        "let",
        "put",
        "say",
        "she",
        "too",
        "use",
        "that",
        "this",
        "with",
        "from",
        "they",
        "have",
        "been",
        "will",
        "each",
        "make",
        "like",
        "time",
        "just",
        "know",
        "take",
        "into",
        "year",
        "your",
        "some",
        "could",
        "them",
        "than",
        "then",
        "look",
        "only",
        "come",
        "over",
        "also",
        "what",
        "when",
        "where",
        "which",
        "while",
        "there",
        "their",
        "about",
        "would",
        "these",
        "other",
        "were",
    }
)
_WORD_RE = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True, slots=True)
class VerifiedCitation:
    citation_index: int
    document_id: str
    document_name: str
    page_number: int
    chunk_id: str
    quote: str
    claim_text: str


@dataclass(frozen=True, slots=True)
class VerifiedAnswer:
    found: bool
    content: str
    citations: list[VerifiedCitation]


def _normalize_ws(text: str) -> str:
    return " ".join(text.split())


def _find_verified_quote_in_chunk(quote: str, chunk_content: str) -> str | None:
    """Verify quote exists verbatim (allowing whitespace normalization) inside chunk_content."""
    clean_quote = quote.strip()
    if len(clean_quote) < 6:
        return None
    if clean_quote in chunk_content:
        return clean_quote

    norm_quote = _normalize_ws(clean_quote).lower()
    norm_chunk = _normalize_ws(chunk_content).lower()
    if norm_quote in norm_chunk:
        return _normalize_ws(clean_quote)

    # Strip edge quotes/ellipses if LLM wrapped the quote
    stripped = _normalize_ws(clean_quote.strip('"\'`. '))
    if len(stripped) >= 6 and stripped.lower() in norm_chunk:
        return stripped
    return None


def _quote_supports_claim(claim_text: str, verified_quote: str, chunk_content: str) -> bool:
    """Verify lexical grounding between claim_text and the cited quote/chunk."""
    claim_tokens = {
        w for w in _WORD_RE.findall(claim_text.lower()) if len(w) >= 3 and w not in _STOPWORDS
    }
    if not claim_tokens:
        return True
    quote_tokens = {
        w for w in _WORD_RE.findall(verified_quote.lower()) if len(w) >= 3 and w not in _STOPWORDS
    }
    chunk_tokens = {
        w for w in _WORD_RE.findall(chunk_content.lower()) if len(w) >= 3 and w not in _STOPWORDS
    }
    quote_overlap = len(claim_tokens & quote_tokens) / len(claim_tokens)
    chunk_overlap = len(claim_tokens & chunk_tokens) / len(claim_tokens)
    return quote_overlap >= 0.25 or chunk_overlap >= 0.45


def verify_claims(
    *,
    found: bool,
    claims: list[GroundedClaim],
    prompt_chunks: list[PromptChunk],
) -> VerifiedAnswer:
    """Verify chunk labels, verbatim quotes, and claim support; strip unverified claims."""
    if not found or not claims or not prompt_chunks:
        return VerifiedAnswer(found=False, content=NOT_FOUND_MESSAGE, citations=[])

    chunk_map = {chunk.label: chunk for chunk in prompt_chunks}
    verified_citations: list[VerifiedCitation] = []
    answer_lines: list[str] = []

    for claim in claims:
        chunk = chunk_map.get(claim.chunk_label.strip())
        if chunk is None:
            continue
        matched_quote = _find_verified_quote_in_chunk(claim.quote, chunk.content)
        if matched_quote is None:
            continue
        claim_clean = claim.text.strip()
        if not claim_clean or not _quote_supports_claim(claim_clean, matched_quote, chunk.content):
            continue

        citation_idx = len(verified_citations) + 1
        verified_citations.append(
            VerifiedCitation(
                citation_index=citation_idx,
                document_id=chunk.document_id,
                document_name=chunk.document_name,
                page_number=chunk.page_number,
                chunk_id=chunk.chunk_id,
                quote=matched_quote,
                claim_text=claim_clean,
            )
        )
        answer_lines.append(
            f"{claim_clean} [{citation_idx}] ({chunk.document_name}, p. {chunk.page_number})"
        )

    if not verified_citations:
        return VerifiedAnswer(found=False, content=NOT_FOUND_MESSAGE, citations=[])

    return VerifiedAnswer(
        found=True,
        content=" ".join(answer_lines),
        citations=verified_citations,
    )
