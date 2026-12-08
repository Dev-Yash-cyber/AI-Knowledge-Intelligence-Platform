"""Unit tests for page-bounded chunking service."""

from app.services.chunking_service import chunk_pages, count_tokens
from app.services.extraction_service import ExtractedPage


def test_chunk_pages_never_crosses_page_boundaries() -> None:
    pages = [
        ExtractedPage(page_number=1, text="Page one first sentence. Page one second sentence."),
        ExtractedPage(page_number=2, text="Page two alpha sentence. Page two beta sentence."),
    ]
    drafts = chunk_pages(pages, target_tokens=500, overlap_tokens=80, model_max_tokens=512)
    assert len(drafts) == 2
    assert drafts[0].page_number == 1
    assert "Page two" not in drafts[0].content
    assert drafts[1].page_number == 2
    assert "Page one" not in drafts[1].content


def test_chunk_pages_splits_long_page_with_overlap_and_respects_limit() -> None:
    sentences = [f"Sentence number {i} describes system policy details clearly." for i in range(60)]
    long_page = "\n\n".join(sentences)
    drafts = chunk_pages(
        [ExtractedPage(page_number=3, text=long_page, line_start=1, line_end=60)],
        target_tokens=120,
        overlap_tokens=30,
        model_max_tokens=150,
    )
    assert len(drafts) >= 3
    for idx, draft in enumerate(drafts):
        assert draft.page_number == 3
        assert draft.chunk_index == idx
        assert draft.token_count <= 134  # <= model_max_tokens - 16
        assert count_tokens(draft.content) == draft.token_count
        assert draft.line_start is not None
        assert draft.line_end is not None

    # Ensure consecutive chunks share overlap text
    assert any(
        line in drafts[1].content for line in drafts[0].content.splitlines() if line.strip()
    )
