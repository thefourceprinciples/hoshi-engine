# Hoshi capsule authenticity (Ed25519)

## Security boundary

The capsule `sigillum_sha256` is a content-integrity digest. It detects changes to
the canonical capsule payload, but it does not identify or authenticate the
publisher. Hoshi therefore requires a separate Ed25519 signature before an
Almanac capsule can be accepted by `POST /api/capsule/import`.

The signature covers the capsule schema, origin node, export timestamp, rune
signature, parent digest, payload, signature algorithm, and signer key ID.
The signature bytes themselves are excluded from the signed representation.

## Trust registry

Hoshi does not trust public keys supplied by a capsule. The application caller
must provision a trusted key registry through Flask configuration:

```python
app = create_app({
    "HOSHI_TRUSTED_CAPSULE_KEYS": {
        "publisher-key-2026-01": bytes.fromhex("<64 hexadecimal characters>")
    }
})
```

Each value must be the raw 32-byte Ed25519 public key or its base64 encoding.
Key IDs are deployment-controlled identifiers. An unknown key ID is rejected.
An empty or missing registry rejects every capsule import. Do not put private
keys in Flask configuration, the repository, a capsule, or client-side code.

## Signing

The signing helper accepts an Ed25519 private-key object or raw 32-byte private
key bytes (base64 is also accepted):

```python
from hoshi.capsule_auth import sign_almanac_capsule

signed_capsule = sign_almanac_capsule(
    capsule,
    key_id="publisher-key-2026-01",
    private_key=publisher_private_key,
)
```

Private keys must be generated and held by the publisher in a separate secure
environment. Hoshi's verifier only needs the corresponding trusted public key.

## Fail-closed behavior and limitations

- Missing signatures, unsupported algorithms, unknown key IDs, malformed
  envelopes, and invalid signatures are rejected.
- The capsule's own fields cannot add a key to the trust registry.
- SHA-256 and Ed25519 establish integrity and possession of a trusted signing
  key; they do not establish that the publisher's claims are true.
- Trust in the key-to-publisher mapping, key issuance, rotation, and revocation
  remains an external governance responsibility.
- This PR adds verification and signing primitives. It does not yet provide a
  production key-management service or automatically sign Hoshi exports.
