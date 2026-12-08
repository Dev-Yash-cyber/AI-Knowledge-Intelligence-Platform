"""Document validation and page-preserving text extraction for PDF, DOCX, and TXT."""

import asyncio
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.core.config import get_settings
from app.core.errors import ValidationAppError

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
EXTENSION_MIME_MAP = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
}


class NonRetryableExtractionError(Exception):
    """Raised for unsupported or scanned documents where retries will not help."""


@dataclass(frozen=True, slots=True)
class ExtractedPage:
    """Extracted text segment bound to an exact 1-based page number."""

    page_number: int
    text: str
    line_start: int | None = None
    line_end: int | None = None


def validate_upload_bytes(
    *, filename: str, data: bytes, max_size_bytes: int
) -> tuple[str, str, str]:
    """Validate filename extension, size, and binary/text signature."""
    clean_name = Path(filename).name.strip()
    if not clean_name:
        raise ValidationAppError("Filename must not be empty.")
    ext = Path(clean_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationAppError("Only PDF, DOCX, and TXT files are supported.")
    if len(data) == 0:
        raise ValidationAppError("Uploaded file is empty.")
    if len(data) > max_size_bytes:
        raise ValidationAppError(
            f"File exceeds maximum allowed size of {max_size_bytes // (1024 * 1024)} MB."
        )

    if ext == ".pdf":
        if not data.lstrip().startswith(b"%PDF-"):
            raise ValidationAppError("File content does not match PDF format.")
    elif ext == ".docx":
        try:
            with zipfile.ZipFile(BytesIO(data)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise ValidationAppError("Invalid DOCX archive: missing word/document.xml.")
        except zipfile.BadZipFile as exc:
            raise ValidationAppError("File content is not a valid DOCX archive.") from exc
    elif ext == ".txt":
        if b"\x00" in data:
            raise ValidationAppError("TXT file appears to contain binary NUL bytes.")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        if not text.strip():
            raise ValidationAppError("Uploaded TXT file contains no readable text.")

    return clean_name, ext, EXTENSION_MIME_MAP[ext]


def extract_pdf_pages(data: bytes) -> list[ExtractedPage]:
    """Extract per-page text from PDF; reject scanned image-only PDFs clearly."""
    try:
        reader = PdfReader(BytesIO(data))
    except Exception as exc:
        raise NonRetryableExtractionError("Unable to parse PDF structure.") from exc

    if len(reader.pages) == 0:
        raise NonRetryableExtractionError("PDF contains zero pages.")

    pages: list[ExtractedPage] = []
    total_chars = 0
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        total_chars += len("".join(text.split()))
        pages.append(ExtractedPage(page_number=idx, text=text))

    if total_chars < 15:
        raise NonRetryableExtractionError(
            "Scanned PDFs without embedded text are not supported (OCR is disabled in v1)."
        )
    return pages


def _convert_docx_to_pdf_via_libreoffice(data: bytes, soffice_bin: str) -> bytes | None:
    if shutil.which(soffice_bin) is None:
        return None
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        in_path = tmp_path / "input.docx"
        in_path.write_bytes(data)
        proc = subprocess.run(
            [
                soffice_bin,
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(tmp_path),
                str(in_path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        pdf_path = tmp_path / "input.pdf"
        if proc.returncode != 0 or not pdf_path.exists():
            return None
        return pdf_path.read_bytes()


def _extract_docx_pages_fallback(data: bytes) -> list[ExtractedPage]:
    """Fallback when LibreOffice is unavailable: respect explicit page breaks in DOCX XML."""
    doc = DocxDocument(BytesIO(data))
    pages_text: list[list[str]] = [[]]
    for para in doc.paragraphs:
        xml_str = para._element.xml
        has_break = 'w:type="page"' in xml_str or "lastRenderedPageBreak" in xml_str
        text = para.text.strip()
        if has_break and pages_text[-1]:
            pages_text.append([])
        if text:
            pages_text[-1].append(text)

    for table in doc.tables:
        for row in table.rows:
            row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_txt:
                pages_text[-1].append(row_txt)

    pages: list[ExtractedPage] = []
    for idx, lines in enumerate(pages_text, start=1):
        joined = "\n".join(lines).strip()
        if joined:
            pages.append(ExtractedPage(page_number=idx, text=joined))

    if not pages:
        raise NonRetryableExtractionError("DOCX file contains no extractable text.")
    return pages


def extract_docx_pages(data: bytes, soffice_bin: str) -> list[ExtractedPage]:
    """Convert DOCX via headless LibreOffice to PDF for pagination, with XML page-break fallback."""
    pdf_bytes = _convert_docx_to_pdf_via_libreoffice(data, soffice_bin)
    if pdf_bytes is not None:
        return extract_pdf_pages(pdf_bytes)
    return _extract_docx_pages_fallback(data)


def extract_txt_pages(data: bytes) -> list[ExtractedPage]:
    """Extract TXT splitting on form feeds if present, otherwise page 1 with line ranges."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")

    if "\f" in text:
        segments = text.split("\f")
        pages: list[ExtractedPage] = []
        line_cursor = 1
        for idx, segment in enumerate(segments, start=1):
            line_count = max(1, segment.count("\n") + 1)
            cleaned = segment.strip()
            if cleaned:
                pages.append(
                    ExtractedPage(
                        page_number=idx,
                        text=cleaned,
                        line_start=line_cursor,
                        line_end=line_cursor + line_count - 1,
                    )
                )
            line_cursor += line_count
        if not pages:
            raise NonRetryableExtractionError("TXT file contains no readable text.")
        return pages

    lines = text.splitlines()
    return [
        ExtractedPage(
            page_number=1,
            text=text.strip(),
            line_start=1,
            line_end=max(1, len(lines)),
        )
    ]


async def extract_pages(file_ext: str, data: bytes) -> list[ExtractedPage]:
    """Dispatch extraction by file extension in worker thread."""
    settings = get_settings()
    if file_ext == ".pdf":
        return await asyncio.to_thread(extract_pdf_pages, data)
    if file_ext == ".docx":
        return await asyncio.to_thread(extract_docx_pages, data, settings.libreoffice_bin)
    if file_ext == ".txt":
        return await asyncio.to_thread(extract_txt_pages, data)
    raise NonRetryableExtractionError(f"Unsupported file extension: {file_ext}")
