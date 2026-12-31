from __future__ import annotations

import json
import math
import re
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional

from .cuc_runes import compute_sigillum_sha256
from .db import BASE_DIR, DB_PATH, get_conn, json_dumps, json_loads
from .garden_archive import append_growth_event, init_garden_archive_db

ALMANAC_JSON_PATH = BASE_DIR / "data" / "almanac.json"

VALID_STAGES = {
    "seed",
    "sprout",
    "rooted",
    "branching",
    "tree",
    "fruiting",
    "dormant",
    "composted",
    "quarantined",
    "market",
}


def almanac_zone_for(fr_id: str) -> str:
    m = re.search(r"FR-(\d+)", fr_id.upper())
    if not m:
        return "ZONE-000::UNCLASSIFIED"
    num = int(m.group(1))
    if num <= 99:
        return "ZONE-000::CORE_SYSTEMS"
    if num <= 199:
        return "ZONE-100::TOOLS_ARTIFACTS"
    if num <= 299:
        return "ZONE-200::RESEARCH_MODELS"
    if num <= 399:
        return "ZONE-300::MARKET_VENTURES"
    return "ZONE-400::PRACTICE_STEWARDSHIP"


def _extract_cloud_invariant(synthesis: str) -> str:
    lines = [re.sub(r"^[#>*\-\d.\s]+", "", l).strip() for l in str(synthesis or "").splitlines()]
    for idx, line in enumerate(lines):
        if "core thesis" in line.lower() and idx + 1 < len(lines) and lines[idx + 1]:
            return lines[idx + 1][:220]
    for line in lines:
        if len(line) > 35 and not line.lower().startswith(("sweep synthesis", "research focus")):
            return line[:220]
    return "Verified autonomous cloud research synthesis."


def sync_cloud_almanac_to_garden(db_path: Path = DB_PATH, almanac_path: Path = ALMANAC_JSON_PATH) -> int:
    """Ingests verified & quarantined ALM-XXXX entries from data/almanac.json into SQLite garden_seeds."""
    if not almanac_path.exists():
        return 0
    try:
        payload = json.loads(almanac_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return 0

    entries = payload.get("entries")
    if not isinstance(entries, list) or not entries:
        return 0

    ingested = 0
    with closing(get_conn(db_path)) as conn, conn:
        for entry in entries:
            alm_id = str(entry.get("id", "")).upper().strip()
            if not alm_id:
                continue

            source = str(entry.get("source", "hoshi-autonomous")).strip()
            topic = str(entry.get("topic", alm_id)).strip()
            synthesis = str(entry.get("synthesis", "")).strip()
            is_civic = "civic" in source.lower() or "brownfield" in source.lower()
            bed = "MARKET" if is_civic else "RESEARCH"
            zone = "ZONE-300::MARKET_VENTURES" if is_civic else "ZONE-200::RESEARCH_MODELS"
            shelfmark = f"ALMANAC::{zone}::{bed}::{alm_id}"

            raw_status = str(entry.get("status", "VERIFIED")).upper().strip()
            is_quarantined = raw_status == "QUARANTINED"
            stage = "quarantined" if is_quarantined else "rooted"
            q_note = f"CUC Gate tripped (D(t)={entry.get('darkness_dt')})" if is_quarantined else ""

            invariant = _extract_cloud_invariant(synthesis)
            rune_sig = str(entry.get("rune_sig") or ("ᛰ → ᚺ → ᛁ" if is_quarantined else "ᛢ → ᛥ → ᛪ")).strip()
            digest = str(entry.get("sigillum_sha256") or entry.get("sha256") or compute_sigillum_sha256(f"{alm_id}|{topic}")).strip()
            display_name = f"[{source}] {topic}"
            ret_phrase = f"Return to {alm_id}: {topic[:80]}."

            conn.execute(
                """
                INSERT INTO garden_seeds (
                    framework_id, name, bed, almanac_shelfmark,
                    status, one_line_invariant, return_phrase, trunk,
                    quarantine_notes, rune_sig, sha256, water_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(framework_id) DO UPDATE SET
                    name = excluded.name,
                    bed = excluded.bed,
                    almanac_shelfmark = excluded.almanac_shelfmark,
                    status = excluded.status,
                    one_line_invariant = excluded.one_line_invariant,
                    trunk = excluded.trunk,
                    quarantine_notes = excluded.quarantine_notes,
                    rune_sig = excluded.rune_sig,
                    sha256 = excluded.sha256,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (alm_id, display_name, bed, shelfmark, stage, invariant, ret_phrase, synthesis, q_note, rune_sig, digest),
            )
            ingested += 1
    return ingested
def init_garden_db(db_path: Path = DB_PATH) -> None:
    with closing(get_conn(db_path)) as conn, conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS garden_seeds (
                framework_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                bed TEXT NOT NULL,
                almanac_shelfmark TEXT NOT NULL,
                status TEXT NOT NULL,
                one_line_invariant TEXT NOT NULL,
                return_phrase TEXT NOT NULL,
                version TEXT DEFAULT 'v1.0',
                roots_json TEXT DEFAULT '[]',
                trunk TEXT DEFAULT '',
                branches_json TEXT DEFAULT '[]',
                fruit_json TEXT DEFAULT '[]',
                mycelium_json TEXT DEFAULT '[]',
                quarantine_notes TEXT DEFAULT '',
                rune_sig TEXT DEFAULT 'ᛢ → ᛥ → ᛪ',
                sha256 TEXT DEFAULT '',
                water_count INTEGER DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(garden_seeds)").fetchall()}
        if "rune_sig" not in cols:
            conn.execute("ALTER TABLE garden_seeds ADD COLUMN rune_sig TEXT DEFAULT 'ᛢ → ᛥ → ᛪ'")
        if "sha256" not in cols:
            conn.execute("ALTER TABLE garden_seeds ADD COLUMN sha256 TEXT DEFAULT ''")
        if "water_count" not in cols:
            conn.execute("ALTER TABLE garden_seeds ADD COLUMN water_count INTEGER DEFAULT 0")

    sync_cloud_almanac_to_garden(db_path)
    init_garden_archive_db(db_path)


def plant_seed(
    fr_id: str,
    name: str,
    invariant: str,
    bed: str = "CORE",
    status: str = "seed",
    return_phrase: str = "",
    quarantine_notes: str = "",
    rune_sig: str = "ᛢ → ᛥ → ᛪ",
    sha256: str = "",
    db_path: Path = DB_PATH,
) -> Dict[str, Any]:
    init_garden_db(db_path)
    code = fr_id.upper().strip()
    clean_bed = bed.upper().strip() or "CORE"
    stage = status.lower().strip()
    if stage not in VALID_STAGES:
        stage = "seed"
    shelfmark = f"ALMANAC::{almanac_zone_for(code)}::{clean_bed}::{code}"
    ret = return_phrase.strip() or f"Return to {name.strip()}."
    digest = sha256.strip() or compute_sigillum_sha256(f"{code}|{name.strip()}|{clean_bed}|{invariant.strip()}")

    with closing(get_conn(db_path)) as conn, conn:
        conn.execute(
            """
            INSERT INTO garden_seeds (
                framework_id, name, bed, almanac_shelfmark,
                status, one_line_invariant, return_phrase, quarantine_notes, rune_sig, sha256
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(framework_id) DO UPDATE SET
                name = excluded.name,
                bed = excluded.bed,
                almanac_shelfmark = excluded.almanac_shelfmark,
                status = excluded.status,
                one_line_invariant = excluded.one_line_invariant,
                return_phrase = excluded.return_phrase,
                quarantine_notes = excluded.quarantine_notes,
                rune_sig = excluded.rune_sig,
                sha256 = excluded.sha256,
                updated_at = CURRENT_TIMESTAMP
            """,
            (code, name.strip(), clean_bed, shelfmark, stage, invariant.strip(), ret, quarantine_notes.strip(), rune_sig.strip(), digest),
        )
    result = water_framework(code, level=1, db_path=db_path) or {}
    if result:
        append_growth_event(
            code,
            event_type="planted_or_replanted",
            actor="hoshi-system",
            rationale="Garden record created or refreshed through the planting operation.",
            snapshot=result,
            db_path=db_path,
        )
    return result


def update_stage(fr_id: str, stage: str, note: str = "", db_path: Path = DB_PATH) -> Optional[Dict[str, Any]]:
    init_garden_db(db_path)
    code = fr_id.upper().strip()
    clean_stage = stage.lower().strip()
    if clean_stage not in VALID_STAGES:
        clean_stage = "rooted"
    new_sig = "ᛰ → ᚺ → ᛁ" if clean_stage == "quarantined" else ("ᛟ → ᛞ → ᛪ" if clean_stage == "tree" else "ᛢ → ᛥ → ᛪ")
    with closing(get_conn(db_path)) as conn, conn:
        row = conn.execute("SELECT framework_id FROM garden_seeds WHERE framework_id = ?", (code,)).fetchone()
        if not row:
            return None
        if note.strip():
            conn.execute(
                "UPDATE garden_seeds SET status = ?, quarantine_notes = ?, rune_sig = ?, updated_at = CURRENT_TIMESTAMP WHERE framework_id = ?",
                (clean_stage, note.strip(), new_sig, code),
            )
        else:
            conn.execute(
                "UPDATE garden_seeds SET status = ?, rune_sig = ?, updated_at = CURRENT_TIMESTAMP WHERE framework_id = ?",
                (clean_stage, new_sig, code),
            )
    result = water_framework(code, level=1, db_path=db_path)
    if result:
        append_growth_event(
            code,
            event_type="stage_changed",
            actor="hoshi-system",
            rationale=f"Garden lifecycle stage changed to {clean_stage}; this records a state change, not an epistemic promotion.",
            snapshot=result,
            db_path=db_path,
        )
    return result


def list_garden_seeds(db_path: Path = DB_PATH) -> List[Dict[str, Any]]:
    init_garden_db(db_path)
    with closing(get_conn(db_path)) as conn:
        rows = conn.execute("SELECT * FROM garden_seeds ORDER BY framework_id ASC").fetchall()
    out: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["roots"] = json_loads(item.pop("roots_json", "[]"), [])
        item["branches"] = json_loads(item.pop("branches_json", "[]"), [])
        item["fruit"] = json_loads(item.pop("fruit_json", "[]"), [])
        item["mycelium"] = json_loads(item.pop("mycelium_json", "[]"), [])
        out.append(item)
    return out
def build_cas_field_card(seed: Dict[str, Any]) -> Dict[str, Any]:
    """Minimalist CAS Pocket Field Card enriched with CUC v0.2 Darkness/Propensity & 32-Rune Seal."""
    stage_coherence = {
        "tree": 0.96,
        "fruiting": 0.94,
        "branching": 0.86,
        "rooted": 0.78,
        "sprout": 0.68,
        "seed": 0.60,
        "market": 0.90,
        "dormant": 0.45,
        "quarantined": 0.25,
        "composted": 0.15,
    }
    coherence = stage_coherence.get(str(seed.get("status", "seed")).lower(), 0.60)
    darkness = round(max(0.0, 0.25 * (1.0 - coherence) + (0.20 if seed.get("quarantine_notes") else 0.0)), 4)
    q_cuc = round(coherence * math.exp(-darkness), 4)
    rune_sig = seed.get("rune_sig") or ("ᛰ → ᚺ → ᛁ" if darkness > 0.150 else "ᛢ → ᛥ → ᛪ")
    digest = seed.get("sha256") or compute_sigillum_sha256(f"{seed['framework_id']}|{seed['name']}|{seed['one_line_invariant']}")

    return {
        "cas_id": f"{seed['framework_id']} | {seed['name']} [{seed['status'].upper()}]",
        "almanac_shelfmark": seed["almanac_shelfmark"],
        "invariant": seed["one_line_invariant"],
        "fruit_count": len(seed.get("fruit", [])),
        "gate_status": seed.get("quarantine_notes") or "CLEAR",
        "rune_sig": rune_sig,
        "sigillum_sha256": digest,
        "cuc_v02_status": {
            "coherence_C": coherence,
            "darkness_D": darkness,
            "propensity_Q_CUC": q_cuc,
        },
        "return_phrase": seed["return_phrase"],
    }


def water_framework(fr_id: str, level: int = 1, increment: bool = False, db_path: Path = DB_PATH) -> Optional[Dict[str, Any]]:
    init_garden_db(db_path)
    code = fr_id.upper().strip()
    growth_ladder = ["seed", "sprout", "rooted", "branching", "tree", "fruiting"]
    with closing(get_conn(db_path)) as conn, conn:
        row = conn.execute("SELECT * FROM garden_seeds WHERE framework_id = ?", (code,)).fetchone()
        if not row:
            return None
        seed = dict(row)
        if increment:
            new_count = int(seed.get("water_count") or 0) + 1
            cur_status = str(seed.get("status", "seed")).lower()
            next_status = cur_status
            if cur_status in growth_ladder:
                idx = min(len(growth_ladder) - 1, max(growth_ladder.index(cur_status), min(new_count, len(growth_ladder) - 1)))
                next_status = growth_ladder[idx]
            conn.execute(
                "UPDATE garden_seeds SET water_count = ?, status = ?, updated_at = CURRENT_TIMESTAMP WHERE framework_id = ?",
                (new_count, next_status, code),
            )
            seed["water_count"] = new_count
            seed["status"] = next_status

    seed["roots"] = json_loads(seed.pop("roots_json", "[]"), [])
    seed["branches"] = json_loads(seed.pop("branches_json", "[]"), [])
    seed["fruit"] = json_loads(seed.pop("fruit_json", "[]"), [])
    seed["mycelium"] = json_loads(seed.pop("mycelium_json", "[]"), [])

    if increment:
        append_growth_event(
            code,
            event_type="watered",
            actor="hoshi-system",
            rationale="A cultivation action advanced the Garden lifecycle counter; no evidence or review status is implied.",
            snapshot=seed,
            db_path=db_path,
        )

    if level <= 1:
        return {
            "watering_level": 1,
            "water_count": seed.get("water_count", 0),
            "framework_id": seed["framework_id"],
            "name": seed["name"],
            "status": seed["status"],
            "almanac_shelfmark": seed["almanac_shelfmark"],
            "one_line_invariant": seed["one_line_invariant"],
            "return_phrase": seed["return_phrase"],
            "rune_sig": seed.get("rune_sig", "ᛢ → ᛥ → ᛪ"),
            "sha256": seed.get("sha256", ""),
            "cas_field_card": build_cas_field_card(seed),
        }
    return {
        "watering_level": min(3, max(2, level)),
        **seed,
        "cas_field_card": build_cas_field_card(seed),
    }


def handle_garden_command(text: str, db_path: Path = DB_PATH) -> Optional[Dict[str, Any]]:
    """Handles Plant, Water/Restore, Compost, Quarantine, Market, and Garden Harvest commands."""
    clean = text.strip()

    plant_match = re.match(
        r"^plant\s+(FR-\d+)\s*\|\s*([^|]+)\|\s*([^|]+)\|\s*(.+)$",
        clean,
        flags=re.IGNORECASE,
    )
    if plant_match:
        fr_id, name, bed, raw_inv = plant_match.groups()
        rune_sig = "ᛢ → ᛥ → ᛪ"
        sha_tag = ""
        tag_match = re.search(r"\s*\[([^|\]]+)\s*\|\s*SHA256:([a-fA-F0-9]+)\]\s*$", raw_inv)
        if tag_match:
            rune_sig = tag_match.group(1).strip()
            sha_tag = tag_match.group(2).strip()
            raw_inv = raw_inv[: tag_match.start()].strip()
        planted = plant_seed(
            fr_id, name, raw_inv, bed=bed, status="seed",
            rune_sig=rune_sig, sha256=sha_tag, db_path=db_path,
        )
        return {"command": "PLANT", **planted}

    stage_match = re.match(
        r"^(compost|quarantine|market|promote)\s+(FR-\d+)(?:\s*\|\s*(.+))?$",
        clean,
        flags=re.IGNORECASE,
    )
    if stage_match:
        action, fr_id, note = stage_match.groups()
        stage_map = {
            "compost": "composted",
            "quarantine": "quarantined",
            "market": "market",
            "promote": "tree",
        }
        updated = update_stage(fr_id, stage_map[action.lower()], note=note or "", db_path=db_path)
        if updated:
            return {"command": action.upper(), **updated}
        return {"command": action.upper(), "error": f"{fr_id.upper()} not found in Farmer's Almanac."}

    water_match = re.search(r"\b(?:water|restore)\s+(FR-\d+)(?:.*?\blevel\s*([1-3]))?", clean, flags=re.IGNORECASE)
    if water_match:
        fr_id = water_match.group(1).upper()
        lvl = int(water_match.group(2)) if water_match.group(2) else 1
        res = water_framework(fr_id, level=lvl, increment=True, db_path=db_path)
        if res:
            return {"command": "WATER", **res}
        return {"command": "WATER", "error": f"{fr_id} is not planted yet. Use: Plant {fr_id} | Name | Bed | Invariant"}

    if "garden harvest" in clean.lower():
        seeds = list_garden_seeds(db_path)
        return {
            "command": "GARDEN_HARVEST",
            "total_planted": len(seeds),
            "almanac_catalog": [build_cas_field_card(s) for s in seeds],
        }
    return None


get_almanac_list = list_garden_seeds
