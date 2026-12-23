from __future__ import annotations

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from hoshi.app import create_app
from hoshi.capsule_auth import sign_almanac_capsule
from hoshi.cuc_runes import build_almanac_capsule, verify_almanac_capsule


def keypair():
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return private_key, public_key


def capsule():
    return build_almanac_capsule({
        "framework_id": "FR-TEST-001",
        "name": "Authenticity test",
        "bed": "CORE",
        "almanac_shelfmark": "ALMANAC::TEST",
        "status": "seed",
        "one_line_invariant": "A digest is not an identity proof.",
        "return_phrase": "Return to evidence.",
    })


def test_valid_ed25519_signature_and_digest_are_both_required():
    private_key, public_key = keypair()
    signed = sign_almanac_capsule(capsule(), key_id="test-authority-1", private_key=private_key)

    verdict = verify_almanac_capsule(
        signed, trusted_public_keys={"test-authority-1": public_key}
    )

    assert verdict["admissible"] is True
    assert verdict["authenticity"]["verified"] is True
    assert verdict["authenticity"]["key_id"] == "test-authority-1"


def test_unsigned_capsule_fails_closed():
    verdict = verify_almanac_capsule(capsule(), trusted_public_keys={})
    assert verdict["admissible"] is False
    assert verdict["reason"] == "SIGNATURE_REQUIRED"


def test_unknown_signer_fails_closed():
    private_key, _ = keypair()
    signed = sign_almanac_capsule(capsule(), key_id="unknown", private_key=private_key)

    verdict = verify_almanac_capsule(signed, trusted_public_keys={})
    assert verdict["admissible"] is False
    assert verdict["reason"] == "UNTRUSTED_SIGNER_KEY"


def test_payload_tampering_invalidates_content_digest():
    private_key, public_key = keypair()
    signed = sign_almanac_capsule(capsule(), key_id="trusted", private_key=private_key)
    signed["payload"]["name"] = "Tampered name"

    verdict = verify_almanac_capsule(signed, trusted_public_keys={"trusted": public_key})
    assert verdict["admissible"] is False
    assert verdict["reason"] == "TAMPER_DETECTED_SHA256_MISMATCH"


def test_signature_tampering_fails_even_when_content_digest_is_valid():
    private_key, public_key = keypair()
    signed = sign_almanac_capsule(capsule(), key_id="trusted", private_key=private_key)
    signed["authenticity"]["signature"] = "A" * 88

    verdict = verify_almanac_capsule(signed, trusted_public_keys={"trusted": public_key})
    assert verdict["admissible"] is False
    assert verdict["reason"] in {"SIGNATURE_MISMATCH", "INVALID_SIGNATURE_ENVELOPE"}


def test_self_asserted_key_material_is_not_trusted():
    private_key, _ = keypair()
    signed = sign_almanac_capsule(capsule(), key_id="self-asserted", private_key=private_key)
    signed["public_key"] = "attacker-controlled"

    verdict = verify_almanac_capsule(signed, trusted_public_keys={})
    assert verdict["admissible"] is False
    assert verdict["reason"] == "UNTRUSTED_SIGNER_KEY"


def test_import_endpoint_quarantines_unsigned_capsules_by_default():
    app = create_app({"TESTING": True})
    response = app.test_client().post("/api/capsule/import", json=capsule())

    assert response.status_code == 422
    assert response.get_json()["status"] == "quarantined"
    assert response.get_json()["verification"]["reason"] == "SIGNATURE_REQUIRED"


def test_export_endpoint_signs_capsule_and_import_accepts_configured_trust(monkeypatch):
    import hoshi.app as app_module

    private_key, public_key = keypair()
    seed = {
        "framework_id": "FR-EXPORT-001",
        "name": "Export round trip",
        "bed": "CORE",
        "almanac_shelfmark": "ALMANAC::EXPORT",
        "status": "seed",
        "one_line_invariant": "Exports must be authenticated.",
        "return_phrase": "Return to evidence.",
    }
    monkeypatch.setattr(app_module, "water_framework", lambda *_args, **_kwargs: seed)
    app = create_app({
        "TESTING": True,
        "HOSHI_CAPSULE_SIGNING_KEY": private_key,
        "HOSHI_CAPSULE_SIGNING_KEY_ID": "export-authority",
        "HOSHI_TRUSTED_CAPSULE_KEYS": {"export-authority": public_key},
    })
    client = app.test_client()

    exported = client.get("/api/capsule/export/FR-EXPORT-001")
    assert exported.status_code == 200
    signed_capsule = exported.get_json()
    assert signed_capsule["authenticity"]["key_id"] == "export-authority"

    verdict = verify_almanac_capsule(
        signed_capsule,
        trusted_public_keys={"export-authority": public_key},
    )
    assert verdict["admissible"] is True


def test_export_endpoint_fails_closed_without_signing_configuration(monkeypatch):
    import hoshi.app as app_module

    monkeypatch.setattr(
        app_module,
        "water_framework",
        lambda *_args, **_kwargs: {
            "framework_id": "FR-UNSIGNED-001",
            "name": "Unsigned export",
            "bed": "CORE",
            "one_line_invariant": "No implicit signing.",
        },
    )
    app = create_app({"TESTING": True})
    response = app.test_client().get("/api/capsule/export/FR-UNSIGNED-001")
    assert response.status_code == 503
    assert "signing key configuration is missing" in response.get_json()["error"]
