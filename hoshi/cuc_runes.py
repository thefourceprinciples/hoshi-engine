from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, List

DARKNESS_THRESHOLD_MAX = 0.150
HARMONIA_LOCK_MIN = 0.850

SUBSPACE_RUNES: Dict[str, str] = {
    "REFLECTIVE": "ᛗ",   # Mannaz — reflective self-audit
    "BRIDGE": "ᛖ",       # Ehwaz — cooperative transition handoff
    "EXECUTION": "ᚱ",    # Raidho — directed execution vector
    "ARCHIVE": "ᛟ",      # Othala — canonical domain persistence
    "IDENTITY": "ᛏ",     # Tiwaz — invariant axiom & governance law
    "CHRONOVISOR": "ᛇ",  # Eihwaz — vertical temporal spine
}

RUNES_32: List[Dict[str, Any]] = [
    {"id": 1,  "glyph": "ᚠ", "unicode": "U+16A0", "name": "Fehu",     "aett": 1, "symmetry": "signed_vector", "role": "state", "cuc_op": "ALLOC_RESOURCE"},
    {"id": 2,  "glyph": "ᚢ", "unicode": "U+16A2", "name": "Uruz",     "aett": 1, "symmetry": "signed_vector", "role": "state", "cuc_op": "INGEST_RAW"},
    {"id": 3,  "glyph": "ᚦ", "unicode": "U+16A6", "name": "Thurisaz", "aett": 1, "symmetry": "signed_vector", "role": "state", "cuc_op": "DEFENSIVE_FILTER"},
    {"id": 4,  "glyph": "ᚨ", "unicode": "U+16A8", "name": "Ansuz",    "aett": 1, "symmetry": "signed_vector", "role": "state", "cuc_op": "PARSE_SIGNAL"},
    {"id": 5,  "glyph": "ᚱ", "unicode": "U+16B1", "name": "Raidho",   "aett": 1, "symmetry": "signed_vector", "role": "state", "cuc_op": "ROUTE_VECTOR"},
    {"id": 6,  "glyph": "ᚲ", "unicode": "U+16B2", "name": "Kenaz",    "aett": 1, "symmetry": "signed_vector", "role": "state", "cuc_op": "FOCUS_COMPUTE"},
    {"id": 7,  "glyph": "ᚷ", "unicode": "U+16B7", "name": "Gebo",     "aett": 1, "symmetry": "invariant",     "role": "state", "cuc_op": "SCHEMA_SYMMETRY"},
    {"id": 8,  "glyph": "ᚹ", "unicode": "U+16B9", "name": "Wunjo",    "aett": 1, "symmetry": "signed_vector", "role": "state", "cuc_op": "AETT_EQUILIBRIUM"},

    {"id": 9,  "glyph": "ᚺ", "unicode": "U+16BA", "name": "Hagalaz",  "aett": 2, "symmetry": "invariant",     "role": "state", "cuc_op": "HARD_RESET"},
    {"id": 10, "glyph": "ᚾ", "unicode": "U+16BE", "name": "Nauthiz",  "aett": 2, "symmetry": "signed_vector", "role": "state", "cuc_op": "CUC_COMPRESS"},
    {"id": 11, "glyph": "ᛁ", "unicode": "U+16C1", "name": "Isa",      "aett": 2, "symmetry": "invariant",     "role": "state", "cuc_op": "FREEZE_STATE"},
    {"id": 12, "glyph": "ᛃ", "unicode": "U+16C3", "name": "Jera",     "aett": 2, "symmetry": "invariant",     "role": "state", "cuc_op": "CAUSAL_CYCLE"},
    {"id": 13, "glyph": "ᛇ", "unicode": "U+16C7", "name": "Eihwaz",   "aett": 2, "symmetry": "invariant",     "role": "state", "cuc_op": "AXIS_ANCHOR"},
    {"id": 14, "glyph": "ᛈ", "unicode": "U+16C8", "name": "Perthro",  "aett": 2, "symmetry": "signed_vector", "role": "state", "cuc_op": "STOCHASTIC_SAMPLE"},
    {"id": 15, "glyph": "ᛉ", "unicode": "U+16C9", "name": "Algiz",    "aett": 2, "symmetry": "signed_vector", "role": "state", "cuc_op": "SILO_GUARD"},
    {"id": 16, "glyph": "ᛊ", "unicode": "U+16CA", "name": "Sowilo",   "aett": 2, "symmetry": "invariant",     "role": "state", "cuc_op": "VECTOR_CLARITY"},

    {"id": 17, "glyph": "ᛏ", "unicode": "U+16CF", "name": "Tiwaz",    "aett": 3, "symmetry": "signed_vector", "role": "state", "cuc_op": "AXIOM_LAW"},
    {"id": 18, "glyph": "ᛒ", "unicode": "U+16D2", "name": "Berkano",  "aett": 3, "symmetry": "signed_vector", "role": "state", "cuc_op": "SANDBOX_CONTAINER"},
    {"id": 19, "glyph": "ᛖ", "unicode": "U+16D6", "name": "Ehwaz",    "aett": 3, "symmetry": "signed_vector", "role": "state", "cuc_op": "KERNEL_UI_SYNC"},
    {"id": 20, "glyph": "ᛗ", "unicode": "U+16D7", "name": "Mannaz",   "aett": 3, "symmetry": "signed_vector", "role": "state", "cuc_op": "SELF_AUDIT"},
    {"id": 21, "glyph": "ᛚ", "unicode": "U+16DA", "name": "Laguz",    "aett": 3, "symmetry": "signed_vector", "role": "state", "cuc_op": "ARCHIVE_TRAVERSAL"},
    {"id": 22, "glyph": "ᛜ", "unicode": "U+16DC", "name": "Ingwaz",   "aett": 3, "symmetry": "invariant",     "role": "state", "cuc_op": "SEED_CAPSULE"},
    {"id": 23, "glyph": "ᛞ", "unicode": "U+16DE", "name": "Dagaz",    "aett": 3, "symmetry": "invariant",     "role": "state", "cuc_op": "PHASE_COMMIT"},
    {"id": 24, "glyph": "ᛟ", "unicode": "U+16DF", "name": "Othala",   "aett": 3, "symmetry": "signed_vector", "role": "state", "cuc_op": "CANON_PERSIST"},

    {"id": 25, "glyph": "ᚪ", "unicode": "U+16AA", "name": "Ordo",     "aett": 4, "symmetry": "signed_vector", "role": "gate",  "cuc_op": "GATE_O"},
    {"id": 26, "glyph": "ᚬ", "unicode": "U+16AC", "name": "Energa",   "aett": 4, "symmetry": "signed_vector", "role": "gate",  "cuc_op": "GATE_E"},
    {"id": 27, "glyph": "ᛯ", "unicode": "U+16EF", "name": "Harmonia", "aett": 4, "symmetry": "invariant",     "role": "gate",  "cuc_op": "GATE_H"},
    {"id": 28, "glyph": "ᛡ", "unicode": "U+16E1", "name": "Nexus",    "aett": 4, "symmetry": "invariant",     "role": "gate",  "cuc_op": "GATE_X"},
    {"id": 29, "glyph": "ᛰ", "unicode": "U+16F0", "name": "Tenebris", "aett": 4, "symmetry": "invariant",     "role": "gate",  "cuc_op": "BREAKER_DT"},
    {"id": 30, "glyph": "ᛢ", "unicode": "U+16E2", "name": "Delta",    "aett": 4, "symmetry": "signed_vector", "role": "gate",  "cuc_op": "DELTA_DIFF"},
    {"id": 31, "glyph": "ᛪ", "unicode": "U+16EA", "name": "Sigillum", "aett": 4, "symmetry": "invariant",     "role": "gate",  "cuc_op": "SHA256_SEAL"},
    {"id": 32, "glyph": "ᛥ", "unicode": "U+16E5", "name": "Speculum", "aett": 4, "symmetry": "invariant",     "role": "gate",  "cuc_op": "BIDIRECTIONAL_CHK"},
]


def compute_sigillum_sha256(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
def evaluate_hoshi_rune_gate(state: Dict[str, Any], payload_text: str = "") -> Dict[str, Any]:
    """Maps Hoshi identity_state metrics onto the 32-Rune CUC Kernel & 4th Ætt Gates."""
    coherence = float(state.get("coherence_score", 0.72) or 0.0)
    constraint = float(state.get("constraint_score", 0.18) or 0.0)
    fource = float(state.get("fource_score", 0.61) or 0.0)
    contam = float(state.get("contamination_risk", 0.02) or 0.0)
    ambiguity = float(state.get("ambiguity_score", 0.12) or 0.0)
    subspace = str(state.get("active_subspace", "REFLECTIVE")).upper()

    darkness = round(
        max(0.0, 0.25 * (1.0 - coherence) + 0.25 * constraint + 0.35 * contam + 0.15 * ambiguity),
        4,
    )
    q_cuc = round((coherence * math.exp(-darkness)) / (1.0 + constraint), 4)

    if contam > 0.35 or darkness > DARKNESS_THRESHOLD_MAX:
        signature = "ᛰ → ᚺ → ᛁ"
        gate_status = "HALT_BREAKER_TRIPPED"
        halted = True
    elif coherence <= 0.0 or fource <= 0.0:
        signature = "ᛡ → ᚾ → ᛉ"
        gate_status = "COLLAPSED_SILO_GUARD"
        halted = True
    elif ambiguity > 0.40:
        signature = "ᛈ → ᛒ → ᛢ"
        gate_status = "SANDBOX_UNCERTAIN"
        halted = False
    else:
        signature = "ᛢ → ᛥ → ᛪ"
        gate_status = "SEALED_ADMISSIBLE"
        halted = False

    seal_input = f"HOSHI|{subspace}|C={coherence:.4f}|D={darkness:.4f}|SIG={signature}|{payload_text[:240]}"
    sigillum = compute_sigillum_sha256(seal_input)

    return {
        "kernel": "Lumen-Hoshi-CUC-32",
        "signature": signature,
        "gate_status": gate_status,
        "halted": halted,
        "subspace_rune": SUBSPACE_RUNES.get(subspace, "ᛗ"),
        "coherence_C": round(coherence, 4),
        "darkness_D": darkness,
        "propensity_Q_CUC": q_cuc,
        "harmonia_locked": coherence >= HARMONIA_LOCK_MIN,
        "sigillum_sha256": sigillum,
    }
