import io
import os
import re
import subprocess
import tempfile
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import pymupdf
from docx import Document
from PIL import Image
from pptx import Presentation

MAX_UPLOAD = 12 * 1024 * 1024
MAX_PAGES = 80
MAX_CHUNKS = 350
TYPES = {
    ".txt": "text/plain",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


class OcrError(ValueError):
    pass


OCR_LANGUAGE = re.compile(r"[a-z]{3}(?:_[a-z]{3,5})?(?:\+[a-z]{3}(?:_[a-z]{3,5})?){0,2}")


def ocr(data, language):
    if not OCR_LANGUAGE.fullmatch(language):
        raise OcrError("Choose a valid OCR language")
    with Image.open(io.BytesIO(data)) as image:
        if image.width * image.height > 25_000_000:
            raise ValueError("Image is too large for OCR")
        with tempfile.TemporaryDirectory(prefix="study-ocr-") as directory:
            path = Path(directory) / "image.png"
            image.convert("RGB").save(path)
            try:
                result = subprocess.run(
                    ["tesseract", str(path), "stdout", "-l", language],
                    check=True, capture_output=True, timeout=12,
                    env={**os.environ, "OMP_THREAD_LIMIT": "1"},
                )
            except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                raise OcrError(f"OCR with {language} failed. Check the installed language pack and retry.") from exc
    text = result.stdout.decode("utf-8", errors="replace")
    if not text.strip():
        raise OcrError("OCR found no text. Try a clearer scan or a different language.")
    return text


def validate_archive(data):
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 3000 or sum(entry.file_size for entry in entries) > 65 * 1024 * 1024:
                raise ValueError("Office document expands beyond the processing limit")
    except BadZipFile as exc:
        raise ValueError("Invalid Office document") from exc


def extract(name, data, language="eng"):
    mime, chunks, _ = extract_detailed(name, data, language)
    return mime, chunks


def extract_detailed(name, data, language="eng"):
    extension = Path(name).suffix.lower()
    mime = TYPES.get(extension)
    if not mime:
        raise ValueError("Supported formats are TXT, PDF, DOCX, PPTX, PNG, JPG and WebP")
    if not data or len(data) > MAX_UPLOAD:
        raise ValueError("Each file must be between 1 byte and 12 MB")

    warnings = []
    if extension == ".txt":
        sections = [("Text", data.decode("utf-8-sig"))]
    elif extension == ".pdf":
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass or len(pdf) > MAX_PAGES:
                raise ValueError("PDF must be unlocked and contain at most 80 pages")
            sections = []
            scanned_pages = 0
            for index, page in enumerate(pdf):
                text = page.get_text()
                if len(text.strip()) < 12 and page.get_images():
                    scanned_pages += 1
                    if scanned_pages > 12:
                        raise ValueError("A PDF can contain up to 12 scanned pages per upload")
                    try:
                        text = ocr(page.get_pixmap(dpi=180).tobytes("png"), language)
                    except OcrError as error:
                        warnings.append(f"Page {index + 1}: {error}")
                        continue
                sections.append((f"Page {index + 1}", text))
    elif extension in {".docx", ".pptx"}:
        validate_archive(data)
        if extension == ".docx":
            document = Document(io.BytesIO(data))
            sections = [("Paragraphs", "\n".join(p.text for p in document.paragraphs))]
            for index, table in enumerate(document.tables):
                rows = [" | ".join(cell.text for cell in row.cells) for row in table.rows]
                sections.append((f"Table {index + 1}", "\n".join(rows)))
        else:
            slides = Presentation(io.BytesIO(data)).slides
            if len(slides) > MAX_PAGES:
                raise ValueError("A presentation can contain at most 80 slides")
            sections = []
            for index, slide in enumerate(slides):
                lines = [shape.text for shape in slide.shapes if shape.has_text_frame]
                for shape in slide.shapes:
                    if shape.has_table:
                        lines.extend(" | ".join(cell.text for cell in row.cells) for row in shape.table.rows)
                sections.append((f"Slide {index + 1}", "\n".join(lines)))
    else:
        sections = [("Image", ocr(data, language))]

    chunks = []
    for location, text in sections:
        clean = re.sub(r"[\t ]+", " ", text.replace("\x00", "")).strip()
        start = 0
        while start < len(clean):
            stop = min(len(clean), start + 950)
            if stop < len(clean):
                split = clean.rfind(" ", start + 550, stop)
                if split > start:
                    stop = split
            excerpt = clean[start:stop].strip()
            if excerpt:
                chunks.append((location, excerpt))
            if len(chunks) > MAX_CHUNKS:
                raise ValueError("Document exceeds the indexing limit of 350 passages")
            if stop == len(clean):
                break
            start = stop - 120
    if not chunks and warnings:
        raise OcrError(" ".join(warnings[:3]))
    if not chunks:
        raise ValueError("No readable text was found")
    return mime, chunks, warnings
