from __future__ import annotations

import hashlib
import json
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional

from .db import DB_PATH, get_conn, json_dumps, json_loads

RELATION_TYPES = {
    "shared_witness",
    "same_source",
    "conceptual",
    "temporal",
    "causal",
    "structural_isomorphism",
    "supports",
    "contradicts",
    "depends_on",
    "related",
}


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def init_garden_archive_db(db_path: Path = DB_PATH) -> None:
    """Create append-only Garden history and relationship tables.

    Existing Garden records receive one explicit baseline snapshot. This records
    their current state without pretending that earlier history is known.
    """
    with closing(get_conn(db_path)) as conn, conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS garden_growth_events (
                event_id TEXT PRIMARY KEY,
                framework_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                rationale TEXT NOT NULL,
                snapshot_json TEXT NOT NULL,
                snapshot_sha256 TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS garden_relationships (
                relationship_id TEXT PRIMARY KEY,
                source_framework_id TEXT NOT NULL,
                target_framework_id TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                description TEXT NOT NULL,
                evidence_refs_json TEXT NOT NULL DEFAULT '[]',
                provenance_json TEXT NOT NULL DEFAULT '{}',
                review_state TEXT NOT NULL DEFAULT 'unreviewed',
                created_by TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CHECK (source_framework_id <> target_framework_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS garden_relationship_events (
                event_id TEXT PRIMARY KEY,
                relationship_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                rationale TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(relationship_id) REFERENCES garden_relationships(relationship_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS garden_archive_meta (
                meta_key TEXT PRIMARY KEY,
                meta_value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_garden_growth_record ON garden_growth_events(framework_id, created_at)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_garden_relationship_source ON garden_relationships(source_framework_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_garden_relationship_target ON garden_relationships(target_framework_id)"
        )
        # Enforce append-only history at the database boundary, not merely by
        # convention in the Python API. Corrections must be new compensating events.
        conn.executescript(
            """
            CREATE TRIGGER IF NOT EXISTS garden_growth_events_no_update
            BEFORE UPDATE ON garden_growth_events
            BEGIN
                SELECT RAISE(ABORT, 'GARDEN_GROWTH_EVENTS_APPEND_ONLY');
            END;
            CREATE TRIGGER IF NOT EXISTS garden_growth_events_no_delete
            BEFORE DELETE ON garden_growth_events
            BEGIN
                SELECT RAISE(ABORT, 'GARDEN_GROWTH_EVENTS_APPEND_ONLY');
            END;
            CREATE TRIGGER IF NOT EXISTS garden_relationship_events_no_update
            BEFORE UPDATE ON garden_relationship_events
            BEGIN
                SELECT RAISE(ABORT, 'GARDEN_RELATIONSHIP_EVENTS_APPEND_ONLY');
            END;
            CREATE TRIGGER IF NOT EXISTS garden_relationship_events_no_delete
            BEFORE DELETE ON garden_relationship_events
            BEGIN
                SELECT RAISE(ABORT, 'GARDEN_RELATIONSHIP_EVENTS_APPEND_ONLY');
            END;
            """
        )

        # Capture legacy records exactly once. New records are tracked through
        # explicit lifecycle events rather than being mislabeled as migrations.
        baseline_done = conn.execute(
            "SELECT 1 FROM garden_archive_meta WHERE meta_key = 'legacy_baseline_v1'"
        ).fetchone()
        if not baseline_done:
            rows = conn.execute("SELECT * FROM garden_seeds ORDER BY framework_id").fetchall()
            for row in rows:
                snapshot = dict(row)
                conn.execute(
                    """
                    INSERT INTO garden_growth_events (
                        event_id, framework_id, event_type, actor, rationale,
                        snapshot_json, snapshot_sha256
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        row["framework_id"],
                        "baseline_snapshot",
                        "hoshi-migration",
                        "Captured the current Garden record during history-ledger initialization; earlier history is unknown.",
                        _canonical_json(snapshot),
                        _sha256(snapshot),
                    ),
                )
            conn.execute(
                "INSERT INTO garden_archive_meta (meta_key, meta_value) VALUES ('legacy_baseline_v1', 'complete')"
            )


def append_growth_event(
    framework_id: str,
    *,
    event_type: str,
    actor: str,
    rationale: str,
    snapshot: Dict[str, Any],
    db_path: Path = DB_PATH,
) -> Dict[str, Any]:
    code = str(framework_id or "").strip().upper()
    kind = str(event_type or "").strip().lower()
    actor = str(actor or "").strip()
    rationale = str(rationale or "").strip()
    if not code or not kind or not actor or not rationale:
        raise ValueError("GARDEN_EVENT_FIELDS_REQUIRED")
    if not isinstance(snapshot, dict):
        raise ValueError("GARDEN_EVENT_SNAPSHOT_MUST_BE_OBJECT")
    payload = dict(snapshot)
    digest = _sha256(payload)
    event_id = str(uuid.uuid4())
    with closing(get_conn(db_path)) as conn, conn:
        exists = conn.execute(
            "SELECT 1 FROM garden_seeds WHERE framework_id = ?", (code,)
        ).fetchone()
        if not exists:
            raise KeyError(f"GARDEN_RECORD_NOT_FOUND:{code}")
        conn.execute(
            """
            INSERT INTO garden_growth_events (
                event_id, framework_id, event_type, actor, rationale,
                snapshot_json, snapshot_sha256
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (event_id, code, kind, actor, rationale, _canonical_json(payload), digest),
        )
    return {
        "event_id": event_id,
        "framework_id": code,
        "event_type": kind,
        "actor": actor,
        "rationale": rationale,
        "snapshot": payload,
        "snapshot_sha256": digest,
    }


def list_growth_events(
    framework_id: Optional[str] = None,
    *,
    limit: int = 200,
    db_path: Path = DB_PATH,
) -> List[Dict[str, Any]]:
    safe_limit = max(1, min(int(limit), 1000))
    with closing(get_conn(db_path)) as conn:
        if framework_id:
            rows = conn.execute(
                """
                SELECT * FROM garden_growth_events
                WHERE framework_id = ?
                ORDER BY created_at DESC, rowid DESC LIMIT ?
                """,
                (framework_id.strip().upper(), safe_limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM garden_growth_events
                ORDER BY created_at DESC, rowid DESC LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
    # Select the newest bounded window, then return it in chronological order.
    rows = list(reversed(rows))
    return [
        {
            **dict(row),
            "snapshot": json_loads(row["snapshot_json"], {}),
        }
        for row in rows
    ]


def propose_relationship(
    source_framework_id: str,
    target_framework_id: str,
    relation_type: str,
    description: str,
    *,
    created_by: str,
    evidence_refs: Optional[List[str]] = None,
    provenance: Optional[Dict[str, Any]] = None,
    db_path: Path = DB_PATH,
) -> Dict[str, Any]:
    source = str(source_framework_id or "").strip().upper()
    target = str(target_framework_id or "").strip().upper()
    kind = str(relation_type or "").strip().lower()
    detail = str(description or "").strip()
    actor = str(created_by or "").strip()
    refs = evidence_refs if evidence_refs is not None else []
    origin = provenance if provenance is not None else {}

    if not source or not target or source == target:
        raise ValueError("INVALID_GARDEN_RELATION_ENDPOINTS")
    if kind not in RELATION_TYPES:
        raise ValueError("INVALID_GARDEN_RELATION_TYPE")
    if not detail or not actor:
        raise ValueError("GARDEN_RELATION_DESCRIPTION_AND_ACTOR_REQUIRED")
    if not isinstance(refs, list) or any(not isinstance(x, str) or not x.strip() for x in refs):
        raise ValueError("INVALID_GARDEN_RELATION_EVIDENCE_REFERENCES")
    if not isinstance(origin, dict):
        raise ValueError("INVALID_GARDEN_RELATION_PROVENANCE")

    relationship_id = str(uuid.uuid4())
    record = {
        "relationship_id": relationship_id,
        "source_framework_id": source,
        "target_framework_id": target,
        "relation_type": kind,
        "description": detail,
        "evidence_refs": list(dict.fromkeys(x.strip() for x in refs)),
        "provenance": origin,
        "review_state": "unreviewed",
        "created_by": actor,
    }
    with closing(get_conn(db_path)) as conn, conn:
        found = conn.execute(
            "SELECT framework_id FROM garden_seeds WHERE framework_id IN (?, ?)",
            (source, target),
        ).fetchall()
        if {row["framework_id"] for row in found} != {source, target}:
            raise KeyError("GARDEN_RELATION_ENDPOINT_NOT_FOUND")
        conn.execute(
            """
            INSERT INTO garden_relationships (
                relationship_id, source_framework_id, target_framework_id,
                relation_type, description, evidence_refs_json,
                provenance_json, review_state, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'unreviewed', ?)
            """,
            (
                relationship_id, source, target, kind, detail,
                json_dumps(record["evidence_refs"]), json_dumps(origin), actor,
            ),
        )
        conn.execute(
            """
            INSERT INTO garden_relationship_events (
                event_id, relationship_id, event_type, actor, rationale, payload_json
            ) VALUES (?, ?, 'proposed', ?, ?, ?)
            """,
            (
                str(uuid.uuid4()), relationship_id, actor,
                "Relationship submitted as an unreviewed proposal; no epistemic status is implied.",
                _canonical_json(record),
            ),
        )
    return record


def list_relationships(
    framework_id: Optional[str] = None,
    *,
    db_path: Path = DB_PATH,
) -> List[Dict[str, Any]]:
    with closing(get_conn(db_path)) as conn:
        if framework_id:
            code = framework_id.strip().upper()
            rows = conn.execute(
                """
                SELECT * FROM garden_relationships
                WHERE source_framework_id = ? OR target_framework_id = ?
                ORDER BY created_at ASC, relationship_id ASC
                """,
                (code, code),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM garden_relationships ORDER BY created_at ASC, relationship_id ASC"
            ).fetchall()
    return [
        {
            **dict(row),
            "evidence_refs": json_loads(row["evidence_refs_json"], []),
            "provenance": json_loads(row["provenance_json"], {}),
        }
        for row in rows
    ]




REVIEW_DECISIONS = {"accepted", "rejected", "inconclusive"}


def list_relationship_events(
    relationship_id: str,
    *,
    db_path: Path = DB_PATH,
) -> List[Dict[str, Any]]:
    """Return the append-only event history for one explicit relationship."""
    identity = str(relationship_id or "").strip()
    if not identity:
        raise ValueError("GARDEN_RELATIONSHIP_ID_REQUIRED")
    with closing(get_conn(db_path)) as conn:
        rows = conn.execute(
            """
            SELECT * FROM garden_relationship_events
            WHERE relationship_id = ?
            ORDER BY created_at ASC, rowid ASC
            """,
            (identity,),
        ).fetchall()
    return [
        {**dict(row), "payload": json_loads(row["payload_json"], {})}
        for row in rows
    ]


def request_observation_review(
    observation_framework_id: str,
    *,
    actor: str,
    rationale: str,
    db_path: Path = DB_PATH,
) -> Dict[str, Any]:
    """Append bounded review requests for claims explicitly linked to an observation.

    Only supports and contradicts edges are review-relevant. The function
    records a request; it does not alter the claim or decide the relationship.
    """
    observation = str(observation_framework_id or "").strip().upper()
    reviewer = str(actor or "").strip()
    reason = str(rationale or "").strip()
    if not observation:
        raise ValueError("GARDEN_OBSERVATION_ID_REQUIRED")
    if not reviewer or not reason:
        raise ValueError("GARDEN_REVIEW_ACTOR_AND_RATIONALE_REQUIRED")

    relationship_ids: List[str] = []
    affected: List[str] = []
    with closing(get_conn(db_path)) as conn, conn:
        exists = conn.execute(
            "SELECT 1 FROM garden_seeds WHERE framework_id = ?", (observation,)
        ).fetchone()
        if not exists:
            raise KeyError(f"GARDEN_RECORD_NOT_FOUND:{observation}")

        edges = conn.execute(
            """
            SELECT * FROM garden_relationships
            WHERE relation_type IN ('supports', 'contradicts')
              AND (source_framework_id = ? OR target_framework_id = ?)
            ORDER BY relationship_id ASC
            """,
            (observation, observation),
        ).fetchall()

        for edge in edges:
            source = edge["source_framework_id"]
            target = edge["target_framework_id"]
            claim_id = target if source == observation else source
            claim = conn.execute(
                "SELECT * FROM garden_seeds WHERE framework_id = ?", (claim_id,)
            ).fetchone()
            if claim is None:
                raise KeyError(f"GARDEN_REVIEW_CLAIM_NOT_FOUND:{claim_id}")

            relationship_id = edge["relationship_id"]
            payload = {
                "observation_id": observation,
                "claim_id": claim_id,
                "relationship_id": relationship_id,
                "relation_type": edge["relation_type"],
                "review_state": edge["review_state"],
            }
            conn.execute(
                """
                INSERT INTO garden_relationship_events (
                    event_id, relationship_id, event_type, actor, rationale, payload_json
                ) VALUES (?, ?, 'review_requested', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()), relationship_id, reviewer, reason,
                    _canonical_json(payload),
                ),
            )
            claim_snapshot = dict(claim)
            claim_snapshot.update({
                "relationship_id": relationship_id,
                "observation_id": observation,
                "review_request": payload,
                "review_request_actor": reviewer,
                "review_request_rationale": reason,
            })
            conn.execute(
                """
                INSERT INTO garden_growth_events (
                    event_id, framework_id, event_type, actor, rationale,
                    snapshot_json, snapshot_sha256
                ) VALUES (?, ?, 'review_requested', ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()), claim_id, reviewer, reason,
                    _canonical_json(claim_snapshot), _sha256(claim_snapshot),
                ),
            )
            relationship_ids.append(relationship_id)
            affected.append(claim_id)

    return {
        "response_version": "GARDEN_RESPONSE_V1",
        "observation_id": observation,
        "affected_record_ids": sorted(set(affected)),
        "relationship_ids": relationship_ids,
        "authority": "review_request_only",
    }


def review_relationship(
    relationship_id: str,
    *,
    decision: str,
    actor: str,
    rationale: str,
    db_path: Path = DB_PATH,
) -> Dict[str, Any]:
    """Record an explicit human review decision without rewriting event history."""
    identity = str(relationship_id or "").strip()
    outcome = str(decision or "").strip().lower()
    reviewer = str(actor or "").strip()
    reason = str(rationale or "").strip()
    if not identity:
        raise ValueError("GARDEN_RELATIONSHIP_ID_REQUIRED")
    if outcome not in REVIEW_DECISIONS:
        raise ValueError("INVALID_GARDEN_REVIEW_DECISION")
    if not reviewer:
        raise ValueError("GARDEN_REVIEW_HUMAN_ACTOR_REQUIRED")
    if not reason:
        raise ValueError("GARDEN_REVIEW_RATIONALE_REQUIRED")

    with closing(get_conn(db_path)) as conn, conn:
        edge = conn.execute(
            "SELECT * FROM garden_relationships WHERE relationship_id = ?",
            (identity,),
        ).fetchone()
        if edge is None:
            raise KeyError(f"GARDEN_RELATIONSHIP_NOT_FOUND:{identity}")
        if edge["review_state"] != "unreviewed":
            raise ValueError("GARDEN_RELATIONSHIP_ALREADY_REVIEWED")

        payload = {
            "relationship_id": identity,
            "source_framework_id": edge["source_framework_id"],
            "target_framework_id": edge["target_framework_id"],
            "relation_type": edge["relation_type"],
            "decision": outcome,
            "review_state": outcome,
            "authority": "human_review_record",
        }
        conn.execute(
            "UPDATE garden_relationships SET review_state = ? WHERE relationship_id = ?",
            (outcome, identity),
        )
        conn.execute(
            """
            INSERT INTO garden_relationship_events (
                event_id, relationship_id, event_type, actor, rationale, payload_json
            ) VALUES (?, ?, 'review_decision', ?, ?, ?)
            """,
            (
                str(uuid.uuid4()), identity, reviewer, reason,
                _canonical_json(payload),
            ),
        )

    return payload


def build_garden_graph(db_path: Path = DB_PATH) -> Dict[str, Any]:
    """Return archive-backed nodes and explicit edges for visualization."""
    from .garden import list_garden_seeds

    seeds = list_garden_seeds(db_path)
    nodes = [
        {
            "id": seed["framework_id"],
            "label": seed["name"],
            "plot": seed["almanac_shelfmark"],
            "stage": seed["status"],
            "invariant": seed["one_line_invariant"],
            "sha256": seed.get("sha256", ""),
        }
        for seed in seeds
    ]
    edges = list_relationships(db_path=db_path)
    return {
        "graph_version": "GARDEN_ARCHIVE_GRAPH_V1",
        "authority": "visualization_only",
        "nodes": nodes,
        "edges": edges,
        "edge_semantics": "Explicit proposed relationships; unreviewed edges do not establish truth or endorsement.",
    }
