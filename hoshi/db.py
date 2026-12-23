from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "hoshi_identity.db"


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def json_loads(value: Optional[str], default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        return default


def get_conn(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    with closing(get_conn(db_path)) as conn, conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS identity_state (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                identity_mode TEXT NOT NULL,
                active_subspace TEXT NOT NULL,
                coherence_score REAL NOT NULL,
                constraint_score REAL NOT NULL,
                fource_score REAL NOT NULL,
                contamination_risk REAL NOT NULL,
                ambiguity_score REAL NOT NULL,
                role_signature TEXT NOT NULL,
                memory_resonance_json TEXT DEFAULT '{}',
                active_capsules_json TEXT DEFAULT '[]',
                boundary_pressure REAL DEFAULT 0.0,
                transition_ready INTEGER DEFAULT 0,
                pending_bridge TEXT,
                recovery_anchor TEXT,
                response_text TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS subspace_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_subspace TEXT NOT NULL,
                target_subspace TEXT NOT NULL,
                boundary_type TEXT NOT NULL,
                bridge_id TEXT,
                success INTEGER DEFAULT 0,
                notes TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bridges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bridge_id TEXT NOT NULL,
                source_subspace TEXT NOT NULL,
                target_subspace TEXT NOT NULL,
                trigger_text TEXT NOT NULL,
                coherence_min REAL NOT NULL,
                constraint_max REAL NOT NULL,
                preserved_invariants_json TEXT DEFAULT '[]',
                rollback_anchor TEXT,
                confidence REAL DEFAULT 0.0,
                status TEXT DEFAULT 'planned',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS parsed_signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_text TEXT NOT NULL,
                normalized_text TEXT NOT NULL,
                semantic_payload TEXT,
                intent_class TEXT,
                emotional_valence REAL DEFAULT 0.0,
                role_pressure TEXT,
                symbolic_anchors_json TEXT DEFAULT '[]',
                memory_hits_json TEXT DEFAULT '[]',
                capsule_candidates_json TEXT DEFAULT '[]',
                contamination_flags_json TEXT DEFAULT '[]',
                ambiguity_score REAL DEFAULT 0.0,
                action_pressure REAL DEFAULT 0.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                memory_kind TEXT DEFAULT 'reflection',
                role_mode TEXT DEFAULT 'reflective',
                anchor_strength REAL DEFAULT 0.5,
                stability_weight REAL DEFAULT 0.5,
                drift_risk REAL DEFAULT 0.1,
                tags_json TEXT DEFAULT '[]',
                dedupe_key TEXT,
                source_type TEXT DEFAULT 'legacy_import',
                source_ref TEXT DEFAULT '',
                source_authentication_status TEXT DEFAULT 'unknown',
                evidence_refs_json TEXT DEFAULT '[]',
                verification_status TEXT DEFAULT 'unverified',
                knowledge_status TEXT DEFAULT 'unclassified',
                review_state TEXT DEFAULT 'unreviewed',
                promotion_state TEXT DEFAULT 'candidate',
                provenance_json TEXT DEFAULT '{}',
                reviewed_by TEXT,
                reviewed_at TIMESTAMP,
                promoted_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        # Backward-compatible migration for existing memory records. Legacy
        # rows remain intact and are explicitly marked unreviewed/unclassified.
        memory_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(memory_entries)").fetchall()
        }
        memory_migrations = {
            "source_type": "TEXT DEFAULT 'legacy_import'",
            "source_ref": "TEXT DEFAULT ''",
            "source_authentication_status": "TEXT DEFAULT 'unknown'",
            "evidence_refs_json": "TEXT DEFAULT '[]'",
            "verification_status": "TEXT DEFAULT 'unverified'",
            "knowledge_status": "TEXT DEFAULT 'unclassified'",
            "review_state": "TEXT DEFAULT 'unreviewed'",
            "promotion_state": "TEXT DEFAULT 'candidate'",
            "provenance_json": "TEXT DEFAULT '{}'",
            "reviewed_by": "TEXT",
            "reviewed_at": "TIMESTAMP",
            "promoted_at": "TIMESTAMP",
        }
        for column, declaration in memory_migrations.items():
            if column not in memory_columns:
                conn.execute(f"ALTER TABLE memory_entries ADD COLUMN {column} {declaration}")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_provenance_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_id INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_ref TEXT DEFAULT '',
                source_authentication_status TEXT DEFAULT 'unknown',
                evidence_refs_json TEXT DEFAULT '[]',
                provenance_json TEXT DEFAULT '{}',
                actor TEXT DEFAULT 'ingestion_pipeline',
                notes TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(memory_id) REFERENCES memory_entries(id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_review_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                memory_id INTEGER NOT NULL,
                previous_verification_status TEXT,
                verification_status TEXT NOT NULL,
                previous_knowledge_status TEXT,
                knowledge_status TEXT NOT NULL,
                previous_review_state TEXT,
                review_state TEXT NOT NULL,
                previous_promotion_state TEXT,
                promotion_state TEXT NOT NULL,
                actor TEXT NOT NULL,
                rationale TEXT NOT NULL,
                evidence_refs_json TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(memory_id) REFERENCES memory_entries(id)
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS interaction_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                input_text TEXT NOT NULL,
                response_text TEXT NOT NULL,
                active_subspace TEXT NOT NULL,
                coherence_score REAL DEFAULT 0.0,
                role_signature TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chronovisor_queries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query_text TEXT NOT NULL,
                mode TEXT DEFAULT 'timeline_reconstruction',
                confidence REAL DEFAULT 0.0,
                reconstruction_json TEXT DEFAULT '{}',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        existing = conn.execute("SELECT COUNT(*) AS count FROM identity_state").fetchone()["count"]
        if existing == 0:
            conn.execute(
                """
                INSERT INTO identity_state (
                    identity_mode, active_subspace, coherence_score, constraint_score,
                    fource_score, contamination_risk, ambiguity_score, role_signature,
                    memory_resonance_json, active_capsules_json, boundary_pressure,
                    transition_ready, pending_bridge, recovery_anchor, response_text
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "stable", "REFLECTIVE", 0.72, 0.18, 0.61, 0.02, 0.12,
                    "base:reflective", json_dumps({"hoshi": 1.0, "bridge": 0.2}),
                    json_dumps(["HOSHI", "REFLECTIVE", "BRIDGE"]), 0.18, 0,
                    None, "REFLECTIVE", "Baseline coherence state established."
                ),
            )

    from .garden import init_garden_db
    init_garden_db(db_path)


def latest_identity_state(db_path: Path = DB_PATH) -> Dict[str, Any]:
    with closing(get_conn(db_path)) as conn:
        row = conn.execute("SELECT * FROM identity_state ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        init_db(db_path)
        return latest_identity_state(db_path)
    state = dict(row)
    state["memory_resonance"] = json_loads(state.pop("memory_resonance_json", "{}"), {})
    state["active_capsules"] = json_loads(state.pop("active_capsules_json", "[]"), [])
    state["transition_ready"] = bool(state.get("transition_ready", 0))
    return state


def recent_parsed_signals(limit: int = 12, db_path: Path = DB_PATH) -> List[Dict[str, Any]]:
    with closing(get_conn(db_path)) as conn:
        rows = conn.execute("SELECT * FROM parsed_signals ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["symbolic_anchors"] = json_loads(item.pop("symbolic_anchors_json", "[]"), [])
        item["memory_hits"] = json_loads(item.pop("memory_hits_json", "[]"), [])
        item["capsule_candidates"] = json_loads(item.pop("capsule_candidates_json", "[]"), [])
        item["contamination_flags"] = json_loads(item.pop("contamination_flags_json", "[]"), [])
        out.append(item)
    return out


def recent_events(limit: int = 12, db_path: Path = DB_PATH) -> List[Dict[str, Any]]:
    with closing(get_conn(db_path)) as conn:
        rows = conn.execute("SELECT * FROM subspace_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(row) for row in rows]


def recent_memories(limit: int = 12, db_path: Path = DB_PATH) -> List[Dict[str, Any]]:
    with closing(get_conn(db_path)) as conn:
        rows = conn.execute("SELECT * FROM memory_entries ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["tags"] = json_loads(item.pop("tags_json", "[]"), [])
        item["evidence_refs"] = json_loads(item.pop("evidence_refs_json", "[]"), [])
        item["provenance"] = json_loads(item.pop("provenance_json", "{}"), {})
        out.append(item)
    return out


def recent_chronovisor_queries(limit: int = 8, db_path: Path = DB_PATH) -> List[Dict[str, Any]]:
    with closing(get_conn(db_path)) as conn:
        rows = conn.execute("SELECT * FROM chronovisor_queries ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["reconstruction"] = json_loads(item.pop("reconstruction_json", "{}"), {})
        out.append(item)
    return out

fetch_latest_state = latest_identity_state
fetch_recent_memories = recent_memories



KNOWLEDGE_STATUSES = {
    "unclassified", "unknown", "hypothesis", "provisional", "supported",
    "established", "disputed", "refuted", "opinion",
}
VERIFICATION_STATUSES = {"unverified", "in_review", "verified", "rejected", "not_applicable"}
REVIEW_STATES = {"unreviewed", "in_review", "reviewed", "approved", "rejected"}
PROMOTION_STATES = {"candidate", "active", "superseded", "quarantined", "rejected"}
SOURCE_AUTHENTICATION_STATES = {"unknown", "authenticated", "unauthenticated", "not_applicable"}


def record_memory_review(
    memory_id: int,
    *,
    actor: str,
    rationale: str,
    verification_status: str,
    knowledge_status: str,
    review_state: str,
    promotion_state: str,
    evidence_refs: Optional[List[str]] = None,
    source_authentication_status: Optional[str] = None,
    db_path: Path = DB_PATH,
) -> Dict[str, Any]:
    """Append an explicit human/system review decision; this function does not authenticate its caller.

    Callers must enforce steward authorization before invoking this database primitive.
    """
    actor = str(actor or "").strip()
    rationale = str(rationale or "").strip()
    if not actor or not rationale:
        raise ValueError("REVIEW_ACTOR_AND_RATIONALE_REQUIRED")

    verification_status = str(verification_status).lower().strip()
    knowledge_status = str(knowledge_status).lower().strip()
    review_state = str(review_state).lower().strip()
    promotion_state = str(promotion_state).lower().strip()
    if verification_status not in VERIFICATION_STATUSES:
        raise ValueError("INVALID_VERIFICATION_STATUS")
    if knowledge_status not in KNOWLEDGE_STATUSES:
        raise ValueError("INVALID_KNOWLEDGE_STATUS")
    if review_state not in REVIEW_STATES:
        raise ValueError("INVALID_REVIEW_STATE")
    if promotion_state not in PROMOTION_STATES:
        raise ValueError("INVALID_PROMOTION_STATE")
    if source_authentication_status is not None:
        source_authentication_status = str(source_authentication_status).lower().strip()
        if source_authentication_status not in SOURCE_AUTHENTICATION_STATES:
            raise ValueError("INVALID_SOURCE_AUTHENTICATION_STATUS")

    refs = evidence_refs or []
    if not isinstance(refs, list) or any(not isinstance(ref, str) or not ref.strip() for ref in refs):
        raise ValueError("INVALID_EVIDENCE_REFERENCES")

    with closing(get_conn(db_path)) as conn, conn:
        row = conn.execute("SELECT * FROM memory_entries WHERE id = ?", (memory_id,)).fetchone()
        if not row:
            raise KeyError(f"MEMORY_NOT_FOUND:{memory_id}")
        existing_refs = json_loads(row["evidence_refs_json"], [])
        merged_refs = list(dict.fromkeys(existing_refs + [ref.strip() for ref in refs]))
        if verification_status == "verified" and not merged_refs:
            raise ValueError("VERIFIED_MEMORY_REQUIRES_EVIDENCE_REFERENCE")
        if promotion_state == "active":
            if review_state != "approved" or verification_status != "verified":
                raise ValueError("ACTIVE_MEMORY_REQUIRES_APPROVED_VERIFIED_REVIEW")
            if knowledge_status not in {"supported", "established"} or not merged_refs:
                raise ValueError("ACTIVE_MEMORY_REQUIRES_SUPPORTED_OR_ESTABLISHED_EVIDENCE")

        previous_verification = row["verification_status"]
        previous_knowledge = row["knowledge_status"]
        previous_review = row["review_state"]
        previous_promotion = row["promotion_state"]
        reviewed_at = utc_now_iso()
        if promotion_state == "active":
            promoted_at = row["promoted_at"] if previous_promotion == "active" else reviewed_at
        else:
            promoted_at = None
        auth_status = source_authentication_status or row["source_authentication_status"]

        conn.execute(
            """
            UPDATE memory_entries
            SET source_authentication_status = ?, evidence_refs_json = ?,
                verification_status = ?, knowledge_status = ?, review_state = ?,
                promotion_state = ?, reviewed_by = ?, reviewed_at = ?,
                promoted_at = ?
            WHERE id = ?
            """,
            (
                auth_status, json_dumps(merged_refs), verification_status,
                knowledge_status, review_state, promotion_state, actor,
                reviewed_at, promoted_at, memory_id,
            ),
        )
        conn.execute(
            """
            INSERT INTO memory_review_events (
                memory_id, previous_verification_status, verification_status,
                previous_knowledge_status, knowledge_status, previous_review_state,
                review_state, previous_promotion_state, promotion_state,
                actor, rationale, evidence_refs_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                memory_id, previous_verification, verification_status,
                previous_knowledge, knowledge_status, previous_review,
                review_state, previous_promotion, promotion_state,
                actor, rationale, json_dumps(refs),
            ),
        )
        updated = conn.execute("SELECT * FROM memory_entries WHERE id = ?", (memory_id,)).fetchone()
        result = dict(updated)
        result["evidence_refs"] = json_loads(result.pop("evidence_refs_json", "[]"), [])
        result["provenance"] = json_loads(result.pop("provenance_json", "{}"), {})
        return result


def recent_memory_provenance_events(
    memory_id: Optional[int] = None, limit: int = 50, db_path: Path = DB_PATH
) -> List[Dict[str, Any]]:
    with closing(get_conn(db_path)) as conn:
        if memory_id is None:
            rows = conn.execute(
                "SELECT * FROM memory_provenance_events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM memory_provenance_events WHERE memory_id = ? ORDER BY id DESC LIMIT ?",
                (memory_id, limit),
            ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["evidence_refs"] = json_loads(item.pop("evidence_refs_json", "[]"), [])
        item["provenance"] = json_loads(item.pop("provenance_json", "{}"), {})
        out.append(item)
    return out


def recent_memory_review_events(
    memory_id: Optional[int] = None, limit: int = 50, db_path: Path = DB_PATH
) -> List[Dict[str, Any]]:
    with closing(get_conn(db_path)) as conn:
        if memory_id is None:
            rows = conn.execute(
                "SELECT * FROM memory_review_events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM memory_review_events WHERE memory_id = ? ORDER BY id DESC LIMIT ?",
                (memory_id, limit),
            ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["evidence_refs"] = json_loads(item.pop("evidence_refs_json", "[]"), [])
        out.append(item)
    return out


def utc_now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
