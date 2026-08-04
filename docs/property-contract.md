# Property Contract (v1.0 — RATIFIED 2026-07-31)

**Status: RATIFIED by Brandon 2026-07-31 (interactive session). Phases 2-5 of docs/property-rewire-plan.md are unblocked; each phase still gets its own go-ahead before code.**
Companion to `docs/attribution-contract.md` (people/entities) — this contract covers land: parcels, packages, and properties.
Derived from the RT79077 walkthrough (2026-07-31): $171M / Jun 15 2011 / 16 PINs / 2 power centres / CREIT (now Choice).

---

## 1. Definitions

| Term | What it is | Kind |
|---|---|---|
| **Parcel (PIN)** | LRO title parcel. The unit that legally trades. | Fact (GW/LRO) |
| **Assessment parcel (ARN)** | MPAC roll number + polygon. Often already the union of several PINs under one owner (Vega strip: 6+ PINs, 1 ARN, 20.57 ac polygon ≈ sum of PIN areas). Remains the geometric backbone. | Fact (MPAC/AgMaps) |
| **Package** | The set of parcels conveyed in one deal. Carries the price. RT79077 = 16 PINs, $171M. | Determination (membership) |
| **Property** | Maximal set of contiguous parcels under common beneficial control. The prospectable unit ("would Choice sell it?"). RT79077 contains TWO: Winston Churchill PC (13513-block) and Erin Mills PC (13413-block). | Determination (formation) |
| **Group / beneficial owner** | Corporate parent behind registered owners (CPH (Ontario) Inc → CREIT → Choice). | Determination (identity, per attribution-contract) |
| **Centre name** | Display name for a property ("Erin Mills Power Centre"). Sources: RT name-lines, owner-published, OSM. | Fact w/ precedence |

A package is **not** a property: one deed can convey many properties (RT79077), and one property can assemble across many deeds. The two determinations never share a definition, only evidence.

## 2. Evidence catalog — each determination consumes ONLY its declared edges

| Determination | Declared evidence (Relate/Resolve facts) | Explicitly NOT evidence |
|---|---|---|
| Package membership | GW "PINs transferred together" (authoritative once captured); same deed date+price+parties across GW records; RT multi-address block (**provisional until a GW capture decides — Brandon's rule**) | Adjacency, owner-name similarity |
| Property formation | Parcel contiguity (see §3); common beneficial control (from group identity); package co-membership (supporting, not sufficient — the 16 PINs are one package, two properties) | Name similarity alone, "same plaza vibe", brand presence |
| Group identity | Exact-name normalization, corporate/mailing address match, care_of, transferred-together history | First+last name matches (that edge belongs to contacts) |
| Contact identity | First+last name fingerprint | Corporate address |

The lens discipline: an edge type not declared for a determination cannot influence it. This is what keeps 2460 Winston Churchill (Oakville) out of Erin Mills PC — owner-name similarity is not property-formation evidence, and contiguity fails (across Dundas).

## 2b. Source roles — RT proposes, GW hardens

RT is the **breadth layer**: every transaction since the late 90s, arriving daily, with multi-address blocks, party chains, and description figures. GW is **depth on demand**: hand-pulled, one parcel at a time; it will never cover 86k properties. The architecture follows:

- **RT alone builds the provisional graph, everywhere.** Every multi-address RT transaction = a provisional package (N addresses → N resolved parcels, all linked). RT description blocks yield per-property names, sf, acreage, tenant counts. Buyer/seller chains through group identity yield ownership continuity (holdings-ledger logic).
- **S1 — Partial-disposition rule (RT-only, database-wide):** if a later transaction's parcel falls within an earlier package/property footprint AND its seller matches the earlier buyer via group identity, it is a partial disposition: auto-relate the transactions, end the parcel's membership in the timeline, flag the change. *Rationale: RT186374 (2955 Hazelton, $8.15M, 2024) was fully derivable from RT79077 and was missed only because (a) transactions carry a single property_id, so five of six resolved address links were dropped, and (b) the buyer's SPV name was fragmented by the party parser, so seller-of-2024 never matched buyer-of-2011. The data was present; the model had no slot for it.*
- **Every provisional determination carries basis + confidence and renders as provisional.** A GW capture upgrades it in place (K3). Map/discovery states extend to: "package proposed by RT, unconfirmed" — a click target for the GW queue, same loop as POI-only parcels.
- GW's precise role: confirm package membership (PIN lists), fix entity names (intact SPVs), settle conflicts (Vega pads).

## 3. Property-formation rules

- **P1 — Contiguity.** Parcels are contiguous when their polygons touch. A **public road always severs** (ratified 2026-07-31). Private internal roads, access strips, and parking parcels **join** — they are members like any other parcel.
- **P2 — Connective tissue.** A spatial gap between two same-owner parcels signals a **missing member**, not non-membership (Vega strip↔pads gap ≈ 30 m = the uncaptured access parcel, likely PIN 134130031). Formation must query the full parcel fabric (AgMaps neighbours), not just parcels we hold records for.
- **P3 — Common control.** Membership requires common beneficial control per group identity — registered owners may differ (Sport Chek/Winners/Staples building may sit in 3 corps) if the corporate graph joins them. If the graph can't join them, the parcels stay separate properties and the boundary is flagged for review, not guessed.
- **P4 — Severance.** When control diverges (pad sold off), the property splits. Membership is a **timeline**, not a set: `(parcel, property, from, to)`. History is preserved **bidirectionally** — the severed Jack Astor's pad keeps the $171M package in its history ("came from Erin Mills PC"); the centre's history keeps the pad's departure. Ratified 2026-07-31.
- **P5 — Recompute, never patch.** Properties are re-derived from current facts on every compile (same principle as the credit/holdings ledgers). Property IDs persist via app_meta-style keying so CRM data (deals, notes, stars) attached to a property survives recompute. CRM attachments live at property level; the membership timeline makes "as-of" display possible.

## 4. Package rules

- **K1 — Price is package-level, full stop.** No allocation to member properties, ever, from any source we currently hold — no source states it ("even without Cleo, nothing tells me Choice paid X for Erin Mills"). Member property pages reference the package: "Part of $171M portfolio sale · 2 properties · Jun 15 2011."
- **K2 — Size/figures allocation precedence:** owner-published (future Choice-scrape → property_capture tables) > RT-stated per-property figures (RT79077 description states 233,581 sf / 25.33 ac and 320,002 sf / 29.49 ac) > unallocated. Allocated figures carry their basis.
- **K3 — Membership precedence:** GW transferred-together list > RT address block. RT stands until a GW capture decides concretely.
- **K4 — Aggregates use packages, not per-property price.** Group portfolio totals, browse sorting, and filters must not double-count a package across members.
- **K5 — Nominal-price suspicion (RATIFIED 2026-07-31).** GW sometimes registers a transfer at a nominal price for tax reasons while RT carries the real consideration. Price selection for a sale event: GW price wins when ≥ $500,000; when GW price < $500,000 and RT reports a price, RT's price wins; when neither source has a real price, display the nominal verbatim as "$0/$2 (nominal)". Divergent prices always both visible in the evidence view (see §5).

## 5. Display commitments (evidence + synthesis)

- **Two views on every property page.** *Evidence:* every record verbatim, by source — each GW PIN report, the RT transaction, POIs, with provenance and capture date. Nothing hides. *Synthesis:* the decided view — one name, one polygon union, one beneficial owner, package-aware pricing. Synthesis never deletes or overwrites evidence; conflicts flag, never clobber.
- **Precedence selects a display default, never silently discards (Brandon, ratification session):** "a conglomerate of information as opposed to secretly selecting one option." Every field whose value was chosen by a precedence rule shows its winner by default with all other source versions one disclosure away — so rule behavior is auditable from the page itself. Data integrity over tidiness.
- **Map.** Parcel lines always visible. All parcels of one property **light up together** on hover/select. Three data-states styled distinctly: full record (RT+GW) / partial (one source) / **POI-only = discovery target** (brands present, no ownership on file) — the map is the prospecting queue for "get the GW for this one."
- **Severed pads** display as standalone properties (own opportunity, own owner) with their former-member history intact.

## 6. Capture requirements (Acquire-layer, found in this walkthrough)

- GW capture MUST expand every "More" disclosure before snapshot — the transferred-together list is truncated to 3 PINs otherwise (verified against all 7 uploads; full 16-PIN list renders only after click).
- GW capture MUST retain the ARN block when present (absent from all 7 uploads).
- GW parser MUST surface the transferred-together list as a first-class field (capture-every-field rule) → feeds package membership directly.

## 7. Acceptance cases (all from RT79077 — must pass before any surface repoints)

- **AC1 Two-centre split:** 16 package PINs form exactly 2 properties (13413-block w/ pads+connective; 13513-block), both linked to the one $171M package; neither property page claims $171M as its own price.
- **AC2 Oakville exclusion:** 2460 Winston Churchill Blvd (PIN 249020552, CPH Inc., across Dundas) joins nothing, despite owner-name similarity and adjacency-across-road.
- **AC3 Connective parcel:** formation over the full fabric pulls the access parcel (≈PIN 134130031) into Erin Mills PC; the strip+pads gap closes; polygon union is one shape.
- **AC4 Severance (REAL, not simulated):** PIN 135130052 (2955 Hazelton Place, 1.18 ac) sold Aug 1 2024 for $8,150,000 to Summerlea 60 Inc — captured by BOTH sources: GW sales history and RT186374 → PRO_37349. Post-contract: pad displays as standalone property (owner Summerlea 60 Inc) with $171M package provenance in history; centre's membership timeline shows 135130052 member 2011-06-15 → 2024-08-01. Today PRO_37349 shows no owner at all (rulebook bug B3) and no relation to the centre — the before/after for this whole effort.
- **AC5 Discovery:** a POI-only parcel (e.g., Costco, 3180 Laird) renders as discovery-state on the map; ingesting its GW upgrades its state and re-runs formation without touching CRM data.

## 8. Decisions (ratified 2026-07-31 unless noted)

1. **Marketed-as-one across a public road → TWO properties + a "related complex" link.** P1 stays absolute; the relation carries the commercial reality. No override machinery.
2. **UI naming → Property = the assembly.** Today's 86k ARN records become "Parcels" (still fully browsable). Semantic shift lands with P5; browse/map/search meaning changes deliberately, not incrementally.
3. **Formation workflow → auto-propose, Brandon confirms.** Pipeline proposes from declared evidence; a review queue (UI) confirms before display. Deed-level evidence still queues — Oakville-class near-misses get human eyes.
4. **Choice-scrape field contract** — still deferred until this structure lands.
5. **Vega pads membership (K3 live test)** — evidence-pending, not a decision: pull GW for PRO_76665's PINs; K3 resolves it.
6. **Entity names (ratified with refinement):** the GW registered-owner name is the authoritative *registered-name fact* — exactly what's on title, what offers and lawyers use. It does NOT directly name the beneficial owner: common-ownership grouping remains an Identity determination consuming all name evidence (GW title names, RT party blocks, trade names, care_of). All name versions display with provenance so rule behavior is auditable. RT party blocks remain provisional facts until the P2 parser fix.
7. **PIN churn** — accepted as a fact of the domain; membership is a timeline. Adjacent/predecessor PIN references in GW reports: capture-every-field applies; identify their section before use (open follow-up, non-blocking).
8. **Owner display when unknown (D7):** delete the frontend masking chain after ledger repoint; blanks render as "Owner unrecorded" + evidence drawer + GW capture-queue link.
9. **'Named Individual(s)' sentinel:** one policy app-wide — a distinct "Undisclosed individual(s)" badge. It is information (RT suppressed a person's name), never a group, never masked.
10. **"Last engaged" semantics:** most recent activity (not stamp-once). First-contact date stays available from the activities log/attribution strip.
11. **Nominal prices:** see K5.
