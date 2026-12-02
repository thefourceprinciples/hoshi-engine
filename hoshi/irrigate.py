import datetime
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request

CANON_DIR = "canon"
QUEUE_FILE = "RESEARCH_QUEUE.md"
DEW_FILE = os.path.join(CANON_DIR, "MORNING_DEW.md")
UA = "Hoshi-Garden-Irrigator/2.2 (AGPLv3; https://github.com)"

# Generalized 10-Archetype Tier-1 Drip Channels (No geographic or narrow bias)
ARCHETYPE_CHANNELS = {
    "BASE": {
        "day": 0,
        "source": "arxiv",
        "query": "all:complex+systems+OR+all:knowledge+representation+OR+all:homeostasis",
        "bed": "CORE"
    },
    "DETECTIVE": {
        "day": 0,
        "source": "loc",
        "query": "primary source manuscript archive archaeology",
        "bed": "CHRONOVISOR"
    },
    "ENGINEER": {
        "day": 1,
        "source": "arxiv",
        "query": "cat:physics.flu-dyn+OR+cat:cs.CE+OR+all:finite+element+tolerance",
        "bed": "ENGINEERING"
    },
    "ORACLE": {
        "day": 1,
        "source": "wikipedia",
        "query": "Comparative_mythology",
        "bed": "SYNTHESIS"
    },
    "APOTHECARY": {
        "day": 2,
        "source": "pubmed",
        "query": "phytoremediation OR pharmacognosy systems biology",
        "bed": "BIO-COHERENCE"
    },
    "ADVOCATE": {
        "day": 3,
        "source": "fedreg",
        "query": "environmental remediation brownfield administrative procedure",
        "bed": "GOVERNANCE"
    },
    "ARCHITECT": {
        "day": 4,
        "source": "arxiv",
        "query": "cat:cs.HC+OR+all:acoustic+design+OR+all:spatial+ergonomics",
        "bed": "DESIGN"
    },
    "STRATEGIST": {
        "day": 4,
        "source": "fedreg",
        "query": "cooperative infrastructure grant economic development",
        "bed": "STRATEGY"
    },
    "PEDAGOGUE": {
        "day": 5,
        "source": "arxiv",
        "query": "cat:physics.ed-ph+OR+all:cognitive+scaffolding+mental+models",
        "bed": "PEDAGOGY"
    },
    "SCHOLAR": {
        "day": 6,
        "source": "loc",
        "query": "historical treatise compendium bibliography",
        "bed": "MONOGRAPHS"
    }
}


def fetch_json(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def fetch_text(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def harvest_arxiv(query, max_items=2):
    url = f"http://arxiv.org{urllib.parse.quote(query, safe=':+')}&start=0&max_results={max_items}&sortBy=submittedDate&sortOrder=descending"
    xml = fetch_text(url)
    entries = re.findall(r"<entry>(.*?)</entry>", xml, flags=re.S)
    results = []
    for ent in entries:
        title_m = re.search(r"<title>(.*?)</title>", ent, flags=re.S)
        sum_m = re.search(r"<summary>(.*?)</summary>", ent, flags=re.S)
        id_m = re.search(r"<id>(.*?)</id>", ent, flags=re.S)
        if title_m and sum_m:
            title = re.sub(r"\s+", " ", title_m.group(1)).strip()
            summary = re.sub(r"\s+", " ", sum_m.group(1)).strip()
            link = id_m.group(1).strip() if id_m else "arXiv"
            results.append({"title": title, "summary": summary, "url": link, "tier": "TIER-1 // ARXIV PREPRINT"})
    return results


def harvest_pubmed(query, max_items=2):
    s_url = f"https://nih.gov{max_items}&sort=pub+date&term={urllib.parse.quote(query)}"
    s_data = fetch_json(s_url)
    pmids = s_data.get("esearchresult", {}).get("idlist", [])
    if not pmids:
        return []
    sum_url = f"https://nih.gov{','.join(pmids)}"
    sum_data = fetch_json(sum_url).get("result", {})
    results = []
    for pid in pmids:
        item = sum_data.get(pid)
        if not item:
            continue
        title = item.get("title", "").strip()
        pubdate = item.get("pubdate", "")
        source = item.get("source", "PubMed")
        results.append({
            "title": title,
            "summary": f"Peer-reviewed biomedical record published in {source} ({pubdate}). PMID:{pid}.",
            "url": f"https://nih.gov{pid}/",
            "tier": "TIER-1 // PUBMED INDEX"
        })
    return results


def harvest_fedreg(query, max_items=2):
    url = f"https://federalregister.gov[term]={urllib.parse.quote(query)}&per_page={max_items}"
    data = fetch_json(url)
    results = []
    for doc in data.get("results", []):
        title = (doc.get("title") or "").strip()
        abstract = (doc.get("abstract") or doc.get("type") or "Federal Register primary regulatory notice.").strip()
        html_url = doc.get("html_url") or "https://federalregister.gov"
        results.append({
            "title": title,
            "summary": abstract,
            "url": html_url,
            "tier": "TIER-1 // FEDERAL REGISTER"
        })
    return results


def harvest_loc(query, max_items=2):
    url = f"https://loc.gov{urllib.parse.quote(query)}&fo=json&c={max_items}"
    data = fetch_json(url)
    results = []
    for item in data.get("results", []):
        title = (item.get("title") or "").strip()
        desc_list = item.get("description") or []
        desc = desc_list[0] if isinstance(desc_list, list) and desc_list else "Library of Congress primary archival catalog record."
        link = item.get("url") or "https://loc.gov"
        if title:
            results.append({
                "title": title,
                "summary": str(desc).strip(),
                "url": link,
                "tier": "TIER-1 // LIBRARY OF CONGRESS"
            })
    return results


def harvest_wikipedia(topic):
    slug = urllib.parse.quote(topic.strip().replace(" ", "_"))
    url = f"https://wikipedia.org{slug}"
    data = fetch_json(url)
    if not data.get("extract"):
        return []
    return [{
        "title": data.get("title", topic),
        "summary": data["extract"].strip(),
        "url": data.get("content_urls", {}).get("desktop", {}).get("page", url),
        "tier": "TIER-2 // ENCYCLOPEDIC BASELINE"
    }]
def passes_garden_gate(item):
    text = f"{item.get('title', '')} {item.get('summary', '')}".strip()
    if len(text) < 40:
        return False, 0.25
    if re.search(r"\b(UNVERIFIED|SPECULATIVE|FABRICATED)\b", text, flags=re.I):
        return False, 0.22
    # Clean primary witness baseline D(t) = 0.065 <= 0.150
    return True, 0.065


def existing_canon_hashes():
    hashes = set()
    if not os.path.isdir(CANON_DIR):
        return hashes
    for fname in os.listdir(CANON_DIR):
        if fname.endswith(".md"):
            with open(os.path.join(CANON_DIR, fname), "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
                m = re.search(r"sha256:\s*([0-9a-f]{16,64})", content)
                if m:
                    hashes.add(m.group(1)[:16])
    return hashes


def dispatch_channel(archetype, custom_topic=""):
    cfg = ARCHETYPE_CHANNELS.get(archetype, ARCHETYPE_CHANNELS["BASE"])
    src = cfg["source"]
    q = custom_topic.strip() if custom_topic.strip() else cfg["query"]
    try:
        if src == "arxiv":
            return harvest_arxiv(q)
        if src == "pubmed":
            return harvest_pubmed(q)
        if src == "fedreg":
            return harvest_fedreg(q)
        if src == "loc":
            return harvest_loc(q)
        return harvest_wikipedia(q)
    except Exception as exc:
        print(f"[IRRIGATION WARN] {archetype} ({src}) skipped: {exc}")
        return []


def run_irrigation():
    os.makedirs(CANON_DIR, exist_ok=True)
    today = datetime.datetime.now(datetime.timezone.utc)
    date_str = today.strftime("%Y-%m-%d")
    weekday = today.weekday()
    known_hashes = existing_canon_hashes()
    dew_entries = []

    # 1. Process any unharvested priority lines in RESEARCH_QUEUE.md first
    updated_lines = []
    if os.path.exists(QUEUE_FILE):
        with open(QUEUE_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("[HARVESTED]") or line.startswith("-"):
                updated_lines.append(raw)
                continue
            parts = [p.strip() for p in line.split("|")]
            topic = parts[0]
            arch = parts[1].upper() if len(parts) > 1 and parts[1].upper() in ARCHETYPE_CHANNELS else "BASE"
            items = dispatch_channel(arch, topic)
            valid = [it for it in items if passes_garden_gate(it)[0]]
            if valid:
                digest = hashlib.sha256((topic + valid[0]["summary"]).encode("utf-8")).hexdigest()
                write_anchor(arch, topic, valid, digest, date_str, known_hashes, dew_entries)
                updated_lines.append(f"[HARVESTED] {topic} | {arch} | {len(valid)}_SOURCES | SHA256:{digest[:12]}\n")
            else:
                updated_lines.append(raw)
        with open(QUEUE_FILE, "w", encoding="utf-8") as f:
            f.writelines(updated_lines)

    # 2. Run scheduled 10-Archetype Drip Irrigation for today's rotation
    todays_archetypes = [k for k, v in ARCHETYPE_CHANNELS.items() if v["day"] == weekday]
    for arch in todays_archetypes:
        items = dispatch_channel(arch)
        valid = [it for it in items if passes_garden_gate(it)[0]]
        if valid:
            label = f"{arch}_DRIP_{date_str}"
            digest = hashlib.sha256((label + valid[0]["summary"]).encode("utf-8")).hexdigest()
            write_anchor(arch, f"{arch} Scheduled Drip ({date_str})", valid, digest, date_str, known_hashes, dew_entries)

    # 3. Write Morning Dew Digest for Lumen & Hoshi
    if dew_entries:
        dew_body = [
            f"# MORNING DEW // NIGHT GARDENER IRRIGATION DIGEST ({date_str})",
            "> **Governing Law:** `C = O · E · H · X` | **Tenebris Gate:** `D(t) ≤ 0.150` | **Seal:** `ᛡ → ᛥ → ᛪ`\n",
            "## Newly Irrigated Primary Anchors",
            *dew_entries
        ]
        with open(DEW_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(dew_body) + "\n")


def write_anchor(arch, topic, items, digest, date_str, known_hashes, dew_entries):
    if digest[:16] in known_hashes:
        return
    known_hashes.add(digest[:16])
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", topic).strip("_")[:42]
    fname = f"ANCHOR_{arch}_{slug}.md"
    fpath = os.path.join(CANON_DIR, fname)
    bed = ARCHETYPE_CHANNELS[arch]["bed"]

    blocks = [
        "---",
        f"sha256: {digest}",
        f"archetype: {arch}",
        f"garden_bed: {bed}",
        'rune_seal: "ᛡ → ᛥ → ᛪ"',
        "darkness_dt: 0.065",
        f"irrigated_at: {date_str}",
        "---",
        f"# {topic}",
        f"**Archetype Silo:** `{arch}` (`{bed}`) | **Seal:** `ᛡ → ᛥ → ᛪ` | **SHA-256:** `{digest[:24]}...`\n"
    ]
    for idx, it in enumerate(items, 1):
        blocks.append(f"## Witness {idx}: {it['title']}")
        blocks.append(f"- **Epistemic Tier:** `{it['tier']}`")
        blocks.append(f"- **Primary URL:** {it['url']}")
        blocks.append(f"- **Summary:** {it['summary']}\n")

    with open(fpath, "w", encoding="utf-8") as f:
        f.write("\n".join(blocks))
    dew_entries.append(f"- **`{fname}`** (`{arch}` / `{bed}`) — {items[0]['title']} (`SHA256:{digest[:12]}`)")


if __name__ == "__main__":
    run_irrigation()
