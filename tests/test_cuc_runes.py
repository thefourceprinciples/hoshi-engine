from __future__ import annotations

from pathlib import Path

from hoshi.app import create_app
from hoshi.cuc_runes import (
    DARKNESS_THRESHOLD_MAX,
    RUNES_32,
    compute_sigillum_sha256,
    evaluate_hoshi_rune_gate,
)
from hoshi.db import init_db
from hoshi.garden import handle_garden_command, water_framework
from hoshi.router import engine_step


def test_rune_kernel_orthogonality_and_count() -> None:
    assert len(RUNES_32) == 32
    glyphs = [r["glyph"] for r in RUNES_32]
    names = [r["name"] for r in RUNES_32]
    assert len(set(glyphs)) == 32, "All 32 rune glyphs must be visually unique"
    assert len(set(names)) == 32, "All 32 rune names must be unique"

    vectors = [r for r in RUNES_32 if r["symmetry"] == "signed_vector"]
    invariants = [r for r in RUNES_32 if r["symmetry"] == "invariant"]
    assert len(vectors) == 18
    assert len(invariants) == 14


def test_tenebris_breaker_trips_above_threshold() -> None:
    admissible_state = {
        "active_subspace": "ARCHIVE",
        "coherence_score": 0.92,
        "constraint_score": 0.14,
        "fource_score": 0.78,
        "contamination_risk": 0.01,
        "ambiguity_score": 0.05,
    }
    ok_gate = evaluate_hoshi_rune_gate(admissible_state, payload_text="CIF-000 verified")
    assert ok_gate["halted"] is False
    assert ok_gate["signature"] == "ᛢ → ᛥ → ᛪ"
    assert ok_gate["darkness_D"] <= DARKNESS_THRESHOLD_MAX
    assert len(ok_gate["sigillum_sha256"]) == 64

    corrupted_state = {
        "active_subspace": "REFLECTIVE",
        "coherence_score": 0.35,
        "constraint_score": 0.25,
        "fource_score": 0.22,
        "contamination_risk": 0.55,
        "ambiguity_score": 0.60,
    }
    halt_gate = evaluate_hoshi_rune_gate(corrupted_state, payload_text="unverified drift")
    assert halt_gate["halted"] is True
    assert halt_gate["signature"] == "ᛰ → ᚺ → ᛁ"
    assert halt_gate["darkness_D"] > DARKNESS_THRESHOLD_MAX


def test_garden_almanac_preserves_rune_sig_and_sha256(tmp_path: Path) -> None:
    db_file = tmp_path / "test_hoshi_runes.db"
    init_db(db_file)

    cmd = "Plant FR-042 | CUC Gate Test | CORE | Verified deterministic state transition [ᛡ → ᛥ → ᛪ | SHA256:abcdef1234567890]"
    res = handle_garden_command(cmd, db_path=db_file)
    assert res is not None
    assert res["command"] == "PLANT"
    assert res["rune_sig"] == "ᛡ → ᛥ → ᛪ"
    assert res["sha256"] == "abcdef1234567890"

    watered = water_framework("FR-042", level=1, db_path=db_file)
    assert watered is not None
    assert watered["cas_field_card"]["rune_sig"] == "ᛡ → ᛥ → ᛪ"
    assert watered["cas_field_card"]["sigillum_sha256"] == "abcdef1234567890"


def test_engine_step_and_flask_runes_endpoint(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "test_hoshi_api.db"
    init_db(db_file)

    step = engine_step("Archive canonical invariant for Fource-CUC kernel.", db_path=db_file)
    assert "rune_gate" in step
    assert len(step["rune_gate"]["sigillum_sha256"]) == 64
    assert step["rune_gate"]["sigillum_sha256"] == compute_sigillum_sha256(
        f"HOSHI|{step['state']['active_subspace']}|C={step['rune_gate']['coherence_C']:.4f}|D={step['rune_gate']['darkness_D']:.4f}|SIG={step['rune_gate']['signature']}|{step['signal']['normalized_text'][:240]}"
    )

    monkeypatch.setattr("hoshi.app.latest_identity_state", lambda: step["state"])
    app = create_app()
    client = app.test_client()
    resp = client.get("/api/runes")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["kernel"] == "Lumen-Hoshi-CUC-32"
    assert len(data["runes"]) == 32
    assert "active_gate" in data
