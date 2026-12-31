# Garden Archive Implementation V1

**Status:** Implemented foundation; review required before merge or institutional adoption.  
**Scope:** Hoshi-Engine Garden persistence, history, explicit relationships, and visualization integration.  
**Authority:** This implementation is an archival and navigation mechanism. It does not determine truth, endorse claims, or grant governance authority.

## 1. Purpose

The Garden is the visualized, expanding archive of the Living Knowledge Institution. Hoshi-Engine supplies Garden storage, lifecycle operations, graph data, and a navigable visualization. The LKI remains the canonical institutional archive and governance authority.

This implementation extends the existing Farmer's Almanac, botanical lifecycle, Tree reader, Canvas, and Mycelium interface. It does not create a second Garden or replace the existing records.

## 2. Original Garden architecture

The Garden retains its original ecological organization:

- **Plots:** bounded subject and domain regions.
- **Trees:** persistent Garden records/specimens.
- **Trunks:** identifying invariant and core record structure.
- **Roots:** source material, provenance, and foundations.
- **Branches:** scoped lines of inquiry and subtopics.
- **Canopy Blossoms / Fruit:** outputs, findings, and derived artifacts.
- **Mycelium:** explicit relationships connecting records across Plots without merging their identities.
- **Porch:** exploratory work that has not been admitted to the archive.

The structure is intentionally not a strict single-parent tree. A record can participate in multiple cross-Plot relationships.

## 3. Three dimensions of growth

1. **Vertical growth:** development within a record and its subject.
2. **Horizontal growth:** relationships across records and Plots.
3. **Temporal growth:** revisions, lifecycle changes, evidence additions, review history, dormancy, quarantine, and renewed investigation.

A lifecycle stage is a botanical organization state. It is not a knowledge-confidence score and does not independently establish evidential support.

## 4. Persistent history

The `garden_growth_events` table is an append-only event ledger. Each event stores an event ID and Garden record ID, event type, actor label and rationale, JSON state snapshot, SHA-256 digest of canonicalized snapshot JSON, and creation timestamp.

The first archive-ledger initialization creates one `baseline_snapshot` per pre-existing record. Its rationale explicitly states that earlier history is unknown. This is a migration snapshot, not a reconstruction of historical events.

Subsequent planting/refresh, watering, and lifecycle-stage changes append events. Existing Garden rows remain mutable for compatibility with the current application, but the ledger preserves the states recorded at each integrated operation. Direct SQL edits and unintegrated mutation paths are not automatically captured; those remain conformance work.

The snapshot digest protects the captured snapshot representation. It is not a claim that the full record lineage, source authenticity, or institutional truth has been proven.

SQLite triggers reject UPDATE and DELETE operations against both growth-event and relationship-event ledgers. Corrections must be represented by additional events rather than rewriting prior events. This is an application/database invariant, not protection against a privileged actor replacing the database file or dropping schema objects; storage custody and backup controls remain separate requirements.

History queries return the most recent bounded window in chronological order. A bounded response must not silently imply that it contains the complete lifetime history; consumers should disclose truncation when the number of returned events reaches the requested limit.

## 5. Persistent Mycelium relationships

The `garden_relationships` table stores explicit cross-record edges with unique relationship ID, source and target record IDs, controlled relation type, description, evidence references, provenance metadata, review state, creator label, and timestamp.

Supported relation types include `shared_witness`, `same_source`, `conceptual`, `temporal`, `causal`, `structural_isomorphism`, `supports`, `contradicts`, `depends_on`, and `related`.

New relationships are always created as `unreviewed` proposals. The proposal API does not accept an `accepted`, `verified`, or `promoted` state. An edge is not evidence merely because it exists. A structural-isomorphism edge must eventually carry a reproducible comparison method and supporting evidence; the type name alone is not validation.

Relationship lifecycle events are recorded in `garden_relationship_events`.

## 6. API surface

### Read the visual graph

`GET /api/garden/graph` returns `GARDEN_ARCHIVE_GRAPH_V1`, with nodes, explicit persisted edges, and `authority: visualization_only`.

### Read record history

`GET /api/garden/records/{framework_id}/history` returns the record's append-only snapshots and their migration/history semantics.

### Read-only Lumen scene bridge

The Hoshi page answers a same-origin/allowlisted-parent postMessage request with HOSHI_GARDEN_SCENE_BRIDGE_V1. The response contains source-local record references, labels, Plot shelfmarks, lifecycle labels, invariants, and explicitly available relationship proposals. It reports whether the source is a live backend or standalone browser/static cache. In standalone mode it exports only entries explicitly mapped from the static Almanac; browser-only document-index projections are excluded. Backend mode exports the records returned by the SQLite Garden API.

The bridge is read-only. It does not expose mutation commands. It never converts framework_id into an LKI record_id, never treats a missing relationship set as an empty graph, and includes explicit limitations so the consuming interface can preserve those distinctions. The bridge is a transport projection, not the future canonical LKI_SCENE_V1 contract.

### Propose a relationship

`POST /api/garden/relationships` accepts a JSON object such as:

```json
{
  "source_framework_id": "FR-001",
  "target_framework_id": "FR-002",
  "relation_type": "shared_witness",
  "description": "Both records cite the same primary source.",
  "created_by": "declared-contributor",
  "evidence_refs": ["SOURCE-001"],
  "provenance": {"method": "manual source comparison"}
}
```

The route uses the existing browser mutation authorization guard. The supplied creator is a declared label, not proof of identity. Successful creation returns `status: proposed`, `authority: none`, and `review_state: unreviewed`.

## 7. Visualization behavior

When the Hoshi backend is available, the existing Canvas renders persisted Mycelium relationships from `/api/garden/graph`. It no longer labels lexical word overlap as structural isomorphism or as an established Mycelial edge.

If the persistent graph endpoint is unavailable, the standalone interface can still display the Almanac and botanical specimens, but it does not invent cross-record edges.

## 8. Boundaries and non-goals

This implementation does not automatically accept or verify a relationship; automatically promote a record because it has accumulated sources or watering events; treat a Tree or Fruit stage as an epistemic endorsement; infer structural isomorphism from lexical similarity; merge connected records; claim complete history for pre-ledger events; replace LKI identity, revision, evidence, provenance, or governance contracts; implement the full Porch ingestion/quarantine workflow; or implement the complete Budding Rule or evidence-independent branch identities.

## 9. Conformance work remaining

1. Align `framework_id` with LKI canonical subject/record identity and explicit revision identifiers.
2. Make every record mutation path append a history event, including cloud Almanac synchronization and future import/update paths.
3. Add a governed relationship-review lifecycle with authorization, independent review events, and revocation/supersession.
4. Implement Branch and Blossom as independently addressable objects when the LKI identity contract defines their identity semantics.
5. Implement evidence-backed Budding proposals and review gates; source-count thresholds trigger review, never automatic promotion.
6. Implement explicit UCMS coordinates and reproducible structural-comparison records before claiming those Mycelium mechanisms are operational.
7. Connect Porch submissions to quarantine and review without allowing exploratory material to silently enter the canonical archive.
8. Add UI controls for proposing and reviewing edges, with provenance and uncertainty visible to users.

## 10. Governing principle

> The Garden must be able to grow without losing its memory of how it grew.

The visualization must remain a navigational view of archival records. Reorganizing the view, increasing graph connectivity, or advancing a botanical stage cannot change record identity, evidence status, review state, or institutional authority.
