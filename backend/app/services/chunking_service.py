"""Page-bounded, paragraph/sentence-aware chunking service."""

import re
from dataclasses import dataclass
from typing import Any

from app.services.extraction_service import ExtractedPage

_PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

_ENCODING: Any = None
try:
    import tiktoken

    _ENCODING = tiktoken.get_encoding("cl100k_base")
except Exception:
    _ENCODING = None


def count_tokens(text: str) -> int:
    """Estimate token count using tiktoken cl100k_base or whitespace fallback."""
    if not text:
        return 0
    if _ENCODING is not None:
        return len(_ENCODING.encode(text))
    return max(1, int(len(text.split()) * 1.3))


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    """Chunk produced prior to embedding and persistence."""

    page_number: int
    chunk_index: int
    content: str
    token_count: int
    line_start: int | None
    line_end: int | None


def _split_oversized_unit(unit: str, max_tokens: int) -> list[str]:
    words = unit.split()
    if not words:
        return []
    pieces: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join([*current, word])
        if current and count_tokens(candidate) > max_tokens:
            pieces.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        pieces.append(" ".join(current))
    return pieces


def _split_into_atomic_units(text: str, max_tokens: int) -> list[str]:
    units: list[str] = []
    for para in _PARAGRAPH_SPLIT_RE.split(text.strip()):
        para_clean = para.strip()
        if not para_clean:
            continue
        if count_tokens(para_clean) <= max_tokens:
            units.append(para_clean)
            continue
        for sent in _SENTENCE_SPLIT_RE.split(para_clean):
            sent_clean = sent.strip()
            if not sent_clean:
                continue
            if count_tokens(sent_clean) <= max_tokens:
                units.append(sent_clean)
            else:
                units.extend(_split_oversized_unit(sent_clean, max_tokens))
    return units


def chunk_pages(
    pages: list[ExtractedPage],
    *,
    target_tokens: int = 500,
    overlap_tokens: int = 80,
    model_max_tokens: int = 512,
) -> list[ChunkDraft]:
    """Chunk extracted pages without ever merging text across page boundaries."""
    effective_target = max(64, min(target_tokens, model_max_tokens - 16))
    effective_overlap = min(overlap_tokens, effective_target // 3)
    drafts: list[ChunkDraft] = []

    for page in pages:
        clean_page = page.text.strip()
        if not clean_page:
            continue

        units = _split_into_atomic_units(clean_page, effective_target)
        if not units:
            continue

        current_units: list[str] = []
        chunk_idx = 0
        page_lines = clean_page.splitlines()

        for unit in units:
            candidate = "\n\n".join([*current_units, unit]) if current_units else unit
            if current_units and count_tokens(candidate) > effective_target:
                chunk_text = "\n\n".join(current_units)
                line_start, line_end = _compute_line_range(
                    chunk_text, page_lines, page.line_start
                )
                drafts.append(
                    ChunkDraft(
                        page_number=page.page_number,
                        chunk_index=chunk_idx,
                        content=chunk_text,
                        token_count=count_tokens(chunk_text),
                        line_start=line_start,
                        line_end=line_end,
                    )
                )
                chunk_idx += 1

                # Retain trailing units up to overlap_tokens budget
                overlap_buf: list[str] = []
                for prev_unit in reversed(current_units):
                    trial = "\n\n".join([prev_unit, *overlap_buf])
                    if overlap_buf and count_tokens(trial) > effective_overlap:
                        break
                    if count_tokens(prev_unit) <= effective_overlap or not overlap_buf:
                        overlap_buf.insert(0, prev_unit)
                    if count_tokens("\n\n".join(overlap_buf)) >= effective_overlap:
                        break
                current_units = [*overlap_buf, unit]
            else:
                current_units.append(unit)

        if current_units:
            chunk_text = "\n\n".join(current_units)
            line_start, line_end = _compute_line_range(chunk_text, page_lines, page.line_start)
            drafts.append(
                ChunkDraft(
                    page_number=page.page_number,
                    chunk_index=chunk_idx,
                    content=chunk_text,
                    token_count=count_tokens(chunk_text),
                    line_start=line_start,
                    line_end=line_end,
                )
            )

    return drafts


def _compute_line_range(
    chunk_text: str, page_lines: list[str], base_line: int | None
) -> tuple[int | None, int | None]:
    if base_line is None or not page_lines:
        return None, None
    first_line = chunk_text.splitlines()[0].strip() if chunk_text.splitlines() else ""
    last_line = chunk_text.splitlines()[-1].strip() if chunk_text.splitlines() else ""
    start_offset = 0
    end_offset = len(page_lines) - 1
    for i, line in enumerate(page_lines):
        if first_line and first_line in line:
            start_offset = i
            break
    for i in range(start_offset, len(page_lines)):
        if last_line and last_line in page_lines[i]:
            end_offset = i
            break
    return base_line + start_offset, base_line + max(start_offset, end_offset)
