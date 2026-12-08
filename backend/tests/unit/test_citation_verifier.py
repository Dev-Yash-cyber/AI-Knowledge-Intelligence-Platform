"""Unit tests for server-side citation and quote verification."""

from app.providers.llm.base import GroundedClaim, PromptChunk
from app.services.citation_verifier import NOT_FOUND_MESSAGE, verify_claims


def _sample_chunks() -> list[PromptChunk]:
    return [
        PromptChunk(
            label="C1",
            chunk_id="chunk-1",
            document_id="doc-1",
            document_name="security_policy.pdf",
            page_number=4,
            content="All production API keys must rotate every 90 days and be stored in Vault.",
        ),
        PromptChunk(
            label="C2",
            chunk_id="chunk-2",
            document_id="doc-2",
            document_name="handbook.txt",
            page_number=1,
            content="Employees receive 20 days of annual paid vacation plus public holidays.",
        ),
    ]


def test_verify_claims_accepts_valid_quote_and_uses_db_provenance() -> None:
    result = verify_claims(
        found=True,
        claims=[
            GroundedClaim(
                text="Production API keys must rotate every 90 days.",
                chunk_label="C1",
                quote="API keys must rotate every 90 days",
            )
        ],
        prompt_chunks=_sample_chunks(),
    )
    assert result.found is True
    assert len(result.citations) == 1
    cit = result.citations[0]
    assert cit.document_id == "doc-1"
    assert cit.document_name == "security_policy.pdf"
    assert cit.page_number == 4
    assert "security_policy.pdf, p. 4" in result.content


def test_verify_claims_drops_hallucinated_labels_and_unverified_quotes() -> None:
    result = verify_claims(
        found=True,
        claims=[
            GroundedClaim(
                text="Keys expire every 7 days.",
                chunk_label="C99",
                quote="Keys expire every 7 days",
            ),
            GroundedClaim(
                text="Employees get 45 days of vacation.",
                chunk_label="C2",
                quote="Employees get 45 days of vacation",
            ),
            GroundedClaim(
                text="Mars missions launch on Tuesdays.",
                chunk_label="C2",
                quote="20 days of annual paid vacation",
            ),
        ],
        prompt_chunks=_sample_chunks(),
    )
    assert result.found is False
    assert result.citations == []
    assert result.content == NOT_FOUND_MESSAGE
