from hoshi.app import create_app


def test_raw_upload_endpoint_parses_text_without_archiving(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "upload.db")})
    client = app.test_client()
    response = client.post(
        "/api/files/parse",
        data=b"hello from Hoshi",
        headers={"X-Filename": "sample.txt", "Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["preview"] == "hello from Hoshi"
    assert payload["persisted"] is False
    assert payload["trust_status"] == "UNTRUSTED_INPUT_PENDING_REVIEW"


def test_raw_upload_endpoint_requires_filename():
    app = create_app({"TESTING": True})
    response = app.test_client().post("/api/files/parse", data=b"data")
    assert response.status_code == 400
