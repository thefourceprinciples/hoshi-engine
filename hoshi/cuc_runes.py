from __future__ import annotations
import hashlib
import math
from .capsule_auth import verify_capsule_signature
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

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
    return RUNE_BY_GLYPH.get(glyph.lstrip("+-~").strip())

def compute_sigillum_sha256(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()

def parse_signed_stave(stave: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    tokens, violations = [], []
    for raw in [t.strip() for t in stave.replace("->", "→").replace(",", "→").split("→") if t.strip()]:
        pol = -1 if raw.startswith(("-", "~")) else 1
        g = raw.lstrip("+-~").strip()
        meta = RUNE_BY_GLYPH.get(g)
        if not meta:
            violations.append(f"UNKNOWN_RUNE:{raw}")
            continue
        if pol == -1 and meta["sym"] == "invariant":
            violations.append(f"INVARIANT_INVERSION_BLOCKED:{meta['name']}({g})")
            pol = 1
        tokens.append({"glyph": g, "display": f"-{g}" if pol == -1 else g, "polarity": pol, "op": f"{'MERK:' if pol == -1 else ''}{meta['op']}"})
    return tokens, violations
def evaluate_hoshi_rune_gate(state: Dict[str, Any], payload_text: str = "") -> Dict[str, Any]:
    """Evaluate CUC inputs; reject non-finite values before any clamping."""
    defaults = {
        "coherence_score": 0.789,
        "constraint_score": 0.90,
        "fource_score": 0.85,
        "contamination_risk": 0.0,
        "ambiguity_score": 0.0,
    }
    parsed: Dict[str, float] = {}
    invalid_fields: List[str] = []
    for key, default in defaults.items():
        try:
            value = float(state.get(key, default))
        except (TypeError, ValueError, OverflowError):
            invalid_fields.append(key)
            continue
        if not math.isfinite(value):
            invalid_fields.append(key)
            continue
        parsed[key] = max(0.0, min(1.0, value))

    if invalid_fields:
        sig = "ᛰ → ᚺ → ᛁ"
        invalid_detail = ",".join(sorted(invalid_fields))
        seal_in = f"HOSHI|INVALID_NUMERIC_INPUT|FIELDS={invalid_detail}|TXT={payload_text[:240]}"
        return {
            "sig": sig,
            "status": "INVALID_NUMERIC_INPUT",
            "halted": True,
            "merkstave_faults": ["-ᛉ"],
            "coherence": None,
            "darkness_dt": 1.0,
            "breaker_limit": DARKNESS_BREAKER_MAX,
            "harmonia_locked": False,
            "numeric_input_valid": False,
            "invalid_numeric_fields": sorted(invalid_fields),
            "sigillum_sha256": compute_sigillum_sha256(seal_in),
        }

    c = parsed["coherence_score"]
    k = parsed["constraint_score"]
    f = parsed["fource_score"]
    contam = parsed["contamination_risk"]
    ambig = parsed["ambiguity_score"]

    faults: List[str] = []
    if contam > 0.15: faults.append("-ᛉ")   # Merkstave Algiz: silo/contamination breach
    if ambig > 0.40: faults.append("-ᚨ")    # Merkstave Ansuz: semantic distortion
    if k < 0.50: faults.append("-ᚾ")        # Merkstave Nauthiz: constraint deadlock

    merk_pen = min(0.24, len(faults) * 0.08)
    d_t = round(max(0.0, min(1.0, 0.25 * (1.0 - c) + 0.04 * k + 0.35 * contam + 0.15 * ambig + merk_pen)), 4)

    if d_t > DARKNESS_BREAKER_MAX or contam > 0.35:
        sig, status, halted = "ᛰ → ᚺ → ᛁ", "HALT_BREAKER_TRIPPED", True
    elif c <= 0.0 or f <= 0.0:
        sig, status, halted = "ᛡ → ᚾ → ᛉ", "COLLAPSED_SILO_GUARD", True
    elif faults:
        sig, status, halted = f"{faults[0]} → ᚾ → ᛉ", "MERKSTAVE_QUARANTINE", True
    elif c >= HARMONIA_LOCK_MIN and k >= HARMONIA_LOCK_MIN:
        sig, status, halted = "ᛡ → ᛥ → ᛪ", "HARMONIA_WITNESS_LOCKED", False
    else:
        sig, status, halted = "ᛢ → ᛥ → ᛪ", "SEALED_ADMISSIBLE", False

    seal_in = f"HOSHI|SUB={state.get('active_subspace', 'REFLECTIVE')}|C={c:.4f}|D={d_t:.4f}|SIG={sig}|TXT={payload_text[:240]}"
    return {
        "sig": sig, "status": status, "halted": halted, "merkstave_faults": faults,
        "coherence": round(c, 4), "darkness_dt": d_t, "breaker_limit": DARKNESS_BREAKER_MAX,
        "harmonia_locked": (c >= HARMONIA_LOCK_MIN and not halted),
        "numeric_input_valid": True, "invalid_numeric_fields": [],
        "sigillum_sha256": compute_sigillum_sha256(seal_in),
    }

def build_almanac_capsule(seed: Dict[str, Any], origin_node: str = "hoshi-local-node", parent_sha256: str = "") -> Dict[str, Any]:
    payload = {k: str(seed.get(k, "CORE" if k == "bed" else "seed" if k == "status" else "")).strip()
               for k in ("framework_id", "name", "bed", "almanac_shelfmark", "status", "one_line_invariant", "return_phrase")}
    payload["framework_id"], payload["bed"], payload["status"] = payload["framework_id"].upper(), payload["bed"].upper(), payload["status"].lower()
    canonical = "|".join(f"{k}={payload[k]}" for k in sorted(payload))
    return {"schema": "LUMEN_ALMANAC_CAPSULE_V1", "origin_node": origin_node, "exported_at": datetime.now(timezone.utc).isoformat(),
            "rune_sig": str(seed.get("rune_sig") or "ᛢ → ᛥ → ᛪ").strip(), "parent_sigillum_sha256": parent_sha256 or None,
            "payload": payload, "sigillum_sha256": compute_sigillum_sha256(canonical)}

def verify_almanac_capsule(capsule: Dict[str, Any], trusted_public_keys: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if capsule.get("schema") != "LUMEN_ALMANAC_CAPSULE_V1" or not isinstance(capsule.get("payload"), dict):
        return {"admissible": False, "reason": "INVALID_CAPSULE_SCHEMA", "gate_sig": "ᚦ → ᚾ → ᛉ"}
    p = capsule["payload"]
    if any(not str(p.get(k, "")).strip() for k in ("framework_id", "name", "bed", "one_line_invariant")):
        return {"admissible": False, "reason": "MISSING_REQUIRED_FIELDS", "gate_sig": "ᚦ → ᚾ → ᛉ"}
    keys = sorted(["framework_id", "name", "bed", "almanac_shelfmark", "status", "one_line_invariant", "return_phrase"])
    expected = compute_sigillum_sha256("|".join(f"{k}={str(p.get(k, '')).strip()}" for k in keys))
    claimed = str(capsule.get("sigillum_sha256", "")).strip()
    if expected != claimed:
        return {"admissible": False, "reason": "TAMPER_DETECTED_SHA256_MISMATCH", "expected_sha256": expected, "claimed_sha256": claimed, "gate_sig": "ᛰ → ᚺ → ᛁ"}
    tokens, violations = parse_signed_stave(str(capsule.get("rune_sig", "")))
    if violations or any(t["polarity"] == -1 or t["glyph"] in ("ᛰ", "ᛉ") for t in tokens):
        return {"admissible": False, "reason": "MERKSTAVE_OR_BREAKER_HALT_PRESENT", "invariant_violations": violations, "gate_sig": "ᛰ → ᚺ → ᛁ"}
    authenticity = verify_capsule_signature(capsule, trusted_public_keys=trusted_public_keys or {})
    if not authenticity["verified"]:
        return {
            "admissible": False,
            "reason": authenticity["reason"],
            "authenticity": authenticity,
            "sigillum_sha256": expected,
            "gate_sig": "ᚦ → ᚾ → ᛉ",
        }
    return {
        "admissible": True,
        "reason": "VERIFIED_SIGILLUM_AND_AUTHENTICITY",
        "sigillum_sha256": expected,
        "authenticity": authenticity,
        "gate_sig": "ᛡ → ᛥ → ᛪ",
    }
