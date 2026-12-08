"""Unit tests for file validation and PDF/DOCX/TXT page extraction."""

from io import BytesIO

import pytest
from docx import Document as DocxDocument
from reportlab.pdfgen import canvas

from app.core.errors import ValidationAppError
from app.services.extraction_service import (
    NonRetryableExtractionError,
    extract_docx_pages,
    extract_pdf_pages,
    extract_txt_pages,
    validate_upload_bytes,
)


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf)
    for text in page_texts:
        if text:
            c.drawString(72, 720, text)
        c.showPage()
    c.save()
    return buf.getvalue()


def test_validate_upload_rejects_bad_extensions_and_spoofed_bytes() -> None:
    with pytest.raises(ValidationAppError):
        validate_upload_bytes(filename="malware.exe", data=b"MZ123", max_size_bytes=1024 * 1024)

    with pytest.raises(ValidationAppError):
        validate_upload_bytes(filename="fake.pdf", data=b"NOT A PDF", max_size_bytes=1024 * 1024)

    with pytest.raises(ValidationAppError):
        validate_upload_bytes(
            filename="binary.txt", data=b"hello\x00world", max_size_bytes=1024 * 1024
        )


def test_pdf_extraction_preserves_pages_and_rejects_scanned() -> None:
    pdf_bytes = _make_pdf_bytes(
        ["First page financial report summary.", "Second page compliance controls."]
    )
    pages = extract_pdf_pages(pdf_bytes)
    assert len(pages) == 2
    assert pages[0].page_number == 1
    assert "First page financial report summary." in pages[0].text
    assert pages[1].page_number == 2
    assert "Second page compliance controls." in pages[1].text

    scanned_pdf = _make_pdf_bytes(["", ""])
    with pytest.raises(NonRetryableExtractionError, match="Scanned PDFs"):
        extract_pdf_pages(scanned_pdf)


def test_docx_extraction_preserves_explicit_page_breaks() -> None:
    doc = DocxDocument()
    doc.add_paragraph("DOCX page one introduction.")
    doc.add_page_break()
    doc.add_paragraph("DOCX page two appendix.")
    buf = BytesIO()
    doc.save(buf)

    pages = extract_docx_pages(buf.getvalue(), soffice_bin="nonexistent-soffice-binary")
    assert len(pages) == 2
    assert pages[0].page_number == 1
    assert "introduction" in pages[0].text
    assert pages[1].page_number == 2
    assert "appendix" in pages[1].text


def test_txt_extraction_handles_form_feeds_and_single_page_line_ranges() -> None:
    ff_txt = b"Alpha line\nBeta line\fGamma line"
    ff_pages = extract_txt_pages(ff_txt)
    assert len(ff_pages) == 2
    assert ff_pages[0].page_number == 1
    assert ff_pages[0].line_start == 1
    assert ff_pages[1].page_number == 2
    assert ff_pages[1].line_start == 3

    plain_pages = extract_txt_pages(b"Line one\nLine two\nLine three")
    assert len(plain_pages) == 1
    assert plain_pages[0].page_number == 1
    assert plain_pages[0].line_start == 1
    assert plain_pages[0].line_end == 3
