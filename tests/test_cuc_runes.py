from __future__ import annotations

from hoshi.cuc_runes import (
    CUC_32_RUNES,
    DARKNESS_BREAKER_MAX,
    HARMONIA_LOCK_MIN,
    compute_sigillum_sha256,
    evaluate_hoshi_rune_gate,
    parse_signed_stave,
)


def test_rune_registry_has_32_unique_entries_and_expected_symmetry():
    assert len(CUC_32_RUNES) == 32
    assert len({r["glyph"] for r in CUC_32_RUNES}) == 32
    assert len({r["name"] for r in CUC_32_RUNES}) == 32
    assert sum(r["sym"] == "signed_vector" for r in CUC_32_RUNES) == 19
    assert sum(r["sym"] == "invariant" for r in CUC_32_RUNES) == 13


def test_rune_gate_admits_low_risk_state_and_returns_current_api_fields():
    verdict = evaluate_hoshi_rune_gate({
        "active_subspace": "ARCHIVE",
        "coherence_score": 0.92,
        "constraint_score": 0.90,
        "fource_score": 0.78,
        "contamination_risk": 0.01,
        "ambiguity_score": 0.05,
    }, payload_text="CIF-000 verified")
    assert verdict["halted"] is False
    assert verdict["sig"] == "ᛡ → ᛥ → ᛪ"
    assert verdict["darkness_dt"] <= DARKNESS_BREAKER_MAX
    assert verdict["breaker_limit"] == DARKNESS_BREAKER_MAX
    assert verdict["harmonia_locked"] is True
    assert len(verdict["sigillum_sha256"]) == 64


def test_rune_gate_halts_high_contamination_and_darkness():
    verdict = evaluate_hoshi_rune_gate({
        "active_subspace": "REFLECTIVE",
        "coherence_score": 0.35,
        "constraint_score": 0.25,
        "fource_score": 0.22,
        "contamination_risk": 0.55,
        "ambiguity_score": 0.60,
    }, payload_text="unverified drift")
    assert verdict["halted"] is True
    assert verdict["status"] == "HALT_BREAKER_TRIPPED"
    assert verdict["darkness_dt"] > DARKNESS_BREAKER_MAX


def test_invariant_rune_cannot_be_inverted():
    tokens, violations = parse_signed_stave("-ᚺ -> ᚠ")
    assert tokens[0]["glyph"] == "ᚺ"
    assert tokens[0]["polarity"] == 1
    assert "INVARIANT_INVERSION_BLOCKED:Hagalaz(ᚺ)" in violations
    assert tokens[1]["glyph"] == "ᚠ"


def test_sigillum_is_deterministic():
    assert compute_sigillum_sha256("hoshi|evidence") == compute_sigillum_sha256("hoshi|evidence")
    assert len(compute_sigillum_sha256("hoshi|evidence")) == 64
