from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify, render_template_string, request, send_file

from . import __version__
from .cuc_runes import DARKNESS_THRESHOLD_MAX, HARMONIA_LOCK_MIN, RUNES_32, evaluate_hoshi_rune_gate
from .db import (
    init_db,
    latest_identity_state,
    recent_chronovisor_queries,
    recent_events,
    recent_memories,
    recent_parsed_signals,
)
from .garden import list_garden_seeds, water_framework
from .parser import normalize_text, parse_signal
from .router import chronovisor_query, engine_step

APP_NAME = "Hoshi Identity Engine"
HOSHI_INDEX_PATH = Path(__file__).resolve().parent / "index.html"

TRUSTED_ORIGINS = {
    "null",
    "https://github.io",
    "https://github.io",
    "http://127.0.0.1:5001",
    "http://localhost:5001",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
}


def create_app() -> Flask:
    init_db()
    app = Flask(__name__)
    app.config["JSON_SORT_KEYS"] = False

    @app.after_request
    def add_security_and_cors_headers(response):
        origin = request.headers.get("Origin", "")
        if origin in TRUSTED_ORIGINS or origin.endswith(".github.io"):
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.route("/", methods=["GET", "POST"])
    def index():
        if request.method == "GET" and HOSHI_INDEX_PATH.exists():
            return send_file(HOSHI_INDEX_PATH)

        last_result = None
        prefill_text = ""
        if request.method == "POST":
            prefill_text = request.form.get("text", "")
            if normalize_text(prefill_text):
                last_result = engine_step(prefill_text)
        st = latest_identity_state()
        st["rune_gate"] = evaluate_hoshi_rune_gate(st)
        return render_template_string(
            FALLBACK_DASHBOARD_HTML,
            app_name=f"{APP_NAME} v{__version__}",
            state=st,
            events=recent_events(),
            signals=recent_parsed_signals(),
            memories=recent_memories(),
            almanac=list_garden_seeds(),
            chronovisor_queries=recent_chronovisor_queries(),
            last_result=last_result,
            prefill_text=prefill_text,
        )

    @app.route("/api/respond", methods=["POST", "OPTIONS"])
    @app.route("/api/command", methods=["POST", "OPTIONS"])
    def api_respond():
        if request.method == "OPTIONS":
            return ("", 204)
        payload = request.get_json(silent=True) or {}
        text = payload.get("text", "")
        if not normalize_text(text):
            return jsonify({"error": "Missing text."}), 400
        return jsonify(engine_step(text))

    @app.route("/api/state", methods=["GET"])
    def api_state():
        st = latest_identity_state()
        st["rune_gate"] = evaluate_hoshi_rune_gate(st)
        return jsonify(st)

    @app.route("/api/runes", methods=["GET"])
    def api_runes():
        st = latest_identity_state()
        return jsonify({
            "schema_version": "1.0.0",
            "kernel": "Lumen-Hoshi-CUC-32",
            "constants": {
                "darkness_threshold_max": DARKNESS_THRESHOLD_MAX,
                "harmonia_lock_min": HARMONIA_LOCK_MIN,
                "coherence_formula": "C = O * E * H * X",
            },
            "active_gate": evaluate_hoshi_rune_gate(st),
            "runes": RUNES_32,
        })

    @app.route("/api/timeline", methods=["POST", "OPTIONS"])
    def api_timeline():
        if request.method == "OPTIONS":
            return ("", 204)
        payload = request.get_json(silent=True) or {}
        text = payload.get("text", "")
        if not normalize_text(text):
            return jsonify({"error": "Missing text."}), 400
        signal = parse_signal(text)
        return jsonify(chronovisor_query(signal.normalized_text, signal))

    @app.route("/api/memory", methods=["GET"])
    @app.route("/api/memories", methods=["GET"])
    def api_memory():
        return jsonify(recent_memories(limit=50))

    @app.route("/api/almanac", methods=["GET"])
    def api_almanac():
        return jsonify(list_garden_seeds())

    @app.route("/api/cas/<fr_id>", methods=["GET"])
    def api_cas(fr_id: str):
        res = water_framework(fr_id, level=1)
        if not res:
            return jsonify({"error": f"{fr_id} not found"}), 404
        return jsonify(res["cas_field_card"])

    @app.route("/health", methods=["GET"])
    def health():
        st = latest_identity_state()
        gate = evaluate_hoshi_rune_gate(st)
        return jsonify({
            "status": "ok",
            "app": APP_NAME,
            "version": __version__,
            "active_subspace": st.get("active_subspace"),
            "coherence_score": st.get("coherence_score"),
            "rune_sig": gate["signature"],
            "sigillum_sha256": gate["sigillum_sha256"],
        })

    return app


FALLBACK_DASHBOARD_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ app_name }}</title>
<style>
  body { margin:0; font-family:system-ui,sans-serif; background:#0d1117; color:#e6edf3; padding:20px; }
  .wrap { max-width:1300px; margin:0 auto; }
  .panel { background:#161b22; border:1px solid #30363d; border-radius:12px; padding:16px; margin-top:16px; }
</style></head><body><div class="wrap">
  <h1>{{ app_name }} [{{ state.rune_gate.signature }}]</h1>
  <div class="panel">Place <code>hoshi/index.html</code> in your <code>hoshi/</code> folder to load the full Hoshi Core Workstation UI.</div>
</div></body></html>"""
