import os
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import urllib.request
import urllib.error

ALMANAC_PATH = Path("data/almanac.json")
ALMANAC_MD_PATH = Path("data/ALMANAC.md")
SEEDS_PATH = Path("data/sweep_seeds.json")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
TURSO_DATABASE_URL = os.environ.get("TURSO_DATABASE_URL", "")
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "")
SWEEP_TOPIC = os.environ.get("SWEEP_TOPIC", "auto")
SWEEP_SOURCE = os.environ.get("SWEEP_SOURCE", "hoshi-autonomous")
MAX_QUEUE_SIZE = 40


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def save_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def select_next_seed(seeds_data: dict) -> str:
    if SWEEP_TOPIC and SWEEP_TOPIC != "auto":
        return SWEEP_TOPIC

    queue = seeds_data.get("queue", [])
    if not queue:
        return "Synthesize open questions and cross-link recent Almanac entries."

    topic = queue.pop(0)
    queue.append(topic)
    seeds_data["queue"] = queue
    return topic


def extract_followup_seed(synthesis: str) -> str:
    candidates = []
    in_open_questions = False

    for raw_line in synthesis.splitlines():
        line = raw_line.strip()
        lower = line.lower()

        if "open question" in lower or "next sweep" in lower:
            in_open_questions = True
            continue

        cleaned = line.lstrip(" -*•#0123456789.)").strip()
        if cleaned.startswith("**") and "**" in cleaned[2:]:
            cleaned = cleaned.replace("**", "").strip()

        if "?" in cleaned and 25 <= len(cleaned) <= 180:
            question = cleaned.split("?")[0].strip() + "?"
            if in_open_questions:
                return question
            candidates.append(question)

    return candidates[-1] if candidates else ""


def render_almanac_markdown(almanac: dict):
    entries = almanac.get("entries", [])
    updated = almanac.get("updated_at") or "Never"
    lines = [
        "# Hoshi Unified Farmer's Almanac",
        "",
        f"- **Last Updated (UTC):** `{updated}`",
        f"- **Total Verified Entries:** `{len(entries)}`",
        "",
        "---",
        "",
    ]

    for entry in reversed(entries):
        entry_id = entry.get("id", "ALM-0000")
        topic = entry.get("topic", "Untitled Sweep")
        timestamp = entry.get("timestamp", "")
        source = entry.get("source", "hoshi-autonomous")
        digest = entry.get("sha256", "")[:16]
        synthesis = entry.get("synthesis", "").strip()

        lines.extend([
            f"## {entry_id} — {topic}",
            f"**Timestamp:** `{timestamp}` | **Source:** `{source}` | **Sigillum:** `{digest}...`",
            "",
            synthesis,
            "",
            "---",
            "",
        ])

    ALMANAC_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    ALMANAC_MD_PATH.write_text("\n".join(lines), encoding="utf-8")


def discover_flash_models(host: str) -> list:
    models = []
    try:
        list_url = f"https://{host}/v1beta/models?key={GEMINI_API_KEY}"
        req = urllib.request.Request(list_url, method="GET")
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for m in data.get("models", []):
            name = m.get("name", "").replace("models/", "")
            methods = m.get("supportedGenerationMethods", [])
            if "generateContent" in methods and "flash" in name and "embedding" not in name:
                models.append(name)
    except Exception as exc:
        print(f"Model discovery warning: {exc}")

    preferred = [
        "gemini-2.5-flash",
        "gemini-3-flash-preview",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
        "gemini-flash-latest",
    ]
    ordered = [m for m in preferred if m in models] + [m for m in models if m not in preferred]
    return ordered or preferred
def query_gemini(prompt: str) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set in GitHub Actions secrets.")

    host = ".".join(["generativelanguage", "googleapis", "com"])
    candidates = discover_flash_models(host)

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 2048},
    }
    encoded_body = json.dumps(body).encode("utf-8")

    last_error = None
    for model_name in candidates:
        path = f"/v1beta/models/{model_name}:generateContent?key={GEMINI_API_KEY}"
        url = f"https://{host}{path}"
        req = urllib.request.Request(
            url,
            data=encoded_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            print(f"Successfully generated sweep using model: {model_name}")
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except urllib.error.HTTPError as err:
            print(f"Model {model_name} returned HTTP {err.code}; trying next candidate...")
            last_error = err

    raise RuntimeError(f"All Gemini candidate models failed. Last error: {last_error}")


def sync_to_turso(entry: dict):
    if not TURSO_DATABASE_URL or not TURSO_AUTH_TOKEN:
        print("Turso secrets not configured; skipping remote DB sync.")
        return

    http_url = TURSO_DATABASE_URL.replace("libsql://", "https://").rstrip("/") + "/v2/pipeline"
    payload = {
        "requests": [
            {
                "type": "execute",
                "stmt": {
                    "sql": (
                        "CREATE TABLE IF NOT EXISTS almanac_sweeps ("
                        "id TEXT PRIMARY KEY, "
                        "timestamp TEXT, "
                        "source TEXT, "
                        "topic TEXT, "
                        "sha256 TEXT UNIQUE, "
                        "status TEXT, "
                        "synthesis TEXT)"
                    )
                },
            },
            {
                "type": "execute",
                "stmt": {
                    "sql": (
                        "INSERT OR IGNORE INTO almanac_sweeps "
                        "(id, timestamp, source, topic, sha256, status, synthesis) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)"
                    ),
                    "args": [
                        {"type": "text", "value": entry["id"]},
                        {"type": "text", "value": entry["timestamp"]},
                        {"type": "text", "value": entry["source"]},
                        {"type": "text", "value": entry["topic"]},
                        {"type": "text", "value": entry["sha256"]},
                        {"type": "text", "value": entry["status"]},
                        {"type": "text", "value": entry["synthesis"]},
                    ],
                },
            },
            {"type": "close"},
        ]
    }
    req = urllib.request.Request(
        http_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TURSO_AUTH_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status == 200:
            print(f"Synced {entry['id']} to Turso ledger.")


def main():
    almanac = load_json(ALMANAC_PATH, {"updated_at": None, "entries": []})
    seeds = load_json(
        SEEDS_PATH,
        {
            "queue": [
                "Emergent coherence metrics in distributed multi-agent ledgers",
                "Self-healing state verification and quarantine patterns in DAG memory",
                "Lightweight semantic indexing for static GitHub Pages knowledge bases",
            ]
        },
    )

    topic = select_next_seed(seeds)
    existing_titles = [e.get("topic", "") for e in almanac["entries"][-15:]]

    prompt = (
        f"You are the autonomous research sweep worker for the Hoshi Almanac.\n"
        f"Sweep Stream: {SWEEP_SOURCE}\n"
        f"Research Focus: {topic}\n"
        f"Recent Almanac Topics (avoid redundancy): {existing_titles}\n\n"
        f"Produce a concise, high-density structured synthesis containing:\n"
        f"1. Core Thesis / Finding\n"
        f"2. Actionable Architectural Implications\n"
        f"3. Verification Criteria & Open Questions for Next Sweep"
    )

    synthesis = query_gemini(prompt)
    content_hash = sha256_text(synthesis)

    known_hashes = {e.get("sha256") for e in almanac["entries"]}
    if content_hash not in known_hashes:
        now = datetime.now(timezone.utc).isoformat()
        entry = {
            "id": f"ALM-{len(almanac['entries']) + 1:04d}",
            "timestamp": now,
            "source": SWEEP_SOURCE,
            "topic": topic,
            "sha256": content_hash,
            "status": "VERIFIED",
            "synthesis": synthesis,
        }
        almanac["entries"].append(entry)
        almanac["updated_at"] = now
        sync_to_turso(entry)

        followup = extract_followup_seed(synthesis)
        normalized_queue = {q.lower() for q in seeds["queue"]}
        normalized_history = {t.lower() for t in existing_titles}

        if (
            followup
            and followup.lower() not in normalized_queue
            and followup.lower() not in normalized_history
            and len(seeds["queue"]) < MAX_QUEUE_SIZE
        ):
            insert_pos = 1 if len(seeds["queue"]) >= 1 else 0
            seeds["queue"].insert(insert_pos, followup)
            print(f"Spawned new follow-up seed: {followup}")

    save_json(ALMANAC_PATH, almanac)
    render_almanac_markdown(almanac)
    save_json(SEEDS_PATH, seeds)
    print(
        f"Sweep complete [{SWEEP_SOURCE}] for topic: {topic} | "
        f"Total Almanac entries: {len(almanac['entries'])} | "
        f"Active seed queue: {len(seeds['queue'])}"
    )


if __name__ == "__main__":
    main()
