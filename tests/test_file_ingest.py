from __future__ import annotations

import io
import zipfile

import pytest

from hoshi.file_ingest import IngestError, process_file


def test_streamed_text_parse_returns_digest_and_untrusted_status():
    payload = b"alpha\nbeta\n"
    result = process_file(io.BytesIO(payload), "notes.txt")
    assert result["status"] == "parsed"
    assert result["size_bytes"] == len(payload)
    assert result["sha256"] == __import__("hashlib").sha256(payload).hexdigest()
    assert "alpha" in result["preview"]
    assert result["trust_status"] == "UNTRUSTED_INPUT_PENDING_REVIEW"
    assert result["persisted"] is False


def test_json_is_parsed_with_streaming_parser():
    result = process_file(io.BytesIO(b'{"claim":"unverified","count":2}'), "claims.json")
    assert result["files"][0]["parser"] == "ijson-stream"
    assert "unverified" in result["preview"]


def test_zip_extracts_and_parses_supported_members():
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zipped:
        zipped.writestr("docs/readme.md", "# Archive\nEvidence is pending.")
        zipped.writestr("data/rows.csv", "id,value\n1,alpha\n")
    archive.seek(0)
    result = process_file(archive, "bundle.zip")
    assert result["format"] == "zip"
    assert len(result["files"]) == 2
    assert all(item["status"] == "parsed" for item in result["files"])
    assert "Evidence is pending." in result["preview"]


def test_zip_path_traversal_is_rejected():
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("../outside.txt", "must not escape")
    archive.seek(0)
    with pytest.raises(IngestError, match="unsafe path"):
        process_file(archive, "hostile.zip")


def test_upload_limit_is_enforced_during_streaming():
    with pytest.raises(IngestError, match="size limit"):
        process_file(io.BytesIO(b"12345"), "large.txt", max_upload_bytes=4)


def test_unsupported_and_empty_uploads_are_rejected():
    with pytest.raises(IngestError, match="Unsupported"):
        process_file(io.BytesIO(b"data"), "payload.exe")
    with pytest.raises(IngestError, match="Empty"):
        process_file(io.BytesIO(b""), "empty.txt")



def test_xml_uses_hardened_streaming_parser():
    result = process_file(io.BytesIO(b"<root><item>alpha</item></root>"), "records.xml")
    assert result["files"][0]["parser"] == "defusedxml-stream"
    assert "alpha" in result["preview"]


def test_pdf_and_docx_formats_are_recognized():
    from pypdf import PdfWriter
    from docx import Document

    pdf_buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(pdf_buffer)
    pdf_buffer.seek(0)
    pdf_result = process_file(pdf_buffer, "blank.pdf")
    assert pdf_result["files"][0]["parser"] == "pypdf"

    docx_buffer = io.BytesIO()
    document = Document()
    document.add_paragraph("DOCX extraction test")
    document.save(docx_buffer)
    docx_buffer.seek(0)
    docx_result = process_file(docx_buffer, "sample.docx")
    assert docx_result["files"][0]["parser"] == "python-docx"
    assert "DOCX extraction test" in docx_result["preview"]



def test_preview_is_bounded_and_reports_truncation():
    result = process_file(io.BytesIO(b"x" * 100_001), "large-preview.txt")
    assert len(result["preview"]) == 100_000
    assert result["preview_truncated"] is True
