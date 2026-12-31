from __future__ import annotations

import os
import hmac
import json
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import RequestEntityTooLarge

from .cuc_runes import (
    CUC_32_RUNES,
    DARKNESS_BREAKER_MAX,
    HARMONIA_LOCK_MIN,
    build_almanac_capsule,
    evaluate_hoshi_rune_gate,
    verify_almanac_capsule,
)
from .capsule_auth import sign_almanac_capsule
from .db import fetch_latest_state, fetch_recent_memories, init_db
from .garden import get_almanac_list, plant_seed, water_framework
from .garden_archive import build_garden_graph, list_growth_events, propose_relationship
from .router import chronovisor_query, engine_step
from .file_ingest import IngestError, MAX_UPLOAD_BYTES, process_file

APP_NAME = "hoshi-identity-engine"
LOCAL_IP = ".".join(["127", "0", "0", "1"])
PAGES_ORIGIN = "https://thefourceprinciples.github.io"
TRUSTED_ORIGINS = {
    f"http://{LOCAL_IP}:5001",
    f"http://{LOCAL_IP}:8000",
    "http://localhost:5001",
    "http://localhost:8000",
    PAGES_ORIGIN,
}

HOSHI_DIR = Path(__file__).resolve().parent


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES
    app.config["HOSHI_TRUSTED_CAPSULE_KEYS"] = {}
    app.config["HOSHI_CAPSULE_SIGNING_KEY"] = None
    app.config["HOSHI_CAPSULE_SIGNING_KEY_ID"] = None
    app.config["HOSHI_API_TOKEN"] = os.environ.get("HOSHI_API_TOKEN")
    # Environment values are deployment configuration, never capsule-supplied trust.
    trusted_keys_json = os.environ.get("HOSHI_TRUSTED_CAPSULE_KEYS_JSON", "").strip()
    if trusted_keys_json:
        try:
            parsed_keys = json.loads(trusted_keys_json)
            if not isinstance(parsed_keys, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in parsed_keys.items()):
                raise ValueError("trusted key registry must be a JSON object of key IDs to base64 public keys")
            app.config["HOSHI_TRUSTED_CAPSULE_KEYS"] = parsed_keys
        except (json.JSONDecodeError, ValueError) as exc:
            raise RuntimeError("Invalid HOSHI_TRUSTED_CAPSULE_KEYS_JSON configuration") from exc
    app.config["HOSHI_CAPSULE_SIGNING_KEY"] = os.environ.get("HOSHI_CAPSULE_SIGNING_KEY")
    app.config["HOSHI_CAPSULE_SIGNING_KEY_ID"] = os.environ.get("HOSHI_CAPSULE_SIGNING_KEY_ID")
    if config:
        app.config.update(config)
    init_db()

    def authorize_browser_mutation():
        """Protect browser-originated writes; CORS alone is not authorization."""
        origin = request.headers.get("Origin")
        if origin and origin not in TRUSTED_ORIGINS:
            return jsonify({"error": "Untrusted browser origin."}), 403
        if origin == PAGES_ORIGIN:
            configured_token = app.config.get("HOSHI_API_TOKEN")
            if not configured_token:
                return jsonify({
                    "error": "Lumen-to-Hoshi writes are disabled until HOSHI_API_TOKEN is configured."
                }), 503
            supplied_token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            if not hmac.compare_digest(supplied_token, str(configured_token)):
                return jsonify({"error": "Valid Hoshi API bearer token required."}), 401
        return None

    @app.after_request
    def add_cors_headers(response):
        origin = request.headers.get("Origin", "")
        if origin in TRUSTED_ORIGINS:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Filename"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.route("/", methods=["GET"])
    def index():
        ui_path = HOSHI_DIR / "index.html"
        if ui_path.exists():
            return send_from_directory(str(HOSHI_DIR), "index.html")
        return jsonify({"status": "ok", "service": APP_NAME, "port": 5001})

    @app.route("/api/files/parse", methods=["POST", "OPTIONS"])
    def api_file_parse():
        if request.method == "OPTIONS":
            return ("", 204)
        denied = authorize_browser_mutation()
        if denied:
            return denied
        configured_token = os.environ.get("HOSHI_INGEST_TOKEN")
        if configured_token:
            supplied_token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            if not hmac.compare_digest(supplied_token, configured_token):
                return jsonify({"error": "Valid Hoshi ingest bearer token required."}), 401
        elif request.remote_addr not in {"127.0.0.1", "::1"}:
            return jsonify({"error": "File ingestion is local-only until HOSHI_INGEST_TOKEN is configured."}), 403
        filename = request.headers.get("X-Filename", "")
        if not filename.strip():
            return jsonify({"error": "X-Filename header is required."}), 400
        try:
            result = process_file(request.stream, filename)
            return jsonify(result)
        except IngestError as exc:
            message = str(exc)
            status = 413 if "2 GiB file-size limit" in message else 422
            return jsonify({"error": message}), status
        except RequestEntityTooLarge:
            return jsonify({"error": "Upload exceeds the 2 GiB file-size limit."}), 413

    @app.errorhandler(RequestEntityTooLarge)
    def handle_upload_too_large(_error):
        return jsonify({"error": "Upload exceeds the 2 GiB file-size limit."}), 413

    @app.route("/health", methods=["GET"])
    def health():
        st = fetch_latest_state() or {}
        gate = evaluate_hoshi_rune_gate(st, "HEALTH_CHECK")
        return jsonify({
            "status": "ok",
            "active_subspace": st.get("active_subspace", "REFLECTIVE"),
            "coherence_score": st.get("coherence_score", 0.789),
            "rune_sig": gate["sig"],
            "sigillum_sha256": gate["sigillum_sha256"],
        })

    @app.route("/api/state", methods=["GET"])
    def api_state():
        st = fetch_latest_state() or {}
        st["rune_gate"] = evaluate_hoshi_rune_gate(st, "STATE_INSPECT")
        return jsonify(st)

    @app.route("/api/runes", methods=["GET"])
    def api_runes():
        st = fetch_latest_state() or {}
        return jsonify({
            "kernel": "Lumen-Hoshi-CUC-32",
            "constants": {
                "darkness_threshold_max": DARKNESS_BREAKER_MAX,
                "harmonia_lock_min": HARMONIA_LOCK_MIN,
            },
            "active_gate": evaluate_hoshi_rune_gate(st, "RUNE_SCHEMA"),
            "runes": CUC_32_RUNES,
        })

    @app.route("/api/command", methods=["POST", "OPTIONS"])
    @app.route("/api/respond", methods=["POST", "OPTIONS"])
    def api_command():
        if request.method == "OPTIONS":
            return ("", 204)
        denied = authorize_browser_mutation()
        if denied:
            return denied
        data = request.get_json(silent=True) or {}
        text = str(data.get("text", "")).strip()
        if not text:
            return jsonify({"error": "Missing 'text' field"}), 400
        result = engine_step(text)
        return jsonify(result)

    @app.route("/api/almanac", methods=["GET"])
    def api_almanac():
        return jsonify(get_almanac_list())

    @app.route("/api/garden/graph", methods=["GET"])
    def api_garden_graph():
        return jsonify(build_garden_graph())

    @app.route("/api/garden/records/<fr_id>/history", methods=["GET"])
    def api_garden_record_history(fr_id: str):
        events = list_growth_events(framework_id=fr_id)
        if not events:
            return jsonify({"error": f"{fr_id.upper()} has no Garden history or does not exist."}), 404
        return jsonify({
            "framework_id": fr_id.upper(),
            "history_semantics": "Append-only snapshots; baseline_snapshot records only the state visible at migration time.",
            "events": events,
        })

    @app.route("/api/garden/relationships", methods=["POST", "OPTIONS"])
    def api_garden_relationships():
        if request.method == "OPTIONS":
            return ("", 204)
        denied = authorize_browser_mutation()
        if denied:
            return denied
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return jsonify({"error": "A JSON object is required."}), 400
        try:
            relationship = propose_relationship(
                source_framework_id=data.get("source_framework_id", ""),
                target_framework_id=data.get("target_framework_id", ""),
                relation_type=data.get("relation_type", ""),
                description=data.get("description", ""),
                created_by=data.get("created_by", "hoshi-api-client"),
                evidence_refs=data.get("evidence_refs", []),
                provenance=data.get("provenance", {}),
            )
        except KeyError as exc:
            return jsonify({"error": str(exc).strip("'")}), 404
        except (TypeError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({
            "status": "proposed",
            "authority": "none",
            "relationship": relationship,
            "notice": "This edge is unreviewed and does not establish truth, endorsement, or promotion.",
        }), 201

    @app.route("/api/cas/<fr_id>", methods=["GET"])
    def api_cas(fr_id: str):
        res = water_framework(fr_id, level=1)
        if not res:
            return jsonify({"error": f"{fr_id} not found"}), 404
        return jsonify(res)

    @app.route("/api/memories", methods=["GET"])
    @app.route("/api/memory", methods=["GET"])
    def api_memories():
        return jsonify(fetch_recent_memories(limit=50))

    @app.route("/api/timeline", methods=["POST", "OPTIONS"])
    def api_timeline():
        if request.method == "OPTIONS":
            return ("", 204)
        denied = authorize_browser_mutation()
        if denied:
            return denied
        data = request.get_json(silent=True) or {}
        text = str(data.get("text", "")).strip()
        if not text:
            return jsonify({"error": "Missing 'text' field"}), 400
        return jsonify(chronovisor_query(text))

    @app.route("/api/capsule/export/<fr_id>", methods=["GET"])
    def api_capsule_export(fr_id: str):
        res = water_framework(fr_id, level=2)
        if not res:
            return jsonify({"error": f"{fr_id} not found"}), 404
        signing_key = app.config.get("HOSHI_CAPSULE_SIGNING_KEY")
        signing_key_id = app.config.get("HOSHI_CAPSULE_SIGNING_KEY_ID")
        if not signing_key or not signing_key_id:
            return jsonify({
                "error": "Authenticated capsule export is unavailable: signing key configuration is missing."
            }), 503
        try:
            capsule = build_almanac_capsule(res)
            return jsonify(sign_almanac_capsule(
                capsule, key_id=signing_key_id, private_key=signing_key
            ))
        except (TypeError, ValueError) as exc:
            app.logger.error("Capsule signing configuration is invalid: %s", exc)
            return jsonify({"error": "Authenticated capsule export could not be completed."}), 503

    @app.route("/api/capsule/import", methods=["POST", "OPTIONS"])
    def api_capsule_import():
        if request.method == "OPTIONS":
            return ("", 204)
        denied = authorize_browser_mutation()
        if denied:
            return denied
        capsule = request.get_json(silent=True) or {}
        verdict = verify_almanac_capsule(
            capsule,
            trusted_public_keys=app.config.get("HOSHI_TRUSTED_CAPSULE_KEYS", {}),
        )
        if not verdict["admissible"]:
            return jsonify({"status": "quarantined", "verification": verdict}), 422

        p = capsule["payload"]
        planted = plant_seed(
            fr_id=p["framework_id"],
            name=p["name"],
            invariant=p["one_line_invariant"],
            bed=p.get("bed", "CORE"),
            status=p.get("status", "seed"),
            return_phrase=p.get("return_phrase", ""),
            rune_sig=verdict["gate_sig"],
            sha256=verdict["sigillum_sha256"],
        )
        return jsonify({"status": "merged", "verification": verdict, "record": planted})

    return app


app = create_app()

if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host=LOCAL_IP, port=5001, debug=debug_mode)
