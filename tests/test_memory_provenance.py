from __future__ import annotations

import json
import sqlite3

import pytest

from hoshi.db import (
    init_db,
    recent_memories,
    recent_memory_provenance_events,
    recent_memory_review_events,
    record_memory_review,
)
from hoshi.router import insert_memory


def test_ingested_memory_retains_source_and_starts_unreviewed(tmp_path):
    db_path = tmp_path / "memory.sqlite"
    init_db(db_path)

    memory_id = insert_memory(
        text="A provisional claim from a user conversation.",
        memory_kind="reflection",
        role_mode="reflective",
        anchor_strength=0.7,
        stability_weight=0.6,
        drift_risk=0.2,
        source_type="conversation_input",
        source_ref="conversation:local",
        provenance={"intent": "memory"},
        db_path=db_path,
    )

    memory = recent_memories(limit=1, db_path=db_path)[0]
    assert memory["id"] == memory_id
    assert memory["source_type"] == "conversation_input"
    assert memory["source_ref"] == "conversation:local"
    assert memory["source_authentication_status"] == "unknown"
    assert memory["verification_status"] == "unverified"
    assert memory["knowledge_status"] == "unclassified"
    assert memory["review_state"] == "unreviewed"
    assert memory["promotion_state"] == "candidate"
    assert memory["evidence_refs"] == []
    assert recent_memory_provenance_events(memory_id, db_path=db_path)[0]["event_type"] == "SOURCE_INGESTED"


def test_memory_cannot_be_promoted_without_verified_evidence(tmp_path):
    db_path = tmp_path / "promotion.sqlite"
    init_db(db_path)
    memory_id = insert_memory(
        "Unverified proposition",
        "reflection",
        "reflective",
        0.5,
        0.5,
        0.1,
        db_path=db_path,
    )

    with pytest.raises(ValueError, match="VERIFIED_MEMORY_REQUIRES_EVIDENCE_REFERENCE"):
        record_memory_review(
            memory_id,
            actor="steward:test",
            rationale="Attempted promotion without evidence.",
            verification_status="verified",
            knowledge_status="established",
            review_state="approved",
            promotion_state="active",
            db_path=db_path,
        )

    memory = recent_memories(limit=1, db_path=db_path)[0]
    assert memory["promotion_state"] == "candidate"
    assert memory["review_state"] == "unreviewed"


def test_review_and_promotion_history_is_explicit_and_append_only(tmp_path):
    db_path = tmp_path / "review-history.sqlite"
    init_db(db_path)
    memory_id = insert_memory(
        "A claim supported by a primary source.",
        "research",
        "researcher",
        0.7,
        0.8,
        0.1,
        source_type="research_ingest",
        source_ref="source:paper-001",
        db_path=db_path,
    )

    record_memory_review(
        memory_id,
        actor="steward:reviewer-1",
        rationale="Initial triage; evidence requires examination.",
        verification_status="in_review",
        knowledge_status="hypothesis",
        review_state="in_review",
        promotion_state="candidate",
        db_path=db_path,
    )
    approved = record_memory_review(
        memory_id,
        actor="steward:reviewer-1",
        rationale="Primary source checked and supports the bounded claim.",
        verification_status="verified",
        knowledge_status="supported",
        review_state="approved",
        promotion_state="active",
        evidence_refs=["https://example.org/paper-001"],
        db_path=db_path,
    )

    assert approved["promotion_state"] == "active"
    assert approved["verification_status"] == "verified"
    assert approved["knowledge_status"] == "supported"
    assert approved["evidence_refs"] == ["https://example.org/paper-001"]

    events = recent_memory_review_events(memory_id, db_path=db_path)
    assert len(events) == 2
    assert events[0]["previous_promotion_state"] == "candidate"
    assert events[0]["promotion_state"] == "active"
    assert events[1]["review_state"] == "in_review"


def test_deduplicated_ingestion_appends_provenance_instead_of_erasing_sources(tmp_path):
    db_path = tmp_path / "dedupe.sqlite"
    init_db(db_path)
    args = dict(
        text="Same canonical memory",
        memory_kind="research",
        role_mode="researcher",
        anchor_strength=0.7,
        stability_weight=0.7,
        drift_risk=0.1,
        dedupe_key="canonical-memory-1",
        db_path=db_path,
    )
    first_id = insert_memory(
        **args,
        source_type="source_a",
        source_ref="ref:a",
        evidence_refs=["evidence:a"],
    )
    second_id = insert_memory(
        **args,
        source_type="source_b",
        source_ref="ref:b",
        evidence_refs=["evidence:b"],
    )

    assert first_id == second_id
    memory = next(item for item in recent_memories(limit=10, db_path=db_path) if item["id"] == first_id)
    assert memory["evidence_refs"] == ["evidence:a", "evidence:b"]
    assert len(memory["provenance"]["ingestion_events"]) == 2
    assert len(recent_memory_provenance_events(first_id, db_path=db_path)) == 2


def test_existing_memory_rows_migrate_as_legacy_unreviewed_records(tmp_path):
    db_path = tmp_path / "legacy.sqlite"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE memory_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                memory_kind TEXT DEFAULT 'reflection',
                role_mode TEXT DEFAULT 'reflective',
                anchor_strength REAL DEFAULT 0.5,
                stability_weight REAL DEFAULT 0.5,
                drift_risk REAL DEFAULT 0.1,
                tags_json TEXT DEFAULT '[]',
                dedupe_key TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            "INSERT INTO memory_entries (text, memory_kind) VALUES (?, ?)",
            ("Legacy memory preserved during migration", "reflection"),
        )
        conn.commit()
    finally:
        conn.close()

    init_db(db_path)
    memory = recent_memories(limit=1, db_path=db_path)[0]
    assert memory["text"] == "Legacy memory preserved during migration"
    assert memory["source_type"] == "legacy_import"
    assert memory["verification_status"] == "unverified"
    assert memory["knowledge_status"] == "unclassified"
    assert memory["review_state"] == "unreviewed"
    assert memory["promotion_state"] == "candidate"


def test_demotion_clears_current_promotion_timestamp_but_keeps_event_history(tmp_path):
    db_path = tmp_path / "demotion.sqlite"
    init_db(db_path)
    memory_id = insert_memory(
        "A supported statement with evidence.",
        "research",
        "researcher",
        0.7,
        0.8,
        0.1,
        db_path=db_path,
    )
    active = record_memory_review(
        memory_id,
        actor="steward:test",
        rationale="Evidence reviewed and accepted.",
        verification_status="verified",
        knowledge_status="supported",
        review_state="approved",
        promotion_state="active",
        evidence_refs=["evidence:one"],
        db_path=db_path,
    )
    assert active["promoted_at"] is not None

    demoted = record_memory_review(
        memory_id,
        actor="steward:test",
        rationale="New review supersedes the prior promotion.",
        verification_status="in_review",
        knowledge_status="disputed",
        review_state="in_review",
        promotion_state="candidate",
        db_path=db_path,
    )
    assert demoted["promoted_at"] is None
    events = recent_memory_review_events(memory_id, db_path=db_path)
    assert len(events) == 2
    assert events[0]["previous_promotion_state"] == "active"
    assert events[0]["promotion_state"] == "candidate"
