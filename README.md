# Hoshi Engine (`v3.2.0`)

[![DOI](https://zenodo.org/badge/github/1207397827.svg)](https://doi.org/10.5281/zenodo.25140513)

## Live Demo & What This Does

* **Live Web Workstation (No Install Required):** [https://thefourceprinciples.github.io/hoshi-engine/hoshi/index.html]
* **What It Does:** A local-first cognitive archive, SHA-256 verified knowledge vault (`O = 1.00`), and deterministic state router built with Python 3, Flask, SQLite, and GitHub Actions. It enforces a 32-Rune Coherence-Under-Constraint gate (`D(t) ≤ 0.150`), harvests verified primary sources and civic/EPA parcel records, and feeds tamper-evident dossiers into the [Lumen Observatory](https://thefourceprinciples.github.io/Lumen/).
* **Complete Technical & Operator Manual:** [USER_GUIDE.md](USER_GUIDE.md)

**Local-first cognitive archive, zero-speculation epistemic exocortex, and autonomous multi-pillar research engine built with Python 3, Flask, SQLite, and GitHub Actions.**

Hoshi functions as a cryptographically hashed knowledge vault (`O = 1.00`) and deterministic state router that supplies verified primary texts, museum catalog leads, civic/environmental records, and geospatial dossiers to the **Lumen Observatory** front-end rather than allowing unverified web browsing or hallucinations.

---

### Core Architecture & Multi-Pillar Epistemic Pipeline

1. **Zero-Trust Institutional Whitelist (`hoshi/whitelist_compendium.json`):** Enforces a 7-pillar institutional allowlist covering ancient near-eastern and Mediterranean corpora, Asian and Islamic canons, indigenous archives, national libraries, public domain commons, and peer-reviewed indexes.
2. **Sanitized Multi-Pillar Harvester (`hoshi/harvester.py`):** Strips HTML/scripts, neutralizes prompt-injection directives inside quarantined sandboxes, computes a **SHA-256 cryptographic digest** (`O = 1.00`), and writes verified bundles to `canon/ANCHOR_<TARGET>.md`.
3. **Global Museum & Papyrological "Vault Hunter" (`hoshi/vault_hunter.py`):** Extracts attested lexical fingerprints and non-Latin script tokens, querying open catalogs (`OpenAlex`, `Internet Archive`) to generate `canon/VAULT_HUNT_<TARGET>.md` leads.
4. **Geospatial Provenance & Taphonomy Stratigraphy (`hoshi/stratigraphy.py`):** Maps historical acquisition trails, monastic scriptorium networks, and preservation filters into `canon/STRATIGRAPHY_<TARGET>.md`.
5. **Civic & Environmental Record Harvester (`hoshi/civic_harvester.py`):** Queries public EPA, regulatory, and county parcel records for brownfield and infrastructure research.
6. **32-Rune CUC Gate & Circuit Breaker (`hoshi/cuc_runes.py`):** Evaluates every state transition against `D(t) ≤ 0.150` (`Lumen-Hoshi-CUC-32`), automatically halting or quarantining contaminated/high-entropy payloads (`ᛰ → ᚺ → ᛁ`) and sealing admissible states with a **SHA-256 digest (`Sigillum ᛪ`)**.
7. **The Farmer's Almanac & CAS Field Cards (`hoshi/garden.py`):** Dewey-style SQLite knowledge registry (`ZONE-000` through `ZONE-400`) supporting `Plant`, `Water` (Levels 1–3), `Promote`, `Quarantine`, `Compost`, `Market`, `Garden Harvest`, and 5-line **CAS Pocket Field Cards**.
8. **Stateful Subspace Router, REST API & Web Workstation (`hoshi/router.py`, `hoshi/db.py`, `hoshi/app.py`, `hoshi/index.html`):** Local Flask & SQLite engine (`http://127.0.0.1:5001`) providing deterministic subspace routing (`REFLECTIVE`, `BRIDGE`, `EXECUTION`, `ARCHIVE`, `IDENTITY`, `CHRONOVISOR`), REST endpoints (`/api/command`, `/api/almanac`, `/api/memories`, `/api/runes`, `/api/cas/<fr_id>`, `/health`), and a dual-mode browser workstation UI.
---

### Repository Layout

```text
hoshi-engine/
├── .github/workflows/chronovisor_sleep.yml  # Scheduled & on-demand research pipeline
├── canon/                                   # SHA-256 verified dossiers & stratigraphy reports
├── hoshi/
│   ├── app.py                               # Flask REST API, CORS allowlist & 32-rune endpoints
│   ├── cuc_runes.py                         # 32-Rune CUC gate evaluator, D(t) breaker & SHA-256 sealer
│   ├── db.py                                # SQLite schema initialization & state query helpers
│   ├── garden.py                            # Farmer's Almanac registry & CAS Pocket Field Card builder
│   ├── router.py                            # Subspace state collapse, bridge logging & manifest ingestion
│   ├── parser.py                            # Signal normalization, contamination detection & intent classifier
│   ├── harvester.py                         # Whitelisted 7-pillar academic/archive harvester
│   ├── vault_hunter.py                      # OpenAlex & Internet Archive parallel catalog hunter
│   ├── stratigraphy.py                      # Geospatial provenance & taphonomy filter mapper
│   ├── civic_harvester.py                   # EPA, regulatory & county parcel public record harvester
│   ├── whitelist_compendium.json            # 7-pillar institutional domain allowlist
│   └── index.html                           # Dual-mode Hoshi Core Web Workstation UI
├── tests/
│   ├── test_hoshi.py                        # Core router, parser & SQLite verification suite
│   └── test_cuc_runes.py                    # 32-Rune CUC gate, D(t) breaker & SHA-256 test suite
├── app_identity.py                          # CLI and local web server entry point (Port 5001)
├── index.html                               # GitHub Pages root redirect to ./hoshi/index.html
├── RESEARCH_QUEUE.md                        # Dynamic autonomous research queue synced with Lumen
├── USER_GUIDE.md                            # Complete technical manual, REST API docs & Almanac guide
├── README.md                                # System architecture & quickstart
└── requirements.txt
```

---

### Quickstart

> For complete REST API documentation, manifest schemas, and Almanac command syntax, see **[`USER_GUIDE.md`](./USER_GUIDE.md)**.

* **Autonomous Cloud Research Mode:** Dispatch topics from the **Lumen Observatory** via `queue <topic>` or trigger the `chronovisor_sleep.yml` GitHub Action.
* **Web Workstation Mode:** Open (https://thefourceprinciples.github.io/hoshi-engine/hoshi/index.html) (or click **Hoshi Core** inside Lumen); automatically connects to `http://127.0.0.1:5001` when local Flask is running and falls back to browser cache when offline.
* **Local SQLite & Flask Server Mode:**
  ```bash
  pip install -r requirements.txt
  HOSHI_WEB=1 python app_identity.py   # Launches local REST API & Web UI at http://127.0.0.1:5001
  python -m pytest -v                  # Runs automated verification suite
  ```
### License
AGPL-3.0 / MIT Dual-Track Open-Core Research Architecture — `thefourceprinciples`


## Bounded File Ingestion (2 GiB)

Hoshi exposes `POST /api/files/parse` for raw-body uploads. Supply the original filename in the `X-Filename` header and send the file bytes as the request body (not a multipart form). The endpoint streams the upload, enforces a 2 GiB ceiling, computes SHA-256, and parses ZIP, PDF, DOCX, TXT, Markdown, CSV, JSON, and XML.

ZIP extraction rejects traversal paths, symbolic links, encrypted entries, excessive entry counts, oversized members, and excessive expansion. Expanded archive data is capped at 4 GiB. PDF, DOCX, JSON, and XML parsing is capped at 512 MiB per document; individual ZIP members are capped at 1 GiB. The returned text preview is capped at 100,000 characters.

Parsing is not evidence validation or archive promotion. Files and extracted content are temporary and are removed after parsing; responses identify inputs as `UNTRUSTED_INPUT_PENDING_REVIEW` and set `persisted: false`. Deployment infrastructure and available disk space must also permit uploads of this size.

The endpoint accepts loopback clients by default. For non-loopback deployments, set `HOSHI_INGEST_TOKEN` and send `Authorization: Bearer <token>`; do not expose an unauthenticated 2 GiB upload route. Cross-origin clients must send the `X-Filename` header.

Peak temporary disk use can approach the 2 GiB source plus the 4 GiB ZIP expansion allowance. Ensure the service has sufficient temporary storage. Nested ZIP archives are reported but are not recursively extracted; PDF text extraction does not perform OCR.
