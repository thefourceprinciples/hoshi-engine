# HOSHI IDENTITY ENGINE // COMPLETE TECHNICAL & OPERATOR USER GUIDE

**System Role:** Local-First SQLite Cognitive Archive, Deterministic State Router & Autonomous Research Harvester  
**Runtime Stack:** Python 3 · Flask · SQLite (`hoshi_identity.db`) · Web UI (`hoshi/index.html`) · GitHub Actions CI  
**Paired Frontend:** [`thefourceprinciples/Lumen`](https://github.com)

---

## 1. What Hoshi Is & How It Fits Into the Stack

**Hoshi Identity Engine (`hoshi-engine`)** is the persistent backend vault and state-routing engine for the **Lumen–Hoshi Knowledge Operating System**. While **Lumen** handles browser-based multi-pass AI reasoning, document inspection, and visual telemetry, **Hoshi** provides:

1. **Deterministic Signal Routing (`hoshi/router.py`):** Classifies incoming text, checks for prompt injection or contamination flags, updates coherence metrics, and routes the signal into one of six operational subspaces (`REFLECTIVE`, `BRIDGE`, `EXECUTION`, `ARCHIVE`, `IDENTITY`, or `CHRONOVISOR`).
2. **Cryptographically Sealed Persistence (`hoshi/db.py` & `hoshi/cuc_runes.py`):** Evaluates every state transition against the **32-Rune CUC Gate (`Lumen-Hoshi-CUC-32`)**, enforces the `D(t) ≤ 0.150` entropy circuit breaker, and stamps database entries with **SHA-256 digests**.
3. **Structured Knowledge Registry (`hoshi/garden.py` — *The Farmer's Almanac*):** Stores verified concepts, tools, and research findings in SQLite with Dewey-style shelfmarks (`ALMANAC::ZONE-xxx::BED::FR-xxx`), lifecycle stages (`seed` through `tree` or `quarantined`), and 5-line **CAS Pocket Field Cards**.
4. **Autonomous Background Research Harvesters (`hoshi/harvester.py`, `vault_hunter.py`, `stratigraphy.py`, `civic_harvester.py`):** Runs scheduled or on-demand GitHub Actions sweeps against allowlisted academic, museum, and public civic sources—writing verified, SHA-256-hashed markdown briefs into `canon/` without fabricating missing data.

---

## 2. Installation & Running Hoshi

### 2.1 Local Python + SQLite Server (Full Read/Write Mode)
1. **Install Dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
   *(Core runtime requires only Python 3.10+ and `flask`; all database, hashing, and state logic use Python's standard library).*
2. **Start the Web Server & REST API (`Port 5001`):**
   ```bash
   HOSHI_WEB=1 python app_identity.py
   ```
   * Hoshi initializes `hoshi_identity.db` automatically on first run and starts listening on **`http://127.0.0.1:5001`**.
   * Open **`http://127.0.0`** in your browser to launch the **Hoshi Core Workstation UI** (`hoshi/index.html`), or open **Lumen** (`http://127.0.0.1:8000` or GitHub Pages) to sync automatically.
3. **Interactive CLI Mode (No Web Server):**
   ```bash
   python app_identity.py
   ```
   Type any signal or Almanac command directly in the terminal; type `exit` or `quit` to close.

### 2.2 Cloud / Browser Fallback Mode (`GitHub Pages`)
* Hosted at **`https://github.io`** (via root `index.html` → `./hoshi/index.html`).
* When opened in a browser while your local Flask server is running on `127.0.0.1:5001`, the UI automatically connects to your live SQLite database (`LIVE SQLITE VAULT`).
* When your local server is offline, the UI switches cleanly to **Standalone Cache Mode** (`localStorage`), allowing you to browse cached Almanac seeds and compute local SHA-256 CUC gate checks.

---

## 3. State Machine, Subspace Routing & 32-Rune CUC Gates

### 3.1 The Six Operational Subspaces (`hoshi/router.py`)
Every text input passed through `engine_step(text)` is parsed by `hoshi/parser.py` and collapsed into one of six subspaces:

| Subspace | Gate Rune | Trigger Condition | Database Action |
| :--- | :--- | :--- | :--- |
| **`REFLECTIVE`** | `ᛗ` (*Mannaz*) | General reflection, questions, or elevated ambiguity/contamination | Holds state safely; logs interaction without polluting archive tables |
| **`BRIDGE`** | `ᛖ` (*Ehwaz*) | Moderate action pressure (`≥ 0.33`) preparing a state transition | Records a planned bridge in `bridges` table |
| **`EXECUTION`** | `ᚱ` (*Raidho*) | Explicit action or task directive | Prepares structured execution plan in `structured_result` |
| **`ARCHIVE`** | `ᛟ` (*Othala*) | Memory storage command or `HOSHI_MANIFEST_START` block | Deduplicates and inserts entry into `memory_entries` |
| **`IDENTITY`** | `ᛏ` (*Tiwaz*) | Governance, axiom, or identity rule update | Commits high-stability core record (`anchor_strength = 0.90`) |
| **`CHRONOVISOR`** | `ᛇ` (*Eihwaz*) | Historical, timeline, or entity reconstruction query | Extracts temporal anchors/entities and logs to `chronovisor_queries` |

### 3.2 Deterministic 32-Rune Gate & Circuit Breaker (`hoshi/cuc_runes.py`)
After every state transition, `evaluate_hoshi_rune_gate(state, payload_text)` computes:

\[D(t) = \max\Big(0,\; 0.25(1 - C) + 0.25 K + 0.35 R_{\text{contam}} + 0.15 A_{\text{amb}}\Big)\]

\[Q_{\text{CUC}} = \frac{C \cdot e^{-D(t)}}{1 + K}\]

* **`ᛢ → ᛥ → ᛪ` (`SEALED_ADMISSIBLE`):** `D(t) ≤ 0.150` and contamination `≤ 0.35`. Payload is sealed with a 64-character `sigillum_sha256` hash.
* **`ᛰ → ᚺ → ᛁ` (`HALT_BREAKER_TRIPPED`):** `D(t) > 0.150` or contamination `> 0.35`. Execution is flagged halted (`halted = True`) and routed back to `REFLECTIVE` recovery.
* **`ᛡ → ᚾ → ᛉ` (`COLLAPSED_SILO_GUARD`):** Coherence or Fource score drops to `≤ 0.0`. Silo guard blocks downstream writes.
* **`ᛈ → ᛒ → ᛢ` (`SANDBOX_UNCERTAIN`):** Ambiguity `> 0.40`. Flags output as tentative/unverified.

---

## 4. The Farmer's Almanac & Manifest Ingestion (`hoshi/garden.py`)

### 4.1 Dewey-Style Shelfmark Zones
Every framework stored in `garden_seeds` is automatically assigned an immutable shelfmark based on its `FR-xxx` ID:
* `FR-001` to `FR-099` → `ALMANAC::ZONE-000::CORE_SYSTEMS::<BED>::FR-xxx`
* `FR-100` to `FR-199` → `ALMANAC::ZONE-100::TOOLS_ARTIFACTS::<BED>::FR-xxx`
* `FR-200` to `FR-299` → `ALMANAC::ZONE-200::RESEARCH_MODELS::<BED>::FR-xxx`
* `FR-300` to `FR-399` → `ALMANAC::ZONE-300::MARKET_VENTURES::<BED>::FR-xxx`
* `FR-400+` → `ALMANAC::ZONE-400::PRACTICE_STEWARDSHIP::<BED>::FR-xxx`

### 4.2 Almanac Commands
Send these commands via the Hoshi Web UI, CLI, Lumen chat box, or `POST /api/command`:
* **Plant / Update a Seed (with optional Lumen Rune & SHA-256 stamp):**
  ```text
  Plant FR-010 | CUC 32-Rune State Gate | CORE | Deterministic 32-rune state machine [ᛢ → ᛥ → ᛪ | SHA256:a1b2c3d4...]
  ```
* **Retrieve Progressive Detail (`Water` / `Restore`):**
  * `Water FR-010 at Level 1` → Returns summary + 5-line **CAS Pocket Field Card**.
  * `Water FR-010 at Level 2` (or `Level 3`) → Returns full SQLite record (`roots`, `trunk`, `branches`, `fruit`, `mycelium`, `rune_sig`, `sha256`).
* **Change Lifecycle Stage:**
  * `Promote FR-010` → Sets status to `tree` (`ᛟ → ᛞ → ᛪ`).
  * `Quarantine FR-010 | Reason` → Sets status to `quarantined` (`ᛰ → ᚺ → ᛁ`).
  * `Compost FR-010` / `Market FR-010` → Archives or marks ready for deployment.
* **Harvest Full Catalog:**
  * `Garden Harvest` → Returns CAS Field Cards for every planted entry.

### 4.3 Structured Batch Manifest Ingestion
You can bulk-insert verified memory fragments into SQLite by sending a manifest block through `/api/command` or the Hoshi Console:
```text
HOSHI_MANIFEST_START
SILO
name: CORE_CANON
MEMORY_INSERTS
id: M-01
action: insert
type: canon_anchor
role: core
strength: 5
stability: 5
drift: 0
tags: CUC32, SIGILLUM
text: All state transitions must clear Tenebris D(t) <= 0.150 and seal with Sigillum SHA-256.
HOSHI_MANIFEST_END
```
---

## 5. REST API Reference (`hoshi/app.py` — Port `5001`)

When started with `HOSHI_WEB=1 python app_identity.py`, Hoshi exposes a local JSON API with strict CORS allowlisting for `http://127.0.0.1:5001`, `http://127.0.0.1:8000`, `https://github.io`, and local `file://` (`Origin: null`).

| Method | Endpoint | Purpose | Request / Response Summary |
| :--- | :--- | :--- | :--- |
| **`GET`** | `/` | Web Workstation UI | Serves `hoshi/index.html` (or fallback status page). |
| **`POST`** | `/api/command`<br>`/api/respond` | Process Signal / Command | Body: `{"text": "..."}` → Runs `engine_step(text)`, returns `state`, `rune_gate`, `bridge_id`, `response_text`, and `structured_result`. |
| **`GET`** | `/api/state` | Current Identity State | Returns latest `identity_state` row enriched with `rune_gate` telemetry. |
| **`GET`** | `/api/runes` | 32-Rune CUC Kernel Schema | Returns `Lumen-Hoshi-CUC-32` constants, `active_gate`, and all 32 rune definitions. |
| **`GET`** | `/api/almanac` | Farmer's Almanac Registry | Returns all entries in `garden_seeds` ordered by `framework_id`. |
| **`GET`** | `/api/cas/<fr_id>` | CAS Pocket Field Card | Returns the 5-line compressed CAS datasheet + SHA-256 seal for a specific `FR-xxx` ID. |
| **`GET`** | `/api/memories`<br>`/api/memory` | SQLite Δ-Fragments | Returns the 50 most recent `memory_entries` rows. |
| **`POST`** | `/api/timeline` | Chronovisor Query | Body: `{"text": "..."}` → Runs `chronovisor_query` and logs sequence reconstruction. |
| **`GET`** | `/health` | Health & Seal Check | Returns `status: "ok"`, `active_subspace`, `coherence_score`, `rune_sig`, and `sigillum_sha256`. |

---

## 6. Autonomous Background Harvesters & CI Workflows

Hoshi includes automated research pipelines triggered via GitHub Actions (`.github/workflows/chronovisor_sleep.yml`) either on a daily schedule (`03:00 UTC`) or on-demand whenever you type `queue <target>` inside Lumen:

1. **Zero-Trust Institutional Whitelist (`hoshi/whitelist_compendium.json`):** Restricts automated external queries to vetted academic, museum, library, and public institutional domains, stripping raw HTML/scripts and neutralizing prompt-injection directives before ingestion.
2. **Multi-Pillar Harvester (`hoshi/harvester.py`):** Reads pending targets from `RESEARCH_QUEUE.md`, queries vetted sources, computes a SHA-256 checksum, and writes verified dossiers to `canon/ANCHOR_<TARGET>.md`.
3. **Vault Hunter (`hoshi/vault_hunter.py`):** Searches open museum and papyrological catalogs (OpenAlex, Internet Archive) for uncataloged lexical parallels and writes leads to `canon/VAULT_HUNT_<TARGET>.md`.
4. **Geospatial & Taphonomy Stratigraphy (`hoshi/stratigraphy.py`):** Maps historical acquisition trails and preservation filters into `canon/STRATIGRAPHY_<TARGET>.md`.
5. **Civic & Environmental Harvester (`hoshi/civic_harvester.py`):** Queries public EPA, regulatory, and county parcel records for brownfield and infrastructure research.

---

## 7. SQLite Schema & Automated Test Suite (`pytest`)

### 7.1 Core SQLite Tables (`hoshi/db.py` & `hoshi/garden.py`)
* **`identity_state`:** Time-series log of `active_subspace`, `coherence_score`, `constraint_score`, `fource_score`, `contamination_risk`, `ambiguity_score`, and `active_capsules_json`.
* **`garden_seeds`:** Persistent Farmer's Almanac registry storing `framework_id`, `name`, `bed`, `almanac_shelfmark`, `status`, `one_line_invariant`, `rune_sig`, and `sha256`.
* **`memory_entries`:** Deduplicated (`dedupe_key`) archive of verified reflections, manifest inserts, and identity updates.
* **`bridges` & `subspace_events`:** Audit trail of every subspace transition and boundary check.
* **`chronovisor_queries` & `parsed_signals`:** Structured history of timeline reconstructions and parsed input telemetry.

### 7.2 Running the Test Suite
Run the full automated verification suite (including `tests/test_cuc_runes.py`, which validates 32-rune orthogonality, the `D(t) > 0.150` circuit breaker, SHA-256 sealing, and Flask `/api/runes` responses):
```bash
pytest -v
```
