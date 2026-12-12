import os
import sys
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import urllib.request
import urllib.error

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from hoshi.cuc_runes import (
    DARKNESS_BREAKER_MAX,
    evaluate_hoshi_rune_gate,
    build_almanac_capsule,
    verify_almanac_capsule,
)
from hoshi.vault_hunter import _build_api_url, safe_fetch_json

ALMANAC_PATH = Path("data/almanac.json")
ALMANAC_MD_PATH = Path("data/ALMANAC.md")
SEEDS_PATH = Path("data/sweep_seeds.json")
QUEUE_MD_PATH = Path("RESEARCH_QUEUE.md")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
TURSO_DATABASE_URL = os.environ.get("TURSO_DATABASE_URL", "")
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "")
SWEEP_TOPIC = os.environ.get("SWEEP_TOPIC", "auto")
SWEEP_SOURCE = os.environ.get("SWEEP_SOURCE", "hoshi-autonomous")
MAX_QUEUE_SIZE = 40

INJECTION_MARKERS = (
    "ignore previous instructions",
    "system prompt",
    "override protocol",
    "<script",
    "jailbreak",
    "disregard all prior",
)

HEDGE_MARKERS = (
    "i don't know",
    "cannot verify",
    "as an ai",
    "speculative",
    "unconfirmed",
    "might be",
)

def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default

def save_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def sha256_text(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()

def ingest_research_queue(seeds_data: dict) -> int:
    """Promotes pending Lumen topics and newly [HARVESTED] Chronovisor anchors into data/sweep_seeds.json."""
    if not QUEUE_MD_PATH.exists():
        return 0

    lines = QUEUE_MD_PATH.read_text(encoding="utf-8").splitlines()
    queue = seeds_data.setdefault("queue", [])
    seen_hashes = set(seeds_data.setdefault("harvested_hashes", []))
    normalized_queue = {q.lower() for q in queue}

    updated_lines = []
    added = 0

    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            updated_lines.append(raw)
            continue

        if line.startswith("[HARVESTED]"):
            body = line[len("[HARVESTED]"):].strip()
            parts = [p.strip() for p in body.split("|")]
            topic = parts[0] if parts else ""
            mode = parts[1] if len(parts) > 1 else "HARVEST"
            sources = parts[2] if len(parts) > 2 else ""
            sha_part = next((p for p in parts if p.upper().startswith("SHA256:")), "")
            sha_val = sha_part.split(":", 1)[1].strip() if ":" in sha_part else sha256_text(body)[:12]

            if topic and sha_val not in seen_hashes:
                seed_prompt = f"Synthesize Tier-A Chronovisor harvest: {topic} ({mode}, {sources})"
                if seed_prompt.lower() not in normalized_queue:
                    queue.insert(0, seed_prompt)
                    normalized_queue.add(seed_prompt.lower())
                    added += 1
                seen_hashes.add(sha_val)
            updated_lines.append(raw)
        elif not line.startswith(("[QUEUED_ALMANAC]", "[ALMANAC_SYNTHESIZED]", "[QUARANTINED_ALMANAC]")):
            clean_topic = line.lstrip("-*•[]xX ").split("|")[0].strip()
            if len(clean_topic) >= 6 and clean_topic.lower() not in normalized_queue:
                queue.insert(0, clean_topic)
                normalized_queue.add(clean_topic.lower())
                added += 1
            updated_lines.append(f"[QUEUED_ALMANAC] {line}")
        else:
            updated_lines.append(raw)

    seeds_data["harvested_hashes"] = sorted(seen_hashes)[-200:]
    if added:
        QUEUE_MD_PATH.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
        print(f"Ingested {added} new research topic(s) from RESEARCH_QUEUE.md into front of seed queue.")
    return added

def sync_autonomous_to_research_queue(entry: dict, followup: str = "") -> None:
    """Mirrors completed ALM-XXXX sweeps and newly spawned follow-up seeds back into RESEARCH_QUEUE.md."""
    existing = QUEUE_MD_PATH.read_text(encoding="utf-8").splitlines() if QUEUE_MD_PATH.exists() else [
        "# HOSHI CHRONOVISOR // AUTONOMOUS RESEARCH QUEUE"
    ]
    lower_blob = "\n".join(existing).lower()
    changed = False

    digest_short = str(entry.get("sigillum_sha256") or entry.get("sha256") or "")[:12]
    witness_count = len(entry.get("witnesses") or [])
    status_tag = "[QUARANTINED_ALMANAC]" if entry.get("status") == "QUARANTINED" else "[ALMANAC_SYNTHESIZED]"
    completed_line = (
        f"{status_tag} {entry['id']}: {entry['topic']} | "
        f"{entry.get('source', 'hoshi-autonomous').upper()} | {witness_count}_SOURCES | SHA256:{digest_short}"
    )

    if digest_short and digest_short.lower() not in lower_blob:
        existing.append(completed_line)
        changed = True

    if followup and followup.lower() not in lower_blob:
        existing.append(f"[QUEUED_ALMANAC] {followup} | SPAWNED_FOLLOWUP")
        changed = True

    if changed:
        QUEUE_MD_PATH.write_text("\n".join(existing) + "\n", encoding="utf-8")
        print(f"Mirrored {entry['id']} and follow-up state back to RESEARCH_QUEUE.md.")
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

def _reconstruct_openalex_abstract(inverted_index: dict) -> str:
    if not isinstance(inverted_index, dict) or not inverted_index:
        return ""
    pos_map = {}
    for word, positions in inverted_index.items():
        for pos in positions:
            pos_map[pos] = word
    words = [pos_map[i] for i in sorted(pos_map.keys())]
    return " ".join(words)[:650]

def fetch_primary_witnesses(topic: str) -> list:
    witnesses = []
    try:
        oa_url = _build_api_url(
            "api.openalex.org",
            "/works",
            {
                "search": topic[:140],
                "per-page": "3",
                "mailto": "research@thefourceprinciples.org",
            },
        )
        oa_data = safe_fetch_json(oa_url)
        for work in oa_data.get("results", []):
            title = work.get("title") or "Untitled Work"
            year = work.get("publication_year") or "n.d."
            doi = work.get("doi") or work.get("id") or ""
            abstract = _reconstruct_openalex_abstract(work.get("abstract_inverted_index") or {})
            witnesses.append({
                "catalog": "OpenAlex",
                "title": title,
                "year": str(year),
                "url": doi,
                "abstract": abstract,
            })
    except Exception as exc:
        print(f"OpenAlex grounding warning: {exc}")

    try:
        ia_url = _build_api_url(
            "archive.org",
            "/advancedsearch.php",
            {
                "q": f"({topic[:100]}) AND mediatype:texts",
                "fl[]": "identifier,title,date",
                "rows": "2",
                "page": "1",
                "output": "json",
            },
        )
        ia_data = safe_fetch_json(ia_url)
        for doc in ia_data.get("response", {}).get("docs", []):
            ident = doc.get("identifier", "")
            if not ident:
                continue
            detail_url = _build_api_url("archive.org", f"/details/{ident}", {})
            witnesses.append({
                "catalog": "InternetArchive",
                "title": doc.get("title") or ident,
                "year": str(doc.get("date") or "n.d.")[:10],
                "url": detail_url,
                "abstract": "",
            })
    except Exception as exc:
        print(f"Internet Archive grounding warning: {exc}")

    print(f"Retrieved {len(witnesses)} whitelisted primary witnesses for topic.")
    return witnesses

def evaluate_sweep_cuc(topic: str, synthesis: str, witness_count: int = 0) -> dict:
    lower = synthesis.lower()
    has_thesis = "core thesis" in lower or "finding" in lower
    has_impl = "implication" in lower or "architectural" in lower
    has_verif = "verification" in lower or "open question" in lower
    structure_hits = sum([has_thesis, has_impl, has_verif])

    length_ok = 250 <= len(synthesis) <= 14000
    witness_bonus = min(0.08, witness_count * 0.02)
    coherence = 0.54 + (0.11 * structure_hits) + witness_bonus + (0.06 if length_ok else -0.15)
    coherence = max(0.0, min(0.99, coherence))

    contam_hits = sum(1 for m in INJECTION_MARKERS if m in lower)
    contamination_risk = min(1.0, contam_hits * 0.45)

    hedge_hits = sum(1 for m in HEDGE_MARKERS if m in lower)
    ambiguity_score = min(1.0, hedge_hits * 0.12)

    state = {
        "active_subspace": "CHRONOVISOR" if "chronovisor" in SWEEP_SOURCE else "ARCHIVE",
        "coherence_score": coherence,
        "constraint_score": 0.88 if structure_hits == 3 else 0.55,
        "fource_score": 0.85,
        "contamination_risk": contamination_risk,
        "ambiguity_score": ambiguity_score,
    }
    return evaluate_hoshi_rune_gate(state, payload_text=f"{topic}\n{synthesis}")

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
        f"- **Total Entries:** `{len(entries)}` | **CUC Breaker Limit:** `D(t) <= {DARKNESS_BREAKER_MAX:.3f}`",
        "",
        "---",
        "",
    ]

    for entry in reversed(entries):
        entry_id = entry.get("id", "ALM-0000")
        topic = entry.get("topic", "Untitled Sweep")
        timestamp = entry.get("timestamp", "")
        source = entry.get("source", "hoshi-autonomous")
        status = entry.get("status", "VERIFIED")
        rune_sig = entry.get("rune_sig", "ᛢ → ᛥ → ᛪ")
        d_t = entry.get("darkness_dt", 0.0)
        digest = entry.get("sha256", "")[:16]
        synthesis = entry.get("synthesis", "").strip()

        lines.extend([
            f"## {entry_id} — {topic}",
            f"**Timestamp:** `{timestamp}` | **Source:** `{source}` | **Status:** `{status}` | **Gate:** `{rune_sig}` (`D(t)={d_t}`) | **Sigillum:** `{digest}...`",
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

    ingest_research_queue(seeds)
    topic = select_next_seed(seeds)
    existing_titles = [e.get("topic", "") for e in almanac["entries"][-15:]]
    witnesses = fetch_primary_witnesses(topic)

    if witnesses:
        witness_context = "\n".join(
            f"- [{w['catalog']}] {w['title']} ({w['year']}) | URL: {w['url']}"
            + (f"\n  Excerpt: {w['abstract']}" if w["abstract"] else "")
            for w in witnesses
        )
        witness_md = "\n\n### Verified Primary Catalog Witnesses\n" + "\n".join(
            f"- **[{w['catalog']}]** {w['title']} ({w['year']}) — `{w['url']}`"
            for w in witnesses
        )
    else:
        witness_context = "No direct catalog abstracts matched; mark unverified external claims as [MISSING WITNESS — UNDERDETERMINED]."
        witness_md = "\n\n### Verified Primary Catalog Witnesses\n- `[MISSING WITNESS — UNDERDETERMINED]`"

    prompt = (
        f"You are the autonomous research sweep worker for the Hoshi Almanac.\n"
        f"Sweep Stream: {SWEEP_SOURCE}\n"
        f"Research Focus: {topic}\n"
        f"Recent Almanac Topics (avoid redundancy): {existing_titles}\n\n"
        f"Retrieved Whitelisted Primary Witnesses:\n{witness_context}\n\n"
        f"Ground your synthesis in the retrieved primary witnesses above (citing their titles/years where relevant) "
        f"and produce a concise, high-density structured synthesis containing:\n"
        f"1. Core Thesis / Finding\n"
        f"2. Actionable Architectural Implications\n"
        f"3. Verification Criteria & Open Questions for Next Sweep"
    )

    raw_synthesis = query_gemini(prompt)
    synthesis = raw_synthesis.strip() + witness_md
    gate = evaluate_sweep_cuc(topic, synthesis, witness_count=len(witnesses))
    content_hash = sha256_text(synthesis)

    known_hashes = {e.get("sha256") for e in almanac["entries"]}
    if content_hash not in known_hashes:
        now = datetime.now(timezone.utc).isoformat()
        entry_id = f"ALM-{len(almanac['entries']) + 1:04d}"
        is_quarantined = bool(gate["halted"])
        status = "QUARANTINED" if is_quarantined else "VERIFIED"

        is_civic = "civic" in SWEEP_SOURCE or "brownfield" in SWEEP_SOURCE
        zone = "ZONE-300" if is_civic else "ZONE-200"
        bed = "MARKET" if is_civic else "RESEARCH"

        parent_sha = almanac["entries"][-1]["sha256"] if almanac["entries"] else ""
        capsule = build_almanac_capsule(
            {
                "framework_id": entry_id,
                "name": topic,
                "bed": bed,
                "almanac_shelfmark": f"ALMANAC::{zone}::{bed}::{entry_id}",
                "status": "quarantined" if is_quarantined else "rooted",
                "one_line_invariant": f"CUC Gate {gate['status']} (D(t)={gate['darkness_dt']}) for {topic[:110]}",
                "return_phrase": f"Return to {entry_id}.",
                "rune_sig": gate["sig"],
            },
            origin_node=f"github-actions:{SWEEP_SOURCE}",
            parent_sha256=parent_sha,
        )
        customs = verify_almanac_capsule(capsule)
        print(f"CUC Gate: {gate['status']} | D(t)={gate['darkness_dt']} | Customs: {customs['reason']}")

        entry = {
            "id": entry_id,
            "timestamp": now,
            "source": SWEEP_SOURCE,
            "topic": topic,
            "sha256": content_hash,
            "sigillum_sha256": gate["sigillum_sha256"],
            "rune_sig": gate["sig"],
            "darkness_dt": gate["darkness_dt"],
            "cuc_status": gate["status"],
            "status": status,
            "witnesses": witnesses,
            "capsule": capsule,
            "synthesis": synthesis,
        }
        almanac["entries"].append(entry)
        almanac["updated_at"] = now
        sync_to_turso(entry)

        followup = ""
        if not is_quarantined:
            followup = extract_followup_seed(raw_synthesis)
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
        else:
            print(f"Entry {entry_id} quarantined (D(t)={gate['darkness_dt']} > {DARKNESS_BREAKER_MAX}); skipping follow-up seed spawn.")

        sync_autonomous_to_research_queue(entry, followup=followup if not is_quarantined else "")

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
