from __future__ import annotations

import codecs
import csv
import hashlib
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Dict, List

MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
MAX_EXTRACTED_BYTES = 4 * 1024 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 10_000
MAX_MEMBER_BYTES = 1024 * 1024 * 1024
MAX_COMPRESSION_RATIO = 1_000
MAX_PREVIEW_CHARS = 100_000
CHUNK_SIZE = 1024 * 1024
SUPPORTED = {".zip", ".pdf", ".docx", ".txt", ".md", ".csv", ".json", ".xml"}
STREAMED_FORMAT_LIMIT = 512 * 1024 * 1024


class IngestError(ValueError):
    """A safe, user-correctable ingestion failure."""


class PreviewBuffer(list):
    def __init__(self) -> None:
        super().__init__()
        self.length = 0
        self.truncated = False


def _append(preview: PreviewBuffer, value: Any) -> None:
    if value is None:
        return
    text = str(value)
    remaining = MAX_PREVIEW_CHARS - preview.length
    if len(text) > remaining:
        preview.truncated = True
    if remaining > 0 and text:
        piece = text[:remaining]
        preview.append(piece)
        preview.length += len(piece)


def _parse_text(path: Path, preview: PreviewBuffer) -> Dict[str, Any]:
    count = 0
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_SIZE):
            count += len(chunk)
            _append(preview, decoder.decode(chunk))
    _append(preview, decoder.decode(b"", final=True))
    return {"parser": "utf-8-stream", "bytes_read": count, "status": "parsed"}


def _parse_csv(path: Path, preview: PreviewBuffer) -> Dict[str, Any]:
    rows = 0
    csv.field_size_limit(64 * 1024)
    try:
        with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as stream:
            for row in csv.reader(stream):
                rows += 1
                if rows > 2_000_000:
                    raise IngestError("CSV row limit exceeded (2,000,000).")
                if len(row) > 1_024:
                    raise IngestError("CSV column limit exceeded (1,024).")
                _append(preview, "\t".join(row) + "\n")
    except IngestError:
        raise
    except csv.Error as exc:
        raise IngestError("CSV is malformed or exceeds the field-size limit.") from exc
    return {"parser": "csv", "rows": rows, "status": "parsed"}


def _parse_json(path: Path, preview: PreviewBuffer) -> Dict[str, Any]:
    if path.stat().st_size > STREAMED_FORMAT_LIMIT:
        raise IngestError("JSON parsing is limited to 512 MiB per document.")
    try:
        import ijson
    except ImportError as exc:
        raise IngestError("JSON streaming support is not installed.") from exc
    events = 0
    try:
        with path.open("rb") as stream:
            for prefix, event, value in ijson.parse(stream):
                events += 1
                if events > 5_000_000:
                    raise IngestError("JSON token limit exceeded (5,000,000).")
                if event in {"string", "number", "boolean", "null"}:
                    _append(preview, f"{prefix}: {value}\n")
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError("JSON is malformed or could not be parsed.") from exc
    return {"parser": "ijson-stream", "tokens": events, "status": "parsed"}


def _parse_xml(path: Path, preview: PreviewBuffer) -> Dict[str, Any]:
    if path.stat().st_size > STREAMED_FORMAT_LIMIT:
        raise IngestError("XML parsing is limited to 512 MiB per document.")
    try:
        from defusedxml.ElementTree import iterparse
    except ImportError as exc:
        raise IngestError("Safe XML parsing support is not installed.") from exc
    elements = 0
    try:
        for _, element in iterparse(str(path), events=("end",)):
            elements += 1
            if elements > 5_000_000:
                raise IngestError("XML element limit exceeded (5,000,000).")
            if element.text and element.text.strip():
                _append(preview, element.text.strip() + "\n")
            element.clear()
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError("XML is malformed or contains a prohibited construct.") from exc
    return {"parser": "defusedxml-stream", "elements": elements, "status": "parsed"}


def _parse_pdf(path: Path, preview: PreviewBuffer) -> Dict[str, Any]:
    if path.stat().st_size > STREAMED_FORMAT_LIMIT:
        raise IngestError("PDF parsing is limited to 512 MiB per document.")
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path), strict=False)
        if reader.is_encrypted:
            raise IngestError("Encrypted PDFs are not accepted.")
        pages = 0
        for page in reader.pages:
            pages += 1
            if pages > 100_000:
                raise IngestError("PDF page limit exceeded (100,000).")
            _append(preview, (page.extract_text() or "") + "\n")
        return {"parser": "pypdf", "pages": pages, "status": "parsed"}
    except IngestError:
        raise
    except Exception as exc:
        raise IngestError("PDF could not be parsed.") from exc


def _parse_docx(path: Path, preview: PreviewBuffer) -> Dict[str, Any]:
    if path.stat().st_size > STREAMED_FORMAT_LIMIT:
        raise IngestError("DOCX parsing is limited to 512 MiB per document.")
    try:
        from docx import Document
        document = Document(str(path))
        paragraphs = 0
        for paragraph in document.paragraphs:
            paragraphs += 1
            _append(preview, paragraph.text + "\n")
        tables = 0
        for table in document.tables:
            for row in table.rows:
                tables += 1
                _append(preview, "\t".join(cell.text for cell in row.cells) + "\n")
        return {"parser": "python-docx", "paragraphs": paragraphs, "table_rows": tables, "status": "parsed"}
    except Exception as exc:
        if isinstance(exc, IngestError):
            raise
        raise IngestError("DOCX could not be parsed.") from exc


def _parse_path(path: Path, filename: str, preview: PreviewBuffer) -> Dict[str, Any]:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        return {"parser": "unsupported", "status": "not_parsed"}
    if suffix in {".txt", ".md"}:
        return _parse_text(path, preview)
    if suffix == ".csv":
        return _parse_csv(path, preview)
    if suffix == ".json":
        return _parse_json(path, preview)
    if suffix == ".xml":
        return _parse_xml(path, preview)
    if suffix == ".pdf":
        return _parse_pdf(path, preview)
    if suffix == ".docx":
        return _parse_docx(path, preview)
    return {"parser": "zip-container", "status": "archive"}


def _safe_member_path(root: Path, name: str) -> Path:
    normalized = name.replace("\\", "/")
    candidate = PurePosixPath(normalized)
    if candidate.is_absolute() or not candidate.parts or any(part in {"", ".", ".."} for part in candidate.parts):
        raise IngestError("ZIP contains an unsafe path.")
    if ":" in candidate.parts[0]:
        raise IngestError("ZIP contains a drive-qualified path.")
    target = root.joinpath(*candidate.parts).resolve()
    if root.resolve() not in target.parents:
        raise IngestError("ZIP path escapes extraction directory.")
    return target


def _extract_zip(path: Path, workdir: Path) -> List[Path]:
    extracted: List[Path] = []
    total = 0
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_ARCHIVE_ENTRIES:
                raise IngestError("ZIP entry limit exceeded (10,000).")
            for info in infos:
                target = _safe_member_path(workdir, info.filename)
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    raise IngestError("ZIP symbolic links are not accepted.")
                if info.flag_bits & 0x1:
                    raise IngestError("Encrypted ZIP entries are not accepted.")
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if info.file_size > MAX_MEMBER_BYTES:
                    raise IngestError("A ZIP member exceeds the 1 GiB per-file limit.")
                if info.file_size and info.compress_size == 0:
                    raise IngestError("ZIP entry has an invalid compression size.")
                if info.compress_size and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO:
                    raise IngestError("ZIP compression ratio exceeds the safety limit.")
                total += info.file_size
                if total > MAX_EXTRACTED_BYTES:
                    raise IngestError("ZIP expanded-size limit exceeded (4 GiB).")
                target.parent.mkdir(parents=True, exist_ok=True)
                written = 0
                with archive.open(info, "r") as source, target.open("xb") as destination:
                    while chunk := source.read(CHUNK_SIZE):
                        written += len(chunk)
                        if written > info.file_size or written > MAX_MEMBER_BYTES:
                            raise IngestError("ZIP member expanded beyond its declared size.")
                        destination.write(chunk)
                if written != info.file_size:
                    raise IngestError("ZIP member size did not match its directory record.")
                extracted.append(target)
    except IngestError:
        raise
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise IngestError("ZIP archive is corrupt or could not be extracted.") from exc
    return extracted


def _process_staged(upload: Path, safe_name: str, size: int, digest_hex: str) -> Dict[str, Any]:
    suffix = Path(safe_name).suffix.lower()
    preview = PreviewBuffer()
    file_results: List[Dict[str, Any]] = []
    if suffix == ".zip":
        with tempfile.TemporaryDirectory(prefix="file-extract-") as temporary:
            extraction = Path(temporary)
            members = _extract_zip(upload, extraction)
            for member in members:
                relative = member.relative_to(extraction).as_posix()
                if preview.length >= MAX_PREVIEW_CHARS:
                    preview.truncated = True
                    details = {"parser": "preview-limit", "status": "not_parsed"}
                else:
                    details = _parse_path(member, relative, preview)
                file_results.append({"path": relative, "size_bytes": member.stat().st_size, **details})
        result_format = "zip"
    else:
        details = _parse_path(upload, safe_name, preview)
        file_results.append({"path": safe_name, "size_bytes": size, **details})
        result_format = suffix.lstrip(".")
    return {
        "status": "parsed",
        "filename": safe_name,
        "format": result_format,
        "size_bytes": size,
        "sha256": digest_hex,
        "files": file_results,
        "preview": "".join(preview),
        "preview_truncated": preview.truncated,
        "trust_status": "UNTRUSTED_INPUT_PENDING_REVIEW",
        "persisted": False,
    }


def process_file_path(path: Path, filename: str, *, max_upload_bytes: int = MAX_UPLOAD_BYTES) -> Dict[str, Any]:
    """Process an already-staged path without making a second full-size copy."""
    safe_name = Path(filename or "upload.bin").name.replace("\\", "_")
    suffix = Path(safe_name).suffix.lower()
    if suffix not in SUPPORTED:
        raise IngestError("Unsupported file type. Accepted: ZIP, PDF, DOCX, TXT, MD, CSV, JSON, XML.")
    size = path.stat().st_size
    if size == 0:
        raise IngestError("Empty uploads are not accepted.")
    if size > max_upload_bytes:
        raise IngestError("Upload exceeds the 2 GiB file-size limit.")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK_SIZE):
            digest.update(chunk)
    return _process_staged(path, safe_name, size, digest.hexdigest())


def process_file(source: BinaryIO, filename: str, *, max_upload_bytes: int = MAX_UPLOAD_BYTES) -> Dict[str, Any]:
    """Stream, hash, parse, and safely extract one untrusted upload.

    Temporary source and extracted files are deleted before return. The
    preview is bounded and does not assert evidence quality or authenticity.
    """
    safe_name = Path(filename or "upload.bin").name.replace("\\", "_")
    suffix = Path(safe_name).suffix.lower()
    if suffix not in SUPPORTED:
        raise IngestError("Unsupported file type. Accepted: ZIP, PDF, DOCX, TXT, MD, CSV, JSON, XML.")
    digest = hashlib.sha256()
    size = 0
    with tempfile.TemporaryDirectory(prefix="file-ingest-") as temporary:
        upload = Path(temporary) / ("source" + suffix)
        with upload.open("xb") as destination:
            while chunk := source.read(CHUNK_SIZE):
                size += len(chunk)
                if size > max_upload_bytes:
                    raise IngestError("Upload exceeds the 2 GiB file-size limit.")
                digest.update(chunk)
                destination.write(chunk)
        if size == 0:
            raise IngestError("Empty uploads are not accepted.")
        return _process_staged(upload, safe_name, size, digest.hexdigest())
