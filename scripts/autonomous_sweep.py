import os
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import urllib.request

ALMANAC_PATH = Path("data/almanac.json")
SEEDS_PATH = Path("data/sweep_seeds.json")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
TURSO_DATABASE_URL = os.environ.get("TURSO_DATABASE_URL", "")
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "")
SWEEP_TOPIC = os.environ.get("SWEEP_TOPIC", "auto")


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


def query_gemini(prompt: str) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set in GitHub Actions secrets.")

    host = ".".join(["generativelanguage", "googleapis", "com"])
    path = f"/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    url = f"https://{host}{path}"

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 2048},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["candidates"][0]["content"]["parts"][0]["text"]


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
                        "(id, timestamp, topic, sha256, status, synthesis) "
                        "VALUES (?, ?, ?, ?, ?, ?)"
                    ),
                    "args": [
                        {"type": "text", "value": entry["id"]},
                        {"type": "text", "value": entry["timestamp"]},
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
            "topic": topic,
            "sha256": content_hash,
            "status": "VERIFIED",
            "synthesis": synthesis,
        }
        almanac["entries"].append(entry)
        almanac["updated_at"] = now
        sync_to_turso(entry)

    save_json(ALMANAC_PATH, almanac)
    save_json(SEEDS_PATH, seeds)
    print(f"Sweep complete for topic: {topic} | Total Almanac entries: {len(almanac['entries'])}")


if __name__ == "__main__":
    main()
