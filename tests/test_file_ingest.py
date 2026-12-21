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
