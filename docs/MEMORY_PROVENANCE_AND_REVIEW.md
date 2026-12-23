# Hoshi Memory Provenance and Epistemic Lifecycle

## Purpose

A memory record is an archived item, not automatically a verified fact. Ingestion, source authenticity, evidence verification, epistemic classification, review, and promotion are separate operations. The lifecycle preserves those distinctions rather than treating memory strength or repetition as proof.

## Lifecycle fields

Each `memory_entries` row now carries:

- `source_type` and `source_ref`: where the record entered the archive.
- `source_authentication_status`: `unknown`, `authenticated`, `unauthenticated`, or `not_applicable`.
- `evidence_refs_json`: references to material used during review.
- `verification_status`: `unverified`, `in_review`, `verified`, `rejected`, or `not_applicable`.
- `knowledge_status`: `unclassified`, `unknown`, `hypothesis`, `provisional`, `supported`, `established`, `disputed`, `refuted`, or `opinion`.
- `review_state`: `unreviewed`, `in_review`, `reviewed`, `approved`, or `rejected`.
- `promotion_state`: `candidate`, `active`, `superseded`, `quarantined`, or `rejected`.

Newly ingested memories default to unverified, unclassified, unreviewed candidates. The ingestion path does not promote a record, even when it is assigned a high anchor or stability score.

## Promotion invariant

A memory can become `active` only when all of the following are true:

1. Review state is `approved`.
2. Verification status is `verified`.
3. Knowledge status is `supported` or `established`.
4. At least one evidence reference is recorded.

Verification itself requires at least one evidence reference. These rules are minimum database lifecycle invariants; they do not establish that the evidence is methodologically sufficient or that a reviewer is competent.

## Event history

Every ingestion appends a row to `memory_provenance_events`. Every review decision appends a row to `memory_review_events`, preserving the prior and new verification, knowledge, review, and promotion states.

Deduplicated ingestion adds provenance and evidence references to the existing memory rather than silently replacing its source history.

## Steward authorization boundary

`record_memory_review` is a persistence primitive. It records the actor identifier and rationale but does not authenticate the caller or prove that the named actor held authority. Any API or service that exposes it must enforce steward authorization before calling it. This repository change deliberately does not add an unauthenticated review endpoint.

## Legacy migration

Existing rows are retained. They are migrated as `legacy_import`, `unknown` source authentication, `unverified`, `unclassified`, `unreviewed`, and `candidate`. No historical memory is automatically promoted or reinterpreted as established knowledge.
