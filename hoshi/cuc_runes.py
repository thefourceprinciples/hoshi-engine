from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

DARKNESS_BREAKER_MAX = 0.150
HARMONIA_LOCK_MIN = 0.850

CUC_32_RUNES: List[Dict[str, Any]] = [
    {"id": 1,  "glyph": "ᚠ", "uni": "U+16A0", "name": "Fehu",     "aett": 1, "sym": "signed_vector", "op": "ALLOC_RESOURCE"},
    {"id": 2,  "glyph": "ᚢ", "uni": "U+16A2", "name": "Uruz",     "aett": 1, "sym": "signed_vector", "op": "INGEST_RAW"},
    {"id": 3,  "glyph": "ᚦ", "uni": "U+16A6", "name": "Thurisaz", "aett": 1, "sym": "signed_vector", "op": "DEFENSIVE_FILTER"},
    {"id": 4,  "glyph": "ᚨ", "uni": "U+16A8", "name": "Ansuz",    "aett": 1, "sym": "signed_vector", "op": "PARSE_SIGNAL"},
    {"id": 5,  "glyph": "ᚱ", "uni": "U+16B1", "name": "Raidho",   "aett": 1, "sym": "signed_vector", "op": "ROUTE_VECTOR"},
    {"id": 6,  "glyph": "ᚲ", "uni": "U+16B2", "name": "Kenaz",    "aett": 1, "sym": "signed_vector", "op": "FOCUS_COMPUTE"},
    {"id": 7,  "glyph": "ᚷ", "uni": "U+16B7", "name": "Gebo",     "aett": 1, "sym": "invariant",     "op": "SCHEMA_SYMMETRY"},
    {"id": 8,  "glyph": "ᚹ", "uni": "U+16B9", "name": "Wunjo",    "aett": 1, "sym": "signed_vector", "op": "AETT_EQUILIBRIUM"},
    {"id": 9,  "glyph": "ᚺ", "uni": "U+16BA", "name": "Hagalaz",  "aett": 2, "sym": "invariant",     "op": "HARD_RESET"},
    {"id": 10, "glyph": "ᚾ", "uni": "U+16BE", "name": "Nauthiz",  "aett": 2, "sym": "signed_vector", "op": "CUC_COMPRESS"},
    {"id": 11, "glyph": "ᛁ", "uni": "U+16C1", "name": "Isa",      "aett": 2, "sym": "invariant",     "op": "FREEZE_STATE"},
    {"id": 12, "glyph": "ᛃ", "uni": "U+16C3", "name": "Jera",     "aett": 2, "sym": "invariant",     "op": "CAUSAL_CYCLE"},
    {"id": 13, "glyph": "ᛇ", "uni": "U+16C7", "name": "Eihwaz",   "aett": 2, "sym": "invariant",     "op": "AXIS_ANCHOR"},
    {"id": 14, "glyph": "ᛈ", "uni": "U+16C8", "name": "Perthro",  "aett": 2, "sym": "signed_vector", "op": "STOCHASTIC_SAMPLE"},
    {"id": 15, "glyph": "ᛉ", "uni": "U+16C9", "name": "Algiz",    "aett": 2, "sym": "signed_vector", "op": "SILO_GUARD"},
    {"id": 16, "glyph": "ᛊ", "uni": "U+16CA", "name": "Sowilo",   "aett": 2, "sym": "invariant",     "op": "VECTOR_CLARITY"},
    {"id": 17, "glyph": "ᛏ", "uni": "U+16CF", "name": "Tiwaz",    "aett": 3, "sym": "signed_vector", "op": "AXIOM_LAW"},
    {"id": 18, "glyph": "ᛒ", "uni": "U+16D2", "name": "Berkano",  "aett": 3, "sym": "signed_vector", "op": "SANDBOX_CONTAINER"},
    {"id": 19, "glyph": "ᛖ", "uni": "U+16D6", "name": "Ehwaz",    "aett": 3, "sym": "signed_vector", "op": "KERNEL_UI_SYNC"},
    {"id": 20, "glyph": "ᛗ", "uni": "U+16D7", "name": "Mannaz",   "aett": 3, "sym": "signed_vector", "op": "SELF_AUDIT"},
    {"id": 21, "glyph": "ᛚ", "uni": "U+16DA", "name": "Laguz",    "aett": 3, "sym": "signed_vector", "op": "ARCHIVE_TRAVERSAL"},
    {"id": 22, "glyph": "ᛜ", "uni": "U+16DC", "name": "Ingwaz",   "aett": 3, "sym": "invariant",     "op": "SEED_CAPSULE"},
    {"id": 23, "glyph": "ᛞ", "uni": "U+16DE", "name": "Dagaz",    "aett": 3, "sym": "invariant",     "op": "PHASE_COMMIT"},
    {"id": 24, "glyph": "ᛟ", "uni": "U+16DF", "name": "Othala",   "aett": 3, "sym": "signed_vector", "op": "CANON_PERSIST"},
    {"id": 25, "glyph": "ᚪ", "uni": "U+16AA", "name": "Ordo",     "aett": 4, "sym": "signed_vector", "op": "GATE_O"},
    {"id": 26, "glyph": "ᚬ", "uni": "U+16AC", "name": "Energa",   "aett": 4, "sym": "signed_vector", "op": "GATE_E"},
    {"id": 27, "glyph": "ᛯ", "uni": "U+16EF", "name": "Harmonia", "aett": 4, "sym": "invariant",     "op": "GATE_H"},
    {"id": 28, "glyph": "ᛡ", "uni": "U+16E1", "name": "Nexus",    "aett": 4, "sym": "invariant",     "op": "GATE_X"},
    {"id": 29, "glyph": "ᛰ", "uni": "U+16F0", "name": "Tenebris", "aett": 4, "sym": "invariant",     "op": "BREAKER_DT"},
    {"id": 30, "glyph": "ᛢ", "uni": "U+16E2", "name": "Delta",    "aett": 4, "sym": "signed_vector", "op": "DELTA_DIFF"},
    {"id": 31, "glyph": "ᛪ", "uni": "U+16EA", "name": "Sigillum", "aett": 4, "sym": "invariant",     "op": "SHA256_SEAL"},
    {"id": 32, "glyph": "ᛥ", "uni": "U+16E5", "name": "Speculum", "aett": 4, "sym": "invariant",     "op": "BIDIRECTIONAL_CHK"},
]

RUNE_BY_GLYPH: Dict[str, Dict[str, Any]] = {r["glyph"]: r for r in CUC_32_RUNES}


def get_rune_by_glyph(glyph: str) -> Optional[Dict[str, Any]]:
    return RUNE_BY_GLYPH.get(glyph)


def compute_sigillum_sha256(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
def evaluate_hoshi_rune_gate(state: Dict[str, Any], payload_text: str = "") -> Dict[str, Any]:
    """Deterministic CUC 32-Rune gate evaluator for Hoshi state transitions."""
    coherence = float(state.get("coherence_score", 0.789))
    constraint = float(state.get("constraint_score", 0.90))
    fource = float(state.get("fource_score", 0.85))
    contam = float(state.get("contamination_risk", 0.0))
    ambiguity = float(state.get("ambiguity_score", 0.0))

    raw_d = (
        0.25 * (1.0 - max(0.0, min(1.0, coherence)))
        + 0.25 * max(0.0, min(1.0, constraint)) * 0.16
        + 0.35 * max(0.0, min(1.0, contam))
        + 0.15 * max(0.0, min(1.0, ambiguity))
    )
    d_t = round(max(0.0, min(1.0, raw_d)), 4)

    if d_t > DARKNESS_BREAKER_MAX or contam > 0.35:
        sig = "ᛰ → ᚺ → ᛁ"
        status = "HALT_BREAKER_TRIPPED"
        halted = True
    elif coherence <= 0.0 or fource <= 0.0:
        sig = "ᛡ → ᚾ → ᛉ"
        status = "COLLAPSED_SILO_GUARD"
        halted = True
    elif ambiguity > 0.40:
        sig = "ᛈ → ᛒ → ᛢ"
        status = "SANDBOX_UNCERTAIN"
        halted = False
    else:
        sig = "ᛢ → ᛥ → ᛪ"
        status = "SEALED_ADMISSIBLE"
        halted = False

    seal_input = f"HOSHI|SUB={state.get('active_subspace', 'REFLECTIVE')}|C={coherence:.4f}|D={d_t:.4f}|SIG={sig}|TXT={payload_text[:240]}"
    sigillum = compute_sigillum_sha256(seal_input)

    return {
        "sig": sig,
        "status": status,
        "halted": halted,
        "coherence": round(coherence, 4),
        "darkness_dt": d_t,
        "breaker_limit": DARKNESS_BREAKER_MAX,
        "sigillum_sha256": sigillum,
    }


def build_almanac_capsule(
    seed: Dict[str, Any],
    origin_node: str = "hoshi-local-node",
    parent_sha256: str = "",
) -> Dict[str, Any]:
    """Packages a verified Farmer's Almanac seed into a tamper-evident federation capsule (Ingwaz ᛜ)."""
    payload = {
        "framework_id": str(seed.get("framework_id", "")).upper().strip(),
        "name": str(seed.get("name", "")).strip(),
        "bed": str(seed.get("bed", "CORE")).upper().strip(),
        "almanac_shelfmark": str(seed.get("almanac_shelfmark", "")).strip(),
        "status": str(seed.get("status", "seed")).lower().strip(),
        "one_line_invariant": str(seed.get("one_line_invariant", "")).strip(),
        "return_phrase": str(seed.get("return_phrase", "")).strip(),
    }
    canonical_str = "|".join(f"{k}={payload[k]}" for k in sorted(payload.keys()))
    sigillum = compute_sigillum_sha256(canonical_str)
    rune_sig = str(seed.get("rune_sig") or "ᛢ → ᛥ → ᛪ").strip()

    return {
        "schema": "LUMEN_ALMANAC_CAPSULE_V1",
        "origin_node": origin_node,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "rune_sig": rune_sig,
        "parent_sigillum_sha256": parent_sha256 or None,
        "payload": payload,
        "sigillum_sha256": sigillum,
    }


def verify_almanac_capsule(capsule: Dict[str, Any]) -> Dict[str, Any]:
    """Customs gate (Algiz ᛉ + Speculum ᛥ + Sigillum ᛪ) verifying incoming federation capsules."""
    if capsule.get("schema") != "LUMEN_ALMANAC_CAPSULE_V1" or not isinstance(capsule.get("payload"), dict):
        return {"admissible": False, "reason": "INVALID_CAPSULE_SCHEMA", "gate_sig": "ᚦ → ᚾ → ᛉ"}

    payload = capsule["payload"]
    required = ("framework_id", "name", "bed", "one_line_invariant")
    if any(not str(payload.get(k, "")).strip() for k in required):
        return {"admissible": False, "reason": "MISSING_REQUIRED_FIELDS", "gate_sig": "ᚦ → ᚾ → ᛉ"}

    ordered_keys = sorted(
        ["framework_id", "name", "bed", "almanac_shelfmark", "status", "one_line_invariant", "return_phrase"]
    )
    canonical_str = "|".join(f"{k}={str(payload.get(k, '')).strip()}" for k in ordered_keys)
    recomputed_sha = compute_sigillum_sha256(canonical_str)
    claimed_sha = str(capsule.get("sigillum_sha256", "")).strip()

    if recomputed_sha != claimed_sha:
        return {
            "admissible": False,
            "reason": "TAMPER_DETECTED_SHA256_MISMATCH",
            "expected_sha256": recomputed_sha,
            "claimed_sha256": claimed_sha,
            "gate_sig": "ᛰ → ᚺ → ᛁ",
        }

    incoming_sig = str(capsule.get("rune_sig", "")).strip()
    if "ᛰ" in incoming_sig or "ᛉ" in incoming_sig:
        return {
            "admissible": False,
            "reason": "UPSTREAM_BREAKER_HALT_PRESENT",
            "gate_sig": "ᛰ → ᚺ → ᛁ",
        }

    return {
        "admissible": True,
        "reason": "VERIFIED_SIGILLUM_MATCH",
        "sigillum_sha256": recomputed_sha,
        "gate_sig": "ᛡ → ᛥ → ᛪ",
    }
