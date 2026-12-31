# Hoshi Engine — LKI Interoperability Profile v1

**Status:** Proposed integration profile  
**Authority:** Advisory; no production integration or ownership transfer is implied  
**Scope:** Hoshi source intake, provenance, derived records and exchange with Lumen/LKI

## 1. Role

Hoshi is a knowledge discovery and processing component. It may discover sources, ingest and parse material, identify duplicates, retrieve records, and produce derived research artifacts.

Hoshi persistence, scoring, cryptographic integrity, or successful processing does not make a record true, institutionally accepted, or authorized for publication.

The profile builds on existing Hoshi documentation:
- `docs/MEMORY_PROVENANCE_AND_REVIEW.md`
- `docs/capsule-authenticity.md`
- `README.md`
- `ARCHITECTURE.md`

It also consumes the LKI knowledge envelope and artifact interchange proposal, plus the kernel research dossier and claim-ledger contracts where applicable. It does not replace these contracts.

## 2. Preserve the distinctions

Hoshi must preserve separate representations for:

1. Original source bytes or an explicit external source locator.
2. Extracted or normalized text.
3. Parsed metadata and classification.
4. Generated summaries or synthesis.
5. Evidence references and observations.
6. Claims and hypotheses.
7. Verification results.
8. Human review and institutional decisions.

Derived content must link to its inputs and transformation. It must not overwrite or masquerade as the original source.

A SHA-256 digest identifies the specified bytes. A capsule signature authenticates a signer under an externally configured trust registry. Neither establishes truth or institutional authority.

## 3. Exchange bundle target

A future Hoshi export adapter should emit a portable bundle with:

- LKI knowledge record envelope and schema version.
- Stable artifact identity and immutable artifact revision.
- Original payload or explicit locator and retrieval limitations.
- Exact media type and byte length.
- Digest algorithm, digest scope, encoding and value.
- Source capture metadata and provenance.
- Derived artifacts and transformation lineage.
- References to evidence, claims, methods and limitations.
- Hoshi producer/version and export time.
- Optional signature metadata, separate from review authority.

The bundle must preserve existing Hoshi-specific fields. Mapping into LKI fields must be loss-aware; unsupported values are retained in a namespaced extension or explicit limitations rather than silently discarded.

This is an exchange target, not a claim that Hoshi currently emits a fully conformant LKI bundle.

## 4. Intake and export safeguards

- Do not treat a content digest as a source-authentication result.
- Do not accept a trust key supplied by an imported capsule.
- Keep trusted public-key provisioning and rotation outside the untrusted payload.
- Do not infer reviewer identity or authority from the capsule signer.
- Do not promote newly ingested records; retain candidate/unreviewed defaults.
- Preserve source provenance when deduplicating; add source lineage rather than replacing it.
- Keep external locators separate from institutional record identity.
- Keep raw-byte digest and normalized-text digest scopes distinct.
- Make unavailable source bytes and failed retrieval explicit.
- Make export deterministic where practical and record the exact serialization used for any digest.
- Make repeated export/import idempotent; duplicate identity or replay conflicts must be visible.
- A failure to reach Lumen or another optional service must not discard the locally preserved source.

## 5. Lumen consumer expectations

Lumen should receive Hoshi output as an untrusted proposal and apply its own intake boundary:

1. Quarantine.
2. Enforce payload size and media type.
3. Validate supported schema version.
4. Verify digest against the declared byte scope.
5. Resolve references and check provenance.
6. Preserve validation result and limitations.
7. Present the item for human review where required.

Hoshi must not claim that Lumen has accepted, reviewed, or promoted a record merely because an export was generated or delivered.

## 6. Existing lifecycle and security boundaries

The current Hoshi memory provenance document describes separate source authentication, verification, knowledge, review and promotion fields. It also states that the persistence primitive does not authenticate the caller or prove that the named actor held authority. Preserve this limitation in all adapters.

The capsule authenticity document describes Ed25519 verification against a deployment-provisioned trusted-key registry and explicitly separates integrity, signer authentication and truth. Keep that separation.

Do not expose an unauthenticated review endpoint as part of interoperability work. Any API that invokes review persistence must enforce caller authorization outside the persistence primitive.

## 7. Implementation work packages

### HOSHI-LKI-01 — Field mapping
Map current Hoshi source, memory and capsule records to the LKI envelope and artifact interchange fields. Identify loss, ambiguity and unavailable data.

**Acceptance:** A field-by-field mapping table with source code paths, schema versions and explicit unknowns.

### HOSHI-LKI-02 — Portable export fixture
Create a synthetic bundle containing original bytes, extracted text, source provenance, transformation record and digest metadata.

**Acceptance:** Export can be validated offline; original bytes and derived text remain distinguishable; deterministic serialization is documented.

### HOSHI-LKI-03 — Negative exchange tests
Test tampered bytes, mismatched digest scope, malformed envelope, unknown schema version, duplicate/replayed identity, missing source locator, untrusted signer and oversized payload.

**Acceptance:** Invalid cases are rejected or quarantined with explicit reasons; no case silently promotes a record.

### HOSHI-LKI-04 — Lumen round-trip
Exchange a bundle with a pinned Lumen test consumer and restore it independently.

**Acceptance:** Provenance and artifacts survive round-trip; exact producer/consumer commits and results are recorded.

## 8. Not authorized by this profile

- Replacing SQLite or other existing Hoshi stores.
- Making CUCFS a mandatory backend.
- Merging Hoshi into Lumen or the kernel.
- Treating Hoshi as the canonical authority for LKI knowledge status.
- Automatically promoting memories or claims.
- Changing trusted-key registries or access policy.
- Declaring a production API or service integration complete.

**Completion condition:** Hoshi can export a portable, provenance-preserving source bundle that a pinned independent consumer can validate without inheriting Hoshi's trust or authority assumptions.
