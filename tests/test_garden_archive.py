from __future__ import annotations

from pathlib import Path
import sqlite3

import pytest

from hoshi.db import init_db
from hoshi.garden import plant_seed, update_stage, water_framework
from hoshi.garden_archive import (
    append_growth_event,
    build_garden_graph,
    init_garden_archive_db,
    list_growth_events,
    list_relationships,
    propose_relationship,
    list_relationship_events,
    request_observation_review,
    review_relationship,
)


def _plant(db_file: Path, code: str, name: str):
    return plant_seed(
        code,
        name,
        f"Test invariant for {name}.",
        bed="TEST",
        db_path=db_file,
    )


def test_plant_and_water_append_immutable_growth_events(tmp_path: Path):
    db_file = tmp_path / "garden_archive.db"
    init_db(db_file)

    _plant(db_file, "FR-801", "First specimen")
    planted_events = list_growth_events("FR-801", db_path=db_file)
    assert [event["event_type"] for event in planted_events] == ["planted_or_replanted"]
    first_snapshot = planted_events[0]["snapshot"]
    assert first_snapshot["status"] == "seed"

    water_framework("FR-801", level=2, increment=True, db_path=db_file)
    events = list_growth_events("FR-801", db_path=db_file)
    assert [event["event_type"] for event in events] == ["planted_or_replanted", "watered"]
    assert events[0]["snapshot"] == first_snapshot
    assert len(events[1]["snapshot_sha256"]) == 64
    assert events[1]["snapshot"]["water_count"] == 1


def test_legacy_baseline_is_created_once_and_does_not_claim_prior_history(tmp_path: Path):
    db_file = tmp_path / "legacy_garden.db"
    # Model a database created before the archive ledger existed. Avoid calling
    # the current Garden initializer, which would correctly install the ledger.
    with sqlite3.connect(db_file) as conn:
        conn.execute(
            "CREATE TABLE garden_seeds (framework_id TEXT PRIMARY KEY, name TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO garden_seeds (framework_id, name) VALUES (?, ?)",
            ("FR-802", "Legacy specimen"),
        )

    init_garden_archive_db(db_file)
    init_garden_archive_db(db_file)
    events = list_growth_events("FR-802", db_path=db_file)
    assert len(events) == 1
    assert events[0]["event_type"] == "baseline_snapshot"
    assert events[0]["actor"] == "hoshi-migration"
    assert "earlier history is unknown" in events[0]["rationale"]


def test_stage_change_is_recorded_without_epistemic_promotion(tmp_path: Path):
    db_file = tmp_path / "stage_garden.db"
    init_db(db_file)
    _plant(db_file, "FR-803", "Stage specimen")

    update_stage("FR-803", "tree", note="Steward-designated structural role.", db_path=db_file)
    events = list_growth_events("FR-803", db_path=db_file)
    assert events[-1]["event_type"] == "stage_changed"
    assert events[-1]["snapshot"]["status"] == "tree"
    assert "not an epistemic promotion" in events[-1]["rationale"]


def test_relationships_are_persisted_as_unreviewed_proposals(tmp_path: Path):
    db_file = tmp_path / "relationships.db"
    init_db(db_file)
    _plant(db_file, "FR-804", "Source specimen")
    _plant(db_file, "FR-805", "Target specimen")

    edge = propose_relationship(
        "FR-804",
        "FR-805",
        "shared_witness",
        "Both records cite the same primary source.",
        created_by="test-steward",
        evidence_refs=["SRC-001"],
        provenance={"method": "manual comparison"},
        db_path=db_file,
    )

    assert edge["review_state"] == "unreviewed"
    assert edge["evidence_refs"] == ["SRC-001"]
    stored = list_relationships("FR-804", db_path=db_file)
    assert len(stored) == 1
    assert stored[0]["relationship_id"] == edge["relationship_id"]
    assert stored[0]["review_state"] == "unreviewed"


def test_relationship_validation_fails_closed(tmp_path: Path):
    db_file = tmp_path / "invalid_relationships.db"
    init_db(db_file)
    _plant(db_file, "FR-806", "One specimen")
    _plant(db_file, "FR-807", "Other specimen")

    with pytest.raises(ValueError, match="INVALID_GARDEN_RELATION_ENDPOINTS"):
        propose_relationship(
            "FR-806", "FR-806", "related", "Self edge",
            created_by="test", db_path=db_file,
        )

    with pytest.raises(ValueError, match="INVALID_GARDEN_RELATION_TYPE"):
        propose_relationship(
            "FR-806", "FR-807", "automatic_truth", "Invalid type",
            created_by="test", db_path=db_file,
        )

    with pytest.raises(KeyError, match="GARDEN_RELATION_ENDPOINT_NOT_FOUND"):
        propose_relationship(
            "FR-806", "FR-999", "related", "Missing target",
            created_by="test", db_path=db_file,
        )


def test_visual_graph_exposes_archive_edges_without_authority(tmp_path: Path):
    db_file = tmp_path / "graph.db"
    init_db(db_file)
    _plant(db_file, "FR-808", "Graph source")
    _plant(db_file, "FR-809", "Graph target")
    propose_relationship(
        "FR-808", "FR-809", "conceptual", "A proposed conceptual link.",
        created_by="test", db_path=db_file,
    )

    graph = build_garden_graph(db_file)
    assert graph["graph_version"] == "GARDEN_ARCHIVE_GRAPH_V1"
    assert graph["authority"] == "visualization_only"
    node_ids = {node["id"] for node in graph["nodes"]}
    assert {"FR-808", "FR-809"}.issubset(node_ids)
    assert len(graph["edges"]) == 1
    assert graph["edges"][0]["review_state"] == "unreviewed"


def test_growth_and_relationship_event_ledgers_reject_updates_and_deletes(tmp_path: Path):
    db_file = tmp_path / "append_only.db"
    init_db(db_file)
    _plant(db_file, "FR-810", "Append-only source")
    _plant(db_file, "FR-811", "Append-only target")
    edge = propose_relationship(
        "FR-810", "FR-811", "related", "A reviewable relationship proposal.",
        created_by="test", db_path=db_file,
    )
    growth_event = list_growth_events("FR-810", db_path=db_file)[0]

    with sqlite3.connect(db_file) as conn:
        with pytest.raises(sqlite3.IntegrityError, match="GARDEN_GROWTH_EVENTS_APPEND_ONLY"):
            conn.execute(
                "UPDATE garden_growth_events SET rationale = 'rewritten' WHERE event_id = ?",
                (growth_event["event_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="GARDEN_GROWTH_EVENTS_APPEND_ONLY"):
            conn.execute(
                "DELETE FROM garden_growth_events WHERE event_id = ?",
                (growth_event["event_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="GARDEN_RELATIONSHIP_EVENTS_APPEND_ONLY"):
            conn.execute(
                "UPDATE garden_relationship_events SET rationale = 'rewritten' WHERE relationship_id = ?",
                (edge["relationship_id"],),
            )
        with pytest.raises(sqlite3.IntegrityError, match="GARDEN_RELATIONSHIP_EVENTS_APPEND_ONLY"):
            conn.execute(
                "DELETE FROM garden_relationship_events WHERE relationship_id = ?",
                (edge["relationship_id"],),
            )


def test_growth_history_limit_returns_latest_events_in_chronological_order(tmp_path: Path):
    db_file = tmp_path / "bounded_history.db"
    init_db(db_file)
    _plant(db_file, "FR-812", "History specimen")

    for sequence in range(205):
        append_growth_event(
            "FR-812",
            event_type="history_marker",
            actor="test",
            rationale=f"History marker {sequence}.",
            snapshot={"sequence": sequence},
            db_path=db_file,
        )

    events = list_growth_events("FR-812", limit=3, db_path=db_file)
    assert [event["snapshot"]["sequence"] for event in events] == [202, 203, 204]


def test_observation_review_targets_only_explicitly_connected_claims(tmp_path: Path):
    db_file = tmp_path / "response_targets.db"
    init_db(db_file)
    _plant(db_file, "FR-813", "Initial claim")
    _plant(db_file, "FR-814", "Supporting evidence")
    _plant(db_file, "FR-815", "Contradictory evidence")
    _plant(db_file, "FR-816", "New observation")
    _plant(db_file, "FR-817", "Unrelated control")

    support = propose_relationship(
        "FR-814", "FR-813", "supports", "Evidence supports the claim.",
        created_by="test", db_path=db_file,
    )
    contradiction = propose_relationship(
        "FR-816", "FR-813", "contradicts", "New observation challenges the claim.",
        created_by="test", db_path=db_file,
    )
    propose_relationship(
        "FR-815", "FR-817", "related", "A non-review relationship.",
        created_by="test", db_path=db_file,
    )

    result = request_observation_review(
        "FR-816", actor="test-observer",
        rationale="A new observation may alter the claim's evidential position.",
        db_path=db_file,
    )

    assert result["observation_id"] == "FR-816"
    assert water_framework("FR-816", level=2, db_path=db_file)["framework_id"] == "FR-816"
    assert result["affected_record_ids"] == ["FR-813"]
    assert result["relationship_ids"] == [contradiction["relationship_id"]]
    assert support["relationship_id"] not in result["relationship_ids"]
    assert "FR-817" not in result["affected_record_ids"]


def test_observation_review_appends_request_events_without_rewriting_history(tmp_path: Path):
    db_file = tmp_path / "response_events.db"
    init_db(db_file)
    _plant(db_file, "FR-818", "Claim")
    _plant(db_file, "FR-819", "Observation")
    edge = propose_relationship(
        "FR-819", "FR-818", "contradicts", "Observation challenges claim.",
        created_by="test", db_path=db_file,
    )
    before = list_growth_events("FR-818", db_path=db_file)

    request_observation_review(
        "FR-819", actor="test-observer", rationale="Review requested.",
        db_path=db_file,
    )

    after = list_growth_events("FR-818", db_path=db_file)
    assert len(after) == len(before) + 1
    assert after[:-1] == before
    assert after[-1]["event_type"] == "review_requested"
    assert after[-1]["snapshot"]["relationship_id"] == edge["relationship_id"]
    relationship_events = list_relationship_events(edge["relationship_id"], db_path=db_file)
    assert relationship_events[-1]["event_type"] == "review_requested"


def test_review_request_does_not_change_existing_claim_conclusion(tmp_path: Path):
    db_file = tmp_path / "response_preservation.db"
    init_db(db_file)
    _plant(db_file, "FR-820", "Claim to preserve")
    _plant(db_file, "FR-821", "New observation")
    before = water_framework("FR-820", level=2, db_path=db_file)
    original = (before["status"], before["one_line_invariant"])

    propose_relationship(
        "FR-821", "FR-820", "contradicts", "Potential contradiction.",
        created_by="test", db_path=db_file,
    )
    request_observation_review(
        "FR-821", actor="test-observer", rationale="Assess new evidence.",
        db_path=db_file,
    )
    after = water_framework("FR-820", level=2, db_path=db_file)
    assert (after["status"], after["one_line_invariant"]) == original


def test_review_decision_requires_human_actor_and_appends_revision(tmp_path: Path):
    db_file = tmp_path / "human_review.db"
    init_db(db_file)
    _plant(db_file, "FR-822", "Claim")
    _plant(db_file, "FR-823", "Observation")
    edge = propose_relationship(
        "FR-823", "FR-822", "contradicts", "Potential contradiction.",
        created_by="test", db_path=db_file,
    )
    request_observation_review(
        "FR-823", actor="test-observer", rationale="Review requested.",
        db_path=db_file,
    )

    with pytest.raises(ValueError, match="GARDEN_REVIEW_HUMAN_ACTOR_REQUIRED"):
        review_relationship(
            edge["relationship_id"], decision="accepted", actor="",
            rationale="No reviewer.", db_path=db_file,
        )

    reviewed = review_relationship(
        edge["relationship_id"], decision="accepted",
        actor="human-steward", rationale="Evidence independently checked.",
        db_path=db_file,
    )
    assert reviewed["review_state"] == "accepted"
    events = list_relationship_events(edge["relationship_id"], db_path=db_file)
    assert events[-1]["event_type"] == "review_decision"
    assert events[-1]["actor"] == "human-steward"
    assert events[-1]["payload"]["decision"] == "accepted"
    with pytest.raises(ValueError, match="GARDEN_RELATIONSHIP_ALREADY_REVIEWED"):
        review_relationship(
            edge["relationship_id"], decision="rejected",
            actor="second-steward", rationale="A second decision is not a revision.",
            db_path=db_file,
        )


def test_unrelated_observation_does_not_trigger_global_review(tmp_path: Path):
    db_file = tmp_path / "response_isolation.db"
    init_db(db_file)
    _plant(db_file, "FR-824", "Claim")
    _plant(db_file, "FR-825", "Evidence")
    _plant(db_file, "FR-826", "Unrelated observation")
    edge = propose_relationship(
        "FR-825", "FR-824", "supports", "Evidence supports claim.",
        created_by="test", db_path=db_file,
    )
    unrelated_history = list_growth_events("FR-824", db_path=db_file)

    result = request_observation_review(
        "FR-826", actor="test-observer", rationale="Independent observation.",
        db_path=db_file,
    )
    assert result["affected_record_ids"] == []
    assert result["relationship_ids"] == []
    assert list_growth_events("FR-824", db_path=db_file) == unrelated_history
    assert [event["event_type"] for event in list_relationship_events(
        edge["relationship_id"], db_path=db_file
    )] == ["proposed"]


def test_reviewed_relationship_state_is_visible_but_not_authoritative(tmp_path: Path):
    db_file = tmp_path / "response_graph.db"
    init_db(db_file)
    _plant(db_file, "FR-827", "Claim")
    _plant(db_file, "FR-828", "Observation")
    edge = propose_relationship(
        "FR-828", "FR-827", "contradicts", "Potential contradiction.",
        created_by="test", db_path=db_file,
    )
    request_observation_review(
        "FR-828", actor="test-observer", rationale="Review requested.",
        db_path=db_file,
    )
    review_relationship(
        edge["relationship_id"], decision="inconclusive",
        actor="human-steward", rationale="Available evidence is insufficient.",
        db_path=db_file,
    )

    graph = build_garden_graph(db_file)
    assert graph["authority"] == "visualization_only"
    assert graph["edges"][0]["review_state"] == "inconclusive"
