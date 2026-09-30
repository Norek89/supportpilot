"""File type detection, text extraction and chunking. Pure functions, no I/O."""

import io
import re
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.modules.knowledge.models import DocumentType

# ~600 tokens per chunk (German averages ~4 characters per token) with ~12% overlap.
TARGET_CHARS = 2400
OVERLAP_CHARS = 300
MIN_CHUNK_CHARS = 10  # drop only near-empty fragments; short facts matter


class UnsupportedFile(Exception):
    pass


class ExtractionError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class PageText:
    page: int | None
    text: str


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    ordinal: int
    content: str
    page: int | None

    @property
    def token_count(self) -> int:
        return max(1, len(self.content) // 4)


def detect_type(data: bytes) -> DocumentType:
    """Decide by content, never by file name or client-supplied MIME type."""
    if data.startswith(b"%PDF-"):
        return DocumentType.PDF
    if b"\x00" in data:
        raise UnsupportedFile("binary content")
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UnsupportedFile("not UTF-8 text") from exc
    return DocumentType.TEXT


def extract(data: bytes, doc_type: DocumentType, *, max_pages: int) -> list[PageText]:
    if doc_type == DocumentType.TEXT:
        return [PageText(page=None, text=normalize(data.decode("utf-8-sig")))]
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("pdf_encrypted")
        if len(reader.pages) > max_pages:
            raise ExtractionError("pdf_too_many_pages")
        pages = [
            PageText(page=number, text=normalize(page.extract_text() or ""))
            for number, page in enumerate(reader.pages, start=1)
        ]
    except PdfReadError as exc:
        raise ExtractionError("pdf_unreadable") from exc
    if not any(p.text for p in pages):
        # Scanned PDFs without a text layer (OCR is not part of the MVP).
        raise ExtractionError("pdf_no_text")
    return pages


def normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _pieces(text: str) -> list[str]:
    """Paragraphs; overly long paragraphs are split at sentence boundaries."""
    pieces: list[str] = []
    for paragraph in (p.strip() for p in text.split("\n\n")):
        if not paragraph:
            continue
        if len(paragraph) <= TARGET_CHARS:
            pieces.append(paragraph)
            continue
        current = ""
        for sentence in _SENTENCE_END.split(paragraph):
            if current and len(current) + len(sentence) + 1 > TARGET_CHARS:
                pieces.append(current)
                current = ""
            while len(sentence) > TARGET_CHARS:  # pathological: no sentence breaks
                pieces.append(sentence[:TARGET_CHARS])
                sentence = sentence[TARGET_CHARS:]
            current = f"{current} {sentence}".strip()
        if current:
            pieces.append(current)
    return pieces


def _overlap_tail(text: str) -> str:
    if len(text) <= OVERLAP_CHARS:
        return text
    tail = text[-OVERLAP_CHARS:]
    boundary = tail.find(" ")
    return tail[boundary + 1 :] if boundary >= 0 else tail


def chunk(pages: list[PageText]) -> list[ChunkDraft]:
    """Greedy paragraph packing up to TARGET_CHARS with a small overlap between chunks."""
    drafts: list[ChunkDraft] = []
    for page in pages:
        current = ""
        for piece in _pieces(page.text):
            if current and len(current) + len(piece) + 2 > TARGET_CHARS:
                drafts.append(ChunkDraft(len(drafts), current, page.page))
                current = f"{_overlap_tail(current)}\n\n{piece}"
            else:
                current = f"{current}\n\n{piece}" if current else piece
        if current:
            drafts.append(ChunkDraft(len(drafts), current, page.page))
    kept = [d for d in drafts if len(d.content) >= MIN_CHUNK_CHARS] or drafts[:1]
    return [ChunkDraft(i, d.content, d.page) for i, d in enumerate(kept)]


def faq_text(question: str, answer: str) -> str:
    return f"Frage: {question.strip()}\nAntwort: {answer.strip()}"
