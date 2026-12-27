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


def test_raw_upload_endpoint_rejects_nonlocal_without_token(monkeypatch):
    monkeypatch.delenv("HOSHI_INGEST_TOKEN", raising=False)
    app = create_app({"TESTING": True})
    response = app.test_client().post(
        "/api/files/parse",
        data=b"hello",
        headers={"X-Filename": "sample.txt"},
        environ_base={"REMOTE_ADDR": "203.0.113.10"},
    )
    assert response.status_code == 403



def test_raw_upload_endpoint_rejects_untrusted_browser_origins():
    app = create_app({"TESTING": True})
    response = app.test_client().post(
        "/api/files/parse",
        data=b"hello",
        headers={"Origin": "https://attacker.example", "X-Filename": "sample.txt"},
    )
    assert response.status_code == 403
