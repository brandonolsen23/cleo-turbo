# Property Rewire — Phased Plan (v0 DRAFT)

**Status: PROPOSAL. Per working rules, no phase starts coding until Brandon approves that phase.**
Companion docs: `docs/property-contract.md` (the rules), `docs/display-rulebook.md` (display audit, Properties section), `docs/attribution-contract.md` (people/entities — runs in parallel, referenced not duplicated).

Sequencing follows the attribution playbook that worked: spec → additive build → reconciliation/parity → repoint → delete old paths. Nothing user-facing changes until Phase 5.

---

## Phase 0 — Ratify (no code)

- Brandon reviews property-contract v0.2; open items 1-7 each get a decision or an explicit "deferred."
- Rulebook canonical column for Properties ratified (esp. B6/B7 last-sale rule, D6/D12 GW-authority scope).
- **Gate:** contract marked v1.0.

## Phase 1 — Capture & GW parser (Acquire/Clean; no schema risk)

1. GW capture flow: expand every "More" disclosure before snapshot; retain ARN block when present.
2. GW parser: surface `pins_transferred_together` (full list), sale party names, and the unexplored adjacent/predecessor PIN references as first-class fields in clean-data (NULL when absent — capture-every-field).
3. Mark existing 1,008 GW clean records: which have truncated transfer notes → recapture queue (UI list, no CLI).
- **Gate:** re-parse of the 18 RT79077-case files yields the full 17-PIN package from any member's record.

## Phase 2 — RT parser fixes (Clean; touches group identity — highest hidden risk)

**⚠ TWO GATES ADDED (Brandon, 2026-08-04) — no reprocess until both pass:**
- **Gate A — RT HTML coverage audit.** Verify the clean record captures every section the RT
  detail HTML exposes (capture-every-field). All parser gaps found get fixed in THIS phase so
  the 126k-record reprocess runs ONCE. Known gaps going in: continuation-line joins ("(" and
  "&" patterns), description-block figures (per-property sf/acreage/tenants), charge detail
  fields (principal/rate/registered/due), address-group rule.
- **Gate B — Unified-group contract ratified.** The GRP-id migration lands directly into ONE
  unified group process (legacy GRP_ + AGRP_ both deprecated), not into the current dual
  system — id churn is paid once. Contract extends docs/attribution-contract.md: compiler
  emits raw entity facts; the identity layer owns THE groups (single id space); ledgers
  attribute against them; staleness (rulebook G1) resolved structurally.

1. Party parser joins parenthetical/continuation lines: "Canadian Property Holdings (Winston Churchill One) Inc" survives as one name.
2. Description-block parser: per-property name lines, sf, acreage, tenant count, leased % → structured allocation facts (basis: 'rt_description').
3. Address-group rule: a name-line groups the street-address lines that follow it (RT79077's two centres) → grouping stored as fact.
- **⚠ DECISION REQUIRED before running:** fixed party names change `normalize_group_name()` output → new GRP_ ids for every previously-fragmented entity. CRM data pinned to old groups (notes, group_contacts, merges, overrides) must migrate. Proposal: build old-norm → new-norm mapping from a dry-run diff, migrate `app_meta` keys so existing GRP_ ids follow the corrected names; reconciliation report before/after. This is the riskiest step in the whole plan.
- **Gate:** RT79077 reprocessed → buyer parties intact; group count delta explained line-by-line; zero orphaned CRM rows.

## Phase 3 — Additive stores, labeled by stage (nothing reads them yet)

New tables/caches, all derived (rebuilt each compile), keyed for stability via app_meta. Each lands in the stage that owns it, and each is an amendment to `docs/field-contract.md`:

**Resolve outputs:**
1. `transaction_parcels` — many-to-many transaction ↔ resolved parcel, one row per RT address line / GW PIN, with per-link method, confidence, basis. (Kills the single-property_id drop.)
2. Parcel-fabric neighbour cache — AgMaps adjacency pulls, cached like the parcel cache. **Determine never calls an external API**; formation reads this cache. (Recompute-wholesale requires it.)

**Relate outputs (edge tables — the materialized lens catalog):**
3. `parcel_adjacency` — contiguity edges from polygon geometry + neighbour cache, with severance class (touches / public-road-severed / gap).
4. `pins_transferred_together` — package co-membership edges from GW transfer notes.
5. Entity-link evidence edges (corp-address / care_of / exact-name) — shared with the attribution track.

**Determine outputs:**
6. `packages` + `package_members` — deed identity (date+price+parties), member parcels, basis ('gw_transfer_note' | 'rt_address_block'), status (confirmed/provisional).
7. `property_assemblies` + `assembly_members(parcel, from, to, basis)` — formation output with membership timeline.

- **Rule: each determination consumes ONLY edge tables and stage stores — no inline geometry math, no API calls, no raw-source reads.** This is what keeps the lens discipline real rather than documentation.
- **Gate:** full compile green; row counts reconcile against transactions/gw_assessments; no existing surface changed; field-contract.md updated per stage.

## Phase 4 — Determinations (Determine)

1. Package membership: GW transfer-note authoritative, RT address block provisional (K3).
2. Property formation: contiguity from `parcel_adjacency` edges (public road severs, private access joins) × common control (group identity). Reads Relate/Resolve stores only — fabric gaps trigger entries in the Resolve neighbour-fetch queue, never inline fetches. Confidence + flags for unjoinable boundaries (P3).
3. Partial-disposition sweep S1 database-wide: auto-relate later sales out of earlier packages; write membership timelines.
4. Reconciliation report: counts, acceptance cases AC1–AC5 as automated tests (Summerlea case is the severance fixture).
- **Gate:** AC1–AC5 pass; divergence inventory vs current display reviewed by Brandon.

## Phase 5 — Display repoint (Display; the redesign)

1. Property page: evidence view (every source record verbatim w/ provenance) + synthesis view (assembly, polygon union, beneficial owner, package-aware pricing). Delete frontend masking fallbacks (rulebook D7).
2. Map: parcel lines always; assembly highlight-together; data-state styling (full / partial / POI-only discovery / RT-provisional package). Click-to-queue GW capture.
3. Browse + filters: package-aware price (no double-count), assembly-level rows where ratified (open item 2 naming decision governs).
4. Rulebook P0/P1 fixes land here where not already superseded (single last-sale writer, latestGw by valuation_date, gw_sales_history dedup key, ownership-years single implementation).
- **Gate:** RT79077 flagship renders: two centres, one package, severed Hazelton pad standalone with provenance; Oakville plaza unrelated.

## Parallel track (already underway, not this plan)

- Credits/holdings ledgers (attribution-contract) → properties.current_owner repoint. Phase 4 formation consumes group identity from that work; sequencing dependency noted, not duplicated.

## Out of scope until structure lands (per Brandon)

- Choice/owner-published scraping (field contract deferred).
- Any UI naming flip ("property"→assembly) before open item 2 is decided.
