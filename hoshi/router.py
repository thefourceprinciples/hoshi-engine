from __future__ import annotations

import re
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .cuc_runes import evaluate_hoshi_rune_gate
from .db import DB_PATH, get_conn, json_dumps, json_loads, latest_identity_state
from .garden import handle_garden_command
from .parser import ParsedSignal, clamp, parse_signal, sanitize_capsules, save_parsed_signal

TERMINAL_SUBSPACES = {"EXECUTION", "ARCHIVE", "IDENTITY", "CHRONOVISOR"}


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_coherence(signal: ParsedSignal, state: Dict[str, Any]) -> float:
    prev = safe_float(state.get("coherence_score"), 0.72)
    next_score = (
        prev * 0.68
        + 0.24
        + signal.action_pressure * 0.08
        + min(0.08, len(signal.memory_hits) * 0.015)
        + (signal.emotional_valence - 0.5) * 0.06
        - signal.ambiguity_score * 0.22
        - min(0.35, len(signal.contamination_flags) * 0.12)
    )
    return round(clamp(next_score), 4)


def compute_constraint(signal: ParsedSignal) -> float:
    bonus = 0.03 if signal.intent_class in {"identity_update", "memory", "chronovisor", "task"} else 0.0
    penalty = min(0.25, len(signal.contamination_flags) * 0.08)
    return round(clamp(0.14 + bonus - penalty), 4)


def compute_fource(coherence_score: float, constraint_score: float) -> float:
    denom = max(0.06, 1.0 - constraint_score + 0.12)
    return round(clamp((coherence_score * 0.82) / denom), 4)


def collapse_state(state: Dict[str, Any], signal: ParsedSignal, contamination_risk: float, ambiguity_score: float) -> str:
    current = (state.get("active_subspace") or "REFLECTIVE").upper()
    if contamination_risk > 0.35:
        return "REFLECTIVE"
    if ambiguity_score > 0.5 and signal.intent_class != "question":
        return "REFLECTIVE"
    mapping = {
        "chronovisor": "CHRONOVISOR",
        "identity_update": "IDENTITY",
        "memory": "ARCHIVE",
        "task": "EXECUTION",
    }
    if signal.intent_class in mapping:
        return mapping[signal.intent_class]
    if current in TERMINAL_SUBSPACES and signal.intent_class in {"reflection", "question"}:
        return "REFLECTIVE"
    if signal.action_pressure >= 0.33:
        return "BRIDGE"
    return "REFLECTIVE"


def response_for_subspace(subspace: str, signal: ParsedSignal, state: Dict[str, Any]) -> str:
    responses = {
        "REFLECTIVE": "Reflective channel active. I am tracking meaning and coherence across your signal.",
        "BRIDGE": "Bridge layer active. Transition is viable. I can route this into a stable subspace when you choose direction.",
        "EXECUTION": f"Execution layer active. I am preparing a structured action pathway for: {signal.normalized_text[:160]}",
        "ARCHIVE": "Archive layer active. The signal has been normalized and prepared for durable memory storage.",
        "IDENTITY": "Identity layer active. Governance-relevant material is being committed into the active continuity frame.",
        "CHRONOVISOR": "Chronovisor layer active. Temporal anchors, entities, and sequence hypotheses are being reconstructed.",
    }
    return responses.get(subspace, state.get("response_text") or "State holding.")


def insert_memory(
    text: str, memory_kind: str, role_mode: str, anchor_strength: float,
    stability_weight: float, drift_risk: float, tags: Optional[List[str]] = None,
    dedupe_key: Optional[str] = None, db_path: Path = DB_PATH,
    source_type: str = "conversation_input", source_ref: str = "",
    source_authentication_status: str = "unknown",
    evidence_refs: Optional[List[str]] = None,
    provenance: Optional[Dict[str, Any]] = None,
) -> int:
    """Insert a candidate memory and append its source provenance event.

    Ingestion never marks a claim verified, established, reviewed, or active.
    """
    source_type = str(source_type or "unknown").strip()
    source_ref = str(source_ref or "").strip()
    if source_authentication_status not in {"unknown", "authenticated", "unauthenticated", "not_applicable"}:
        raise ValueError("INVALID_SOURCE_AUTHENTICATION_STATUS")
    refs = evidence_refs or []
    if not isinstance(refs, list) or any(not isinstance(ref, str) or not ref.strip() for ref in refs):
        raise ValueError("INVALID_EVIDENCE_REFERENCES")
    provenance_record = dict(provenance or {})
    provenance_record.update({
        "source_type": source_type,
        "source_ref": source_ref,
        "source_authentication_status": source_authentication_status,
    })

    with closing(get_conn(db_path)) as conn, conn:
        existing = None
        if dedupe_key:
            existing = conn.execute(
                "SELECT id, evidence_refs_json, provenance_json FROM memory_entries WHERE dedupe_key = ? ORDER BY id DESC LIMIT 1",
                (dedupe_key,),
            ).fetchone()
        if existing:
            memory_id = int(existing["id"])
            merged_refs = list(dict.fromkeys(
                json_loads(existing["evidence_refs_json"], []) + [ref.strip() for ref in refs]
            ))
            current_provenance = json_loads(existing["provenance_json"], {})
            if not isinstance(current_provenance, dict):
                current_provenance = {"legacy_value": current_provenance}
            ingestion_events = current_provenance.get("ingestion_events", [])
            if not isinstance(ingestion_events, list):
                ingestion_events = []
            ingestion_events.append(provenance_record)
            current_provenance["ingestion_events"] = ingestion_events
            conn.execute(
                "UPDATE memory_entries SET evidence_refs_json = ?, provenance_json = ? WHERE id = ?",
                (json_dumps(merged_refs), json_dumps(current_provenance), memory_id),
            )
        else:
            initial_provenance = {"ingestion_events": [provenance_record]}
            cur = conn.execute(
                """
                INSERT INTO memory_entries (
                    text, memory_kind, role_mode, anchor_strength,
                    stability_weight, drift_risk, tags_json, dedupe_key,
                    source_type, source_ref, source_authentication_status,
                    evidence_refs_json, verification_status, knowledge_status,
                    review_state, promotion_state, provenance_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'unverified',
                          'unclassified', 'unreviewed', 'candidate', ?)
                """,
                (
                    text, memory_kind, role_mode, anchor_strength, stability_weight,
                    drift_risk, json_dumps(tags or []), dedupe_key, source_type,
                    source_ref, source_authentication_status, json_dumps(refs),
                    json_dumps(initial_provenance),
                ),
            )
            memory_id = int(cur.lastrowid)

        conn.execute(
            """
            INSERT INTO memory_provenance_events (
                memory_id, event_type, source_type, source_ref,
                source_authentication_status, evidence_refs_json,
                provenance_json, actor, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                memory_id, "SOURCE_INGESTED", source_type, source_ref,
                source_authentication_status, json_dumps(refs),
                json_dumps(provenance_record), "ingestion_pipeline",
                "Ingestion is not verification or promotion.",
            ),
        )
        return memory_id


def chronovisor_query(text: str, signal: ParsedSignal, db_path: Path = DB_PATH) -> Dict[str, Any]:
    anchors = re.findall(r"\b\d{3,4}\b", text)
    entities = re.findall(r"\b[A-Z][a-zA-Z]+\b", text)
    confidence = round(clamp(0.54 + len(anchors) * 0.06 + len(entities) * 0.02 - signal.ambiguity_score * 0.2), 4)
    result = {
        "mode": "timeline_reconstruction",
        "query": text,
        "anchors": anchors[:8],
        "entities": entities[:12],
        "steps": [
            "Parsing temporal anchors.",
            "Resolving named entities.",
            "Estimating sequence bands.",
            "Generating continuity hypothesis.",
        ],
        "hypothesis": "A provisional chronology has been assembled from the available temporal and semantic anchors.",
        "confidence": confidence,
        "timestamp": utc_now_iso(),
    }
    with closing(get_conn(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO chronovisor_queries (query_text, mode, confidence, reconstruction_json) VALUES (?, ?, ?, ?)",
            (text, result["mode"], confidence, json_dumps(result)),
        )
    return result


def looks_like_manifest(text: str) -> bool:
    lower = text.lower()
    return "hoshi_manifest_start" in lower and "memory_inserts" in lower


def ingest_manifest(text: str, db_path: Path = DB_PATH) -> Dict[str, Any]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    blocks: Dict[str, Any] = {"silo": {}, "memory_inserts": [], "capsules": [], "protocol_rules": []}
    section = None
    current: Dict[str, str] = {}

    for line in lines:
        upper = line.upper()
        if upper in {"SILO", "MEMORY_INSERTS", "CAPSULE_DEFINITIONS", "PROTOCOL_RULES", "HOSHI_MANIFEST_END"}:
            if current and section in {"memory_inserts", "capsules"}:
                blocks[section].append(current)
                current = {}
            if upper == "HOSHI_MANIFEST_END":
                break
            section = "capsules" if upper == "CAPSULE_DEFINITIONS" else upper.lower()
            continue
        if ":" not in line:
            if section == "protocol_rules":
                blocks["protocol_rules"].append(line)
            continue
        key, val = [p.strip() for p in line.split(":", 1)]
        lkey = key.lower()
        if section == "silo":
            blocks["silo"][lkey] = val
        elif section in {"memory_inserts", "capsules"}:
            if lkey == "id" and current:
                blocks[section].append(current)
                current = {}
            current[lkey] = val
        elif section == "protocol_rules":
            blocks["protocol_rules"].append(f"{key}: {val}")
    if current and section in {"memory_inserts", "capsules"}:
        blocks[section].append(current)

    inserted_ids: List[int] = []
    cap_names: List[str] = []
    for item in blocks["memory_inserts"]:
        if item.get("action", "insert").lower() in {"insert", "merge"} and item.get("text", "").strip():
            mid = insert_memory(
                text=item["text"].strip(),
                memory_kind=item.get("type", "reflection"),
                role_mode=item.get("role", "reflective"),
                anchor_strength=safe_float(item.get("strength"), 0.7) / 5.0,
                stability_weight=safe_float(item.get("stability"), 0.8) / 5.0,
                drift_risk=safe_float(item.get("drift"), 0.2) / 5.0,
                tags=re.findall(r"[A-Za-z0-9_\-]+", item.get("tags", "")),
                dedupe_key=item.get("dedupe_key"),
                db_path=db_path,
                source_type=item.get("source_type", "manifest_input"),
                source_ref=item.get("source_ref", ""),
                evidence_refs=[ref.strip() for ref in item.get("evidence_refs", "").split(",") if ref.strip()],
                provenance={"manifest_item_id": item.get("id", ""), "manifest_type": item.get("type", "reflection")},
            )
            inserted_ids.append(mid)
    for item in blocks["capsules"]:
        if item.get("title", "").strip():
            cap_names.append(item["title"].strip())

    return {
        "silo": blocks["silo"],
        "inserted_memory_ids": inserted_ids,
        "capsules_detected": sanitize_capsules(cap_names),
        "protocol_rules_count": len(blocks["protocol_rules"]),
    }
def engine_step(text: str, db_path: Path = DB_PATH) -> Dict[str, Any]:
    current_state = latest_identity_state(db_path)
    source_subspace = (current_state.get("active_subspace") or "REFLECTIVE").upper()

    signal = parse_signal(text, db_path=db_path)
    save_parsed_signal(signal, db_path=db_path)

    prev_contam = safe_float(current_state.get("contamination_risk"), 0.02) * 0.55
    flag_contam = min(0.75, len(signal.contamination_flags) * 0.18)
    contamination_risk = round(clamp(prev_contam + flag_contam), 4)
    ambiguity_score = signal.ambiguity_score
    coherence_score = compute_coherence(signal, current_state)
    constraint_score = compute_constraint(signal)
    fource_score = compute_fource(coherence_score, constraint_score)
    boundary_pressure = round(clamp(signal.action_pressure * 0.45 + contamination_risk * 0.35 + ambiguity_score * 0.2), 4)
    next_subspace = collapse_state(current_state, signal, contamination_risk, ambiguity_score)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    if next_subspace == "BRIDGE":
        transition_ready = True
        pending_bridge = f"{source_subspace}_TO_EXECUTION_{ts}"
        recovery_anchor = source_subspace
    else:
        transition_ready = next_subspace in TERMINAL_SUBSPACES
        pending_bridge = None
        if contamination_risk <= 0.35:
            recovery_anchor = "REFLECTIVE"
        else:
            recovery_anchor = source_subspace

    resonance = dict(current_state.get("memory_resonance") or {})
    resonance["hoshi"] = 1.0
    resonance[f"intent::{signal.intent_class}"] = round(max(0.1, 0.4 + signal.action_pressure), 4)
    resonance[signal.role_pressure] = round(max(0.15, 0.35 + signal.emotional_valence * 0.3), 4)

    role_signature = f"{signal.role_pressure}:{next_subspace.lower()}"
    active_capsules = sanitize_capsules(
        current_state.get("active_capsules", []) + signal.capsule_candidates + [next_subspace, "HOSHI"]
    )
    if contamination_risk > 0.35:
        identity_mode = "recovery"
    elif signal.intent_class in {"task", "identity_update", "memory", "chronovisor"}:
        identity_mode = "transition"
    elif ambiguity_score > 0.4:
        identity_mode = "uncertain"
    else:
        identity_mode = "dialogue"

    structured_result: Dict[str, Any] = {}
    notes: List[str] = []

    garden_hit = handle_garden_command(text, db_path=db_path)
    if garden_hit:
        structured_result["garden"] = garden_hit
        notes.append(f"Farmer's Almanac executed ({garden_hit.get('command')}).")

    if looks_like_manifest(text):
        mres = ingest_manifest(text, db_path=db_path)
        structured_result["manifest"] = mres
        notes.append(f"Manifest ingested with {len(mres['inserted_memory_ids'])} memory insert(s).")
        if mres["capsules_detected"]:
            active_capsules = sanitize_capsules(active_capsules + mres["capsules_detected"])
            next_subspace = "ARCHIVE"
            transition_ready = True

    if next_subspace == "ARCHIVE":
        dkey = None
        if signal.intent_class in {"memory", "identity_update"}:
            dkey = re.sub(r"[^a-z0-9_\-]", "_", signal.normalized_text.lower())[:80]
        mid = insert_memory(
            text=signal.normalized_text,
            memory_kind="manifest" if looks_like_manifest(text) else signal.intent_class,
            role_mode=signal.role_pressure,
            anchor_strength=clamp(0.45 + signal.action_pressure * 0.45),
            stability_weight=clamp(0.55 + (1.0 - ambiguity_score) * 0.25),
            drift_risk=clamp(contamination_risk * 0.5 + ambiguity_score * 0.4),
            tags=signal.capsule_candidates or [signal.intent_class, signal.role_pressure],
            dedupe_key=dkey,
            db_path=db_path,
            source_type="conversation_input",
            provenance={"intent_class": signal.intent_class, "role_pressure": signal.role_pressure},
        )
        structured_result["memory_id"] = mid
        notes.append(f"Archived signal as memory #{mid}.")

    if next_subspace == "IDENTITY":
        ckey = re.sub(r"[^a-z0-9_-]", "_", signal.normalized_text.lower())[:80]
        imid = insert_memory(
            text=signal.normalized_text,
            memory_kind="identity_update",
            role_mode="core",
            anchor_strength=0.9,
            stability_weight=0.92,
            drift_risk=0.08,
            tags=["identity_touch", "governance"],
            dedupe_key=f"identity::{ckey}",
            db_path=db_path,
            source_type="identity_conversation_input",
            provenance={"intent_class": signal.intent_class, "role_pressure": signal.role_pressure},
        )
        structured_result["identity_memory_id"] = imid
        notes.append(f"Committed identity-relevant material as memory #{imid}.")

    if next_subspace == "CHRONOVISOR":
        structured_result["chronovisor"] = chronovisor_query(signal.normalized_text, signal, db_path=db_path)
        notes.append("Chronovisor reconstruction completed.")

    if next_subspace == "EXECUTION":
        structured_result["execution"] = {
            "status": "prepared",
            "summary": f"Structured execution plan prepared for: {signal.normalized_text[:180]}",
        }
        notes.append("Execution route prepared.")

    bridge_status = "blocked" if contamination_risk > 0.35 else "planned"
    if contamination_risk > 0.35:
        boundary_type = "hard"
    elif next_subspace in {"IDENTITY", "CHRONOVISOR"}:
        boundary_type = "identity"
    else:
        boundary_type = "soft"

    bridge_id = f"{source_subspace}_TO_{next_subspace}_{ts}"
    response_text = response_for_subspace(next_subspace, signal, current_state)
    bridge_conf = round(clamp(coherence_score * 0.78 + (1.0 - ambiguity_score) * 0.22), 4)
    event_notes = " | ".join(notes) if notes else signal.semantic_payload

    with closing(get_conn(db_path)) as conn, conn:
        conn.execute(
            """
            INSERT INTO bridges (
                bridge_id, source_subspace, target_subspace, trigger_text,
                coherence_min, constraint_max, preserved_invariants_json,
                rollback_anchor, confidence, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bridge_id, source_subspace, next_subspace, signal.semantic_payload[:240],
                0.58, 0.42, json_dumps(["identity_continuity", "provenance", "non_contradiction"]),
                source_subspace, bridge_conf, bridge_status,
            ),
        )
        conn.execute(
            """
            INSERT INTO identity_state (
                identity_mode, active_subspace, coherence_score,
                constraint_score, fource_score, contamination_risk,
                ambiguity_score, role_signature, memory_resonance_json,
                active_capsules_json, boundary_pressure, transition_ready,
                pending_bridge, recovery_anchor, response_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                identity_mode, next_subspace, coherence_score, constraint_score,
                fource_score, contamination_risk, ambiguity_score, role_signature,
                json_dumps(resonance), json_dumps(active_capsules), boundary_pressure,
                1 if transition_ready else 0, pending_bridge, recovery_anchor, response_text,
            ),
        )
        conn.execute(
            """
            INSERT INTO subspace_events (source_subspace, target_subspace, boundary_type, bridge_id, success, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (source_subspace, next_subspace, boundary_type, bridge_id, 1 if bridge_status != "blocked" else 0, event_notes),
        )
        conn.execute(
            """
            INSERT INTO interaction_logs (input_text, response_text, active_subspace, coherence_score, role_signature, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (signal.raw_text, response_text, next_subspace, coherence_score, role_signature, " | ".join(notes)),
        )

    final_state = latest_identity_state(db_path)
    rune_gate = evaluate_hoshi_rune_gate(final_state, payload_text=signal.normalized_text)
    final_state["rune_gate"] = rune_gate

    return {
        "signal": signal.as_dict(),
        "state": final_state,
        "rune_gate": rune_gate,
        "bridge_id": bridge_id,
        "response_text": response_text,
        "structured_result": structured_result,
        "notes": notes,
    }
