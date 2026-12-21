"""Ed25519 authenticity for Hoshi Almanac capsules."""
from __future__ import annotations
import base64
import binascii
import json
from typing import Any, Dict, Mapping
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

AUTHENTICITY_FIELD = "authenticity"
SIGNATURE_ALGORITHM = "Ed25519"

def _decode_key(value: Any, expected_length: int) -> bytes:
    if isinstance(value, bytes):
        raw = value
    elif isinstance(value, str):
        try:
            raw = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("Key must be base64-encoded raw Ed25519 bytes") from exc
    else:
        raise ValueError("Key must be raw bytes or a base64 string")
    if len(raw) != expected_length:
        raise ValueError(f"Ed25519 key must contain exactly {expected_length} bytes")
    return raw

def capsule_signing_bytes(capsule: Mapping[str, Any]) -> bytes:
    authenticity = capsule.get(AUTHENTICITY_FIELD)
    if not isinstance(authenticity, Mapping):
        raise ValueError("Missing authenticity metadata")
    key_id = authenticity.get("key_id")
    algorithm = authenticity.get("algorithm")
    if not isinstance(key_id, str) or not key_id.strip():
        raise ValueError("Missing signer key_id")
    if algorithm != SIGNATURE_ALGORITHM:
        raise ValueError("Unsupported signature algorithm")
    signed = {
        "schema": capsule.get("schema"),
        "origin_node": capsule.get("origin_node"),
        "exported_at": capsule.get("exported_at"),
        "rune_sig": capsule.get("rune_sig"),
        "parent_sigillum_sha256": capsule.get("parent_sigillum_sha256"),
        "payload": capsule.get("payload"),
        "authenticity": {"algorithm": algorithm, "key_id": key_id},
    }
    return json.dumps(signed, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")

def sign_almanac_capsule(capsule: Mapping[str, Any], *, key_id: str, private_key: Any) -> Dict[str, Any]:
    if not isinstance(key_id, str) or not key_id.strip():
        raise ValueError("key_id must be a non-empty string")
    signer = private_key if isinstance(private_key, Ed25519PrivateKey) else Ed25519PrivateKey.from_private_bytes(_decode_key(private_key, 32))
    signed = dict(capsule)
    signed[AUTHENTICITY_FIELD] = {"algorithm": SIGNATURE_ALGORITHM, "key_id": key_id, "signature": ""}
    signed[AUTHENTICITY_FIELD]["signature"] = base64.b64encode(signer.sign(capsule_signing_bytes(signed))).decode("ascii")
    return signed

def verify_capsule_signature(capsule: Mapping[str, Any], *, trusted_public_keys: Mapping[str, Any], required: bool = True) -> Dict[str, Any]:
    metadata = capsule.get(AUTHENTICITY_FIELD)
    if metadata is None and not required:
        return {"verified": False, "reason": "SIGNATURE_NOT_PRESENT", "key_id": None}
    if not isinstance(metadata, Mapping):
        return {"verified": False, "reason": "SIGNATURE_REQUIRED", "key_id": None}
    key_id = metadata.get("key_id")
    if not isinstance(key_id, str) or not key_id.strip():
        return {"verified": False, "reason": "INVALID_SIGNER_KEY_ID", "key_id": None}
    if metadata.get("algorithm") != SIGNATURE_ALGORITHM:
        return {"verified": False, "reason": "UNSUPPORTED_SIGNATURE_ALGORITHM", "key_id": key_id}
    if key_id not in trusted_public_keys:
        return {"verified": False, "reason": "UNTRUSTED_SIGNER_KEY", "key_id": key_id}
    try:
        signature = base64.b64decode(metadata.get("signature", ""), validate=True)
        if len(signature) != 64:
            raise ValueError("Ed25519 signature must contain exactly 64 bytes")
        public_key = Ed25519PublicKey.from_public_bytes(_decode_key(trusted_public_keys[key_id], 32))
        public_key.verify(signature, capsule_signing_bytes(capsule))
    except InvalidSignature:
        return {"verified": False, "reason": "SIGNATURE_MISMATCH", "key_id": key_id}
    except (ValueError, TypeError, binascii.Error):
        return {"verified": False, "reason": "INVALID_SIGNATURE_ENVELOPE", "key_id": key_id}
    return {"verified": True, "reason": "ED25519_SIGNATURE_VERIFIED", "key_id": key_id}
