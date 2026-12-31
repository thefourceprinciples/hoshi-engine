from __future__ import annotations

from pathlib import Path

import pytest

from hoshi.db import init_db
from hoshi.garden import plant_seed, update_stage, water_framework
from hoshi.garden_archive import (
    build_garden_graph,
    init_garden_archive_db,
    list_growth_events,
    list_relationships,
    propose_relationship,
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
    init_db(db_file)
    _plant(db_file, "FR-802", "Legacy specimen")

    # Simulate a pre-existing row by removing its new-record event, then run
    # the one-time migration baseline on a fresh archive metadata table.
    from hoshi.db import get_conn
    from contextlib import closing

    with closing(get_conn(db_file)) as conn, conn:
        conn.execute("DELETE FROM garden_growth_events WHERE framework_id = 'FR-802'")
        conn.execute("DELETE FROM garden_archive_meta WHERE meta_key = 'legacy_baseline_v1'")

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
