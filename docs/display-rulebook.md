# Cleo Display Rulebook

**Status: ALL FIVE primary views audited. Core canonical rules RATIFIED 2026-07-31** (session with Brandon): B6/B7 single last-sale writer with GW tie-break **+ K5 nominal-price suspicion** (GW < $500K and RT has a price → RT price wins; both nominal → show "$0 (nominal)"); D6/D12 GW authority for parcel facts with latest-valuation-date selection — **as display default, all source versions always accessible** ("conglomerate, not secret selection"); B4 asset class provisional-declared; D7 masking chain deleted post-ledger ("Owner unrecorded" + evidence); 'Named Individual(s)' = "Undisclosed individual(s)" badge app-wide; "Last engaged" = most recent activity. Entity names: GW = registered-name fact, grouping stays an identity determination. Remaining PROPOSED rows are page-level details that follow from these.

Every value the app displays maps to exactly one rule in this document — even when the rule is "verbatim from source X." A field with no declared rule is a defect (`UNDECLARED`), regardless of whether the displayed value happens to look right. This is the NULL-vs-missing-column principle applied to rules: pass-through must be a decision, not an accident.

Raw code trace with full SQL/file:line citations: `docs/_audit_properties_trace.md` (generated 2026-07-31 against the live app; records audited: PRO_00641 rich RT+GW, PRO_00001 sparse RT-only).

## How to read this

**Classification** — what kind of logic produces the displayed value:

| Class | Meaning | Test |
|---|---|---|
| Fact (source) | Verbatim from RT / GW / OSM | Two people cannot disagree |
| Fact (resolve) | Returned by an external lookup (geocoder, AgMaps) | Same |
| Fact (relate) | Mechanical count / co-occurrence / computed score | Same |
| Determination — Precedence | Which source wins for this field | Authored rule |
| Determination — Definitional | Authored definition of a concept | Authored rule |
| Determination — Temporal | How time changes state (latest, closes, tenure) | Authored rule |
| Determination — Identity | Merge/split judgments (groups, namesakes) | Authored rule |
| Overlay | User-entered CRM data; survives recompile | — |

**Status** — `ALIGNED` observed = canonical · `DIVERGENT` multiple implementations disagree · `UNDECLARED` no rule was ever authored · `KNOWN-BUG` observed behavior is wrong by any reading.

---

## Properties — Browse (`/properties`)

### Columns

| # | Field | Class | Observed rule | Canonical (PROPOSED) | Status |
|---|---|---|---|---|---|
| B1 | Address | Determination — Precedence | Address of newest RT sale wins; GW gap-fills blanks only; POI-created props use decomposed OSM address (`writer.py:686-688, 729, 1148`) | Latest-sale address wins; declared precedence RT > GW > POI-reverse-geocode; **surface `address_source`** (computed at `properties.py:337`, currently discarded) | ALIGNED (rule ok) / UNDECLARED (source never shown) |
| B2 | City / Region | Fact (RT) + gap-fill | From newest RT sale; GW fills blanks (`writer.py:699, 730, 1154`) | Same, declared | ALIGNED |
| B3 | Owner | Determination — Temporal | **Buyer of most recent transaction *that reported a building size*** — owner update nested inside bldg-size gate (`writer.py:735-751`); then GW Pass 5 overwrites name (not group link); Pass 7 fills dark props only | Owner = open-holding principal from `property_holdings` ledger (attribution-contract v2). Until repoint: buyer of most recent transaction, unconditionally | **KNOWN-BUG** — verified 2026-07-31: `current_owner_name` empty on 64,795 of 86,100 properties (75.3%) |
| B4 | Class | Determination — Definitional | `map_property_type_to_asset_class(property_type)` where property_type = **source folder path segment** (`writer.py:656-661`); POI-created hardcode retail; GW-created default 'commercial' | Declared classification rule from transaction/parcel evidence, not file-system location; folder path may seed but must be recorded as provisional | UNDECLARED (works, but the rule is an accident of scraping layout) |
| B5 | Tenants | Fact (relate: OSM POI on parcel) | Distinct `pois.brand` for property, first 3 + overflow badge (`pois.py:88-99`) | Same, declared. Note: source is `pois`, NOT `property_enrichment` | ALIGNED |
| B6 | Last Sale (date) | Determination — Temporal + Precedence | **Three different writers**: Pass 3 RT in-memory max (`>=`, no price guard); Pass 5 GW `UPDATE … WHERE most_recent_sale_date < ?` (requires date AND amount); Pass 6 PIN-bridge re-derive (only for PIN-affected props) (`writer.py:726, 1312-1317, 1397-1412`) | ONE rule, one writer: most recent dated sale across RT+GW; tie on date → GW wins (Brandon's precedence). Dated GW sale with null amount still moves the date | **DIVERGENT** |
| B7 | Price | same as B6 | same three writers; `formatCurrency` renders $0 as "—" (`utils.ts:13`) | Price of the B6-winning sale. Distinguish reported-$0/nominal transfer from missing (render "$0 (nominal)") | **DIVERGENT** |
| B8 | Ownership (yrs) | Determination — Definitional | SQL `ROUND((julianday('now') − julianday(date))/365.25, 1)` server-side (`properties.py:97`) | Years since most-recent-sale date (B6). ONE implementation, shared by browse/filter/detail. Negative values flagged as data issue, not masked as "—" | **DIVERGENT** (see D3) |
| B9 | Result count | Fact (relate) | `COUNT(*)` post-filter | Same | ALIGNED |
| B10 | Search | Fact (relate) | `LIKE %q%` on address/city/owner; FTS imported, never used (`properties.py:7, 83-85`) | Declare: LIKE or FTS, not both half-built | UNDECLARED |
| B11 | Sort | — | Whitelist of 6 keys; `transaction_count` sortable but has no column header | Sort keys = visible columns | UNDECLARED (minor) |

### Filters (each filter is a rule)

| # | Filter | Observed rule | Canonical (PROPOSED) | Status |
|---|---|---|---|---|
| F1 | Asset Class / Region / City | Exact match; option lists from `DISTINCT` where non-empty | Same — but Region option list excludes '' , and POI-created props have `region=''`, GW-created omit region entirely → **any region selection silently excludes every GW-only and POI-only parcel** | UNDECLARED exclusion |
| F2 | Sale Price | `most_recent_sale_price >=/<=` | Same, declared (inherits B6/B7 divergence) | ALIGNED |
| F3 | Ownership yrs | Same formula as B8 but **unrounded** — filter can admit rows whose displayed value sits outside the range | Same expression as B8, identical rounding | DIVERGENT (minor) |
| F4 | Building Size (sf) | Adds `building_size_unit='sf'` guard; non-sf and NULL-unit excluded | Same — **by design** (CLAUDE.md: sf-only filters). ALIGNED, declared | ALIGNED |
| F5 | Tenant Brand / Category | `id IN (SELECT property_id FROM pois WHERE …)` | Same, declared | ALIGNED |
| F6 | Active-filter badge count | Omits building-size params — with only a size filter set, badge reads 0 and "Clear all" hides while results are filtered (`PropertiesPage.tsx:164-166`) | Count every active param | KNOWN-BUG |

---

## Properties — Detail (`/properties/:id`)

### Header + stat cards

| # | Field | Class | Observed rule | Canonical (PROPOSED) | Status |
|---|---|---|---|---|---|
| D1 | Address (H1) | Precedence | As B1; if blank, first POI address; `display_address_source` computed then discarded | As B1; show source when not RT | UNDECLARED (source hidden) |
| D2 | "Never contacted" | Overlay | `COUNT(activities WHERE property_id)=0` | Same | ALIGNED |
| D3 | Ownership card ("6.8 yrs · since last sale") | Definitional | **Client-side** `computeOwnershipYears` — browser clock, local timezone (`utils.ts:68-75`); third implementation alongside B8 and F3; can differ from browse by 0.1 | One server-side implementation (B8). Verified for PRO_00641: Oct 31 2019 → 6.8 yrs ✓. Sub-label is honest ("since last sale", NOT "by current owner") — keep until ledger repoint, then switch to acquired-date of open holding | **DIVERGENT** |
| D4 | Last Sale Price card + RT/GW badge | Temporal + Precedence | As B6/B7. Badge from `most_recent_sale_source`; sub-label maps anything ≠ "RT" to "GeoWarehouse" | As B6; source enum declared {RT, GW} | DIVERGENT (inherits B6) |
| D5 | Building card ("15,752 sf · as last reported") | Temporal | Latest non-null reported bldg by sale date (`writer.py:736-743`) — rule is fine; the bug is what's nested inside it (B3) | Same rule, extracted so it gates ONLY building size. Show the report date, not just "as last reported" | ALIGNED (rule) / KNOWN-BUG (side effect) |
| D6 | Site card ("1.28 ac · Zoned C4") | Precedence + Temporal | Acreage: RT first-record-wins, **never refreshed** (`writer.py:702`); fallback `gw_assessments[0]`; zoning from `gw_assessments[0]` | Latest reported value; precedence GW (authoritative for parcel facts, per Brandon) > RT. "[0]" must mean latest valuation (see D12) | **DIVERGENT** |

### Owner card

| # | Field | Class | Observed rule | Canonical (PROPOSED) | Status |
|---|---|---|---|---|---|
| D7 | Owner name | Temporal | `current_owner_name` (B3 bug) with frontend fallback chain: blank/"N/A"/"Named Individual(s)" → latest buyer party → "Unknown Owner" (`PropertyDetailPage.tsx:509-512`). PRO_00001 shows "Springerhill Farms Inc" ONLY via this fallback — the DB column is empty | Ledger open-holding principal; frontend fallback deleted (masking belongs in no layer) | **KNOWN-BUG** (masked) |
| D8 | View Portfolio link | Identity | Rendered iff `current_owner_group_id` — set in the same bldg-gated block; GW overwrite updates name but never group id → name and link can describe different entities | Group id derived from the same ledger row as D7, atomically | KNOWN-BUG |
| D9 | Owner HQ address | Precedence | 3-tier fallback: group hq → buyer mailing address of latest txn → GW owner_mailing (`properties.py:366-399`) | Same tiers, declared; tier used surfaced in UI | UNDECLARED (rule exists, invisible) |
| D10 | Primary contact + provenance "From RT147059" | Fact (RT) + Temporal | First buyer-side party with contact on `transactions[0]` — where transactions sort is `ORDER BY sale_date DESC` on TEXT (lexicographic; '' sorts last) | Contact from the B6-winning transaction; date-typed sort. Post-ledger: named credit from `transaction_credits` | ALIGNED-ish, fragile |
| D11 | Last Engaged | Overlay | `contacts.last_engaged_date` set by CRM activity insert; rendered through `formatDate` which can't parse datetime strings → raw SQL timestamp shown | Overlay fact; fix formatter | KNOWN-BUG (cosmetic) |

### Tabs, timeline, photos

| # | Field | Class | Observed rule | Canonical (PROPOSED) | Status |
|---|---|---|---|---|---|
| D12 | "latestGw" (drives Site card, Frontage, Depth, Zoning, Ownership Type) | Temporal | `gw_assessments[0]` where list is `ORDER BY gw_id` — lexicographic id, not date; multi-assessment parcels get an arbitrary pick | Assessment with latest `valuation_date`; ties → declared tiebreak | **DIVERGENT** |
| D13 | Assessment tab fields (assessed value, valuation date, MPAC owner, mailing, description, dimensions) | Fact (GW) | Verbatim per assessment record | Same — verbatim, declared. MPAC owner is a GW fact, never merged into D7 silently (conflict = flag, don't overwrite — Brandon's open decision) | ALIGNED |
| D14 | Site Details tab (ARN, legal desc, postal) | Fact (RT/GW) | Verbatim; ARN from resolver-preferred chain (`writer.py:663-679`) | Same, declared | ALIGNED |
| D15 | Transaction timeline | Fact (relate: union) | RT txns + GW sales merged, sorted by **string** compare; `gw_sales_history` INSERT has **no dedup key** — re-running Pass 5 multiplies rows; badge count = merged rows ≠ `transaction_count` column (RT-only) | Union declared; date-typed sort; dedup key on gw_sales_history; the two "transaction count" numbers get distinct labels | **DIVERGENT** |
| D16 | Charges line | Fact (RT) | `charges.join(", ")` over array of dicts → renders "[object Object]"; TS type lies (`string[]`) | Render chargee names (+ principal when parsed) | KNOWN-BUG |
| D17 | Photo gallery | Fact (RT) | Three URL-handling implementations; `isFullUrl` guard silently drops 100% of aerial/standalone photos (relative paths); inline row photos skip the https upgrade (mixed-content blocked) | One photo-resolution rule (normalize + resolve relative against RT host or drop with reason) | DIVERGENT |
| D18 | Activity feed | Overlay | Sorts by `happened_at`, displays `created_at`; heading rendered twice | Sort and display the same field (`happened_at`); one heading | KNOWN-BUG (cosmetic) |

---

---

## Transactions — Browse (`/transactions`)

Raw trace: `docs/_audit_transactions_trace.md`.

| # | Field | Class | Observed rule | Canonical (PROPOSED) | Status |
|---|---|---|---|---|---|
| TB1 | Address / City | Fact (RT) | Per-transaction snapshot, never refreshed (correct — a transaction is a historical record) | Verbatim from the record, declared | ALIGNED |
| TB2 | Seller / Buyer | Fact (RT) | First entry of `seller_parties`/`buyer_parties` JSON | First named party + "+N" count when multiple; post-P2 shows intact SPV names | ALIGNED (until P2) |
| TB3 | Date sort (page default) | — | `ORDER BY sale_date` on TEXT, lexicographic; '' sorts to tail DESC | Date-typed ordering, blanks explicitly last | DIVERGENT |
| TB4 | Price | Fact (RT) | Verbatim; $0 renders "—" | Distinguish reported-$0 from missing (package-aware later per K1) | DIVERGENT (minor) |
| TB5 | Filters | — | **API supports city/region/min/max price; UI exposes none** — no panel, no options endpoint, no URL persistence at all | Filter parity with Properties browse + URL state | **UNDECLARED (missing UI)** |
| TB6 | Search | Fact (relate) | 4 unindexed LIKEs incl. raw-JSON party text; no ORDER BY; total = capped row count (max 50, displayed as "N total"); sorting silently no-ops in search mode; FTS table exists, rebuilt every compile, never queried | FTS-backed search with true COUNT and honest truncation indicator | **DIVERGENT** |
| TB7 | Source-HTML icon | Fact (provenance) | Browse: "provenance columns present"; Detail: "file exists on disk"; Search: absent — three semantics | One predicate (file exists), computed once server-side | DIVERGENT |

## Transactions — Detail (`/transactions/:id`)

| # | Field | Class | Observed rule | Canonical (PROPOSED) | Status |
|---|---|---|---|---|---|
| TD1 | Parties | Fact (RT) | Renders party-rows AND contact-rows through one template → contact rows show literal **"Unknown"** as the name; browse and detail read two different stores (JSON vs rows) that disagree when names are blank; 'Named Individual(s)' gets a third treatment vs property page | Entities from party list, people nested beneath their entity (post-ledger: credits). One sentinel policy app-wide | **KNOWN-BUG** |
| TD2 | Party phone | Fact (RT) | Side-level phone stamped on every party row — renders as each party's own number | Phone displayed once per side, labeled "side contact number" | KNOWN-BUG |
| TD3 | Mailing address | Fact (RT) | Hidden when the side has zero party rows (nested inside the parties branch) — unparsed names drop the address | Address renders independently of party parse success | KNOWN-BUG (same gating class as B3) |
| TD4 | Consideration | Fact (RT classifier) | cash/debt/chattels/other verbatim; charges still `[object Object]` **here** (fixed on Properties only); charges gated inside hasConsideration; principal/rate/registered/due never displayed (≈15k records of mortgage data) | Charges render chargee + principal/rate; own gate; one shared component with the property page | KNOWN-BUG |
| TD5 | ARN card | Determination — Precedence | Written by Pass 3, rewritten by Pass 6 (`LIMIT 1` no ORDER BY over gw_assessments) and by the live GW watcher; no provenance shown | ARN displays with basis chip (resolver method / PIN-bridge / GW), consistent with resolver method names | DIVERGENT |
| TD6 | Photos | Fact (RT) | 4th distinct photo implementation; aerials emitted as relative paths → guaranteed 404 on the only page that shows them; street photos mixed-content http | One shared photo-resolution helper (D17) | KNOWN-BUG |
| TD7 | Description card | Fact (RT) | Renders `description ?? transaction_note` under the label "Description" — but transaction_note is a category flag (Portfolio / Power of Sale / 80% Interest) | Note renders as a Badge (it's a classification), description as prose | DIVERGENT |
| TD8 | Brokers | Fact (RT) | Only surface in the app for broker data; unreachable except by direct navigation; plain INSERT (non-idempotent family with parties/agents/gw_sales_history) | Brokers searchable/filterable eventually; idempotent writes with the P3 schema work | UNDECLARED |
| TD9 | CRM affordances | Overlay | None — no star, log-activity, lists, notes, or issue reporter on transaction pages | Transaction pages get the standard CRM bar (they're where deal history lives) | UNDECLARED |
| TD10 | Hidden fields | — | ~30 columns returned and never rendered: ALL parcel-resolution telemetry (method/confidence/reason), trade names, care_of, law firms, companies — the branded-portfolio identifier fields from the domain-facts map | Evidence view (P5) surfaces them with provenance; trade_name/care_of feed group identity, not hidden | **UNDECLARED — highest-value hidden data in the app** |

*(Correction to Properties section item D11/roll-up 11: `formatDate` was fixed 2026-07-31 to parse SQLite datetimes — the raw-timestamp rendering claim is retired.)*

---

## Contacts — Browse + Detail (`/contacts`, `/contacts/:id`)

Raw trace: `docs/_audit_contacts_trace.md`. This page is where the attribution work lands, so most canonical rules here are "read the ledger" — already ratified in attribution-contract v2, not new proposals.

| # | Field | Class | Observed rule | Canonical (per attribution-contract v2) | Status |
|---|---|---|---|---|---|
| C1 | Transactions count (stat + tab + via badges) | Determination — Definitional | **The 2026-07-21 via_entity rollup patch is still live** (contacts.py:304-354) — the rule v2 rejected and step 4 deletes. Also poisons last_activity_date and career "N credited" | Named credits from `transaction_credits` (basis='named') only | **KNOWN-BUG (contract violation)** |
| C2 | Owned / portfolio counts | Determination — Temporal | Route re-implements a holdings walk (contacts.py:404-453) without the digit-start addr-key guard; THREE ownership rules render on one card; a FOURTH sits in an unreferenced endpoint | Open holdings from `property_holdings` (disposed IS NULL); one rule everywhere | **KNOWN-BUG** |
| C3 | Ledgers | — | `transaction_credits`/`property_holdings` built every compile, read by nothing in web/frontend (write-only); schema comment still advertises retired v1 basis | Repoint per contract steps 3-5 | KNOWN-GAP (the plan) |
| C4 | Group (browse column, subtitle, group card, map toggle, tenure fallback) | Determination — Identity | `current_group_id` = parties[0] of latest named side → legacy→auto map; propagates to ~8 surfaces | Group from credits/tenures (current employer), per contract | KNOWN-BUG |
| C5 | Contact identity | Determination — Identity | UNIQUE name fingerprint merges namesakes across careers, phones, tenure maps — no marker | Namesake tolerance = open decision in contract; at minimum surface a "shared name" flag when tenures conflict | UNDECLARED |
| C6 | "Last Activity" / "Last engaged" / "Never contacted" | Overlay + Determination | last_activity_date includes via-rows (violates Bauer acceptance case); `last_engaged_date` + `hubspot_id` not persisted in overrides → **wiped every compile**; stamps only on first activity; /promote vs /engage set different fields | Engagement = overlay facts that survive compiles; activity date = named credits only | **KNOWN-BUG (data loss)** |
| C7 | "Ownership" column on txn rows | Determination — Definitional | Years-since-sale computed in browser — rendered on seller rows and via rows | Holding duration (acquired→disposed) for holdings; nothing for sellers; `property_traded` = the outreach signal | KNOWN-BUG |
| C8 | Phone (browse) | Fact (RT) | Side-level phone stamped per contact; channel verdicts (dead/wrong_number) not consulted | Best channel from contact_phones by verdict rank | DIVERGENT |
| C9 | Tenure map attribution | Determination — Definitional | Address-canonical key built two ways ('' vs 'suite' for empty suite-type) — map shows "Unattributed" where txn tab attributes; hand-built key is marked LEGACY in code | Single canonical key from party_fingerprints.party_address_canonical | KNOWN-BUG |
| C10 | Buy Value (column + filter) | Fact (relate) | SUM over party rows without DISTINCT source_id — double-counts multi-row sides | SUM over DISTINCT transactions (or ledger credits) | KNOWN-BUG |
| C11 | Asset Class (owned) filter | — | Label says owned; SQL comment says "full history, not current-ownership" | Rename or repoint to holdings mix | DIVERGENT (label lies) |
| C12 | LinkedIn save | Overlay | PATCH with linkedin_url → guaranteed 500 (column doesn't exist on contacts; only caller shows "Failed to save") | Write to contact_field_overrides only | KNOWN-BUG |
| C13 | POI brand badges on txn rows | Fact (relate) | Current tenants rendered against historical transactions, no time bound | Label as "current tenants" or drop from historical rows | DIVERGENT (minor) |
| C14 | Notes "manual" badge | Overlay | Hard-coded; schema has no source column | Add source when import lands; until then no badge | DIVERGENT (minor) |

---

## Groups — Browse + Detail (`/groups`, `/groups/:id`)

Raw trace: `docs/_audit_groups_trace.md`. Both pages read AGRP (discovery_v2) exclusively; GRP_ ids map through `legacy_to_auto_group_map`. Legacy groups surface only in the SPVs tab and inside analytics rollups.

| # | Field | Class | Observed rule | Canonical (PROPOSED) | Status |
|---|---|---|---|---|---|
| G1 | Freshness | — | **AGRP tables survive compiles and go stale silently** — discovery runs only from a manual dev entry point; stale map rows shrink SPV lists; new GRP ids 404; refreshed_at exists (date-only) and is never shown | Discovery staleness marker in UI + discovery runs as part of (or gated with) compile — attribution-contract sequencing item 6 | **KNOWN-BUG (trust killer #1)** |
| G2 | Props / Txns / Values in one row | Determination | Txns = legacy tp.group_id population; Props/Buy/Sell = auto_group_members population; property_count fallback silently swaps to a third definition | One membership basis (post-ledger: credits/holdings per contract items 5-6) | **DIVERGENT** |
| G3 | Owned / SPVs-tab property count | Determination — Temporal | Owned = latest-side-buyer walk (A10); SPV tab shows `groups.property_count` = ARNs EVER bought, never decremented — both labeled "Properties" | Open holdings from `property_holdings` | KNOWN-BUG (contract item 5) |
| G4 | Buy/Sell Value | Fact (relate) | Full sale price added per co-buying group; self-transfers count both sides | Price counted once per deed per declared basis; package-aware (K1/K4) | DIVERGENT |
| G5 | Type badge + filter | Determination — Definitional | COALESCE of two mixes with different key vocabularies; badge map knows only one; filter options can't select fallback values | One classification vocabulary (B4 decision governs) | DIVERGENT |
| G6 | HQ address | Fact + Overlay | Raw canonical pipe key rendered through titleCase (`Toronto\|123\|yonge…`); 3 formatter implementations, display uses none; 4 provenance strings, 'user' unprotected from algorithmic overwrite | formatCanonicalAddress everywhere; provenance enum {algorithmic, manual, ai_enriched}; manual always protected | KNOWN-BUG |
| G7 | "SPVs" browse column | — | = n_members (incl. numbered corps), not SPVs | Rename to Members; SPV count from constituents | DIVERGENT (label) |
| G8 | Engaged counts | Overlay | Header/browse = derived contacts only; Contacts tab = derived + manual links — header ≠ table | One membership rule incl. manual links | DIVERGENT |
| G9 | Story narrative | Fact (profile) | Arbitrary constituent SPV's profile (latest-updated wins) represents the whole group | Profile keyed to the auto_group, or labeled with which SPV it describes | UNDECLARED |
| G10 | Properties tab | Determination | Route recomputes unified identity per-request with a different membership than the stat card (unions manual links + current_owner) — tab total can exceed the card above it | Both read the same materialized store | DIVERGENT |
| G11 | Merge workflow | Overlay | No merge UI on either page; legacy modal lives on /groups/compare which nothing links to; its search endpoint is retired → 404; AGRP merge endpoint has no UI | Merge/split surface on the group page (P3-P4 identity work needs it) | **KNOWN-GAP** |
| G12 | "Portfolio Value" filter | Fact | `total_assessed_value` = sum of purchase prices; real assessed data loaded and unused | Rename, or compute from gw_assessments (latest valuation) | DIVERGENT (label lies) |
| G13 | Omnisearch group rows | — | Mixes GRP rows (inflated ever-bought subtitle) and AGRP rows in one list | AGRP only, one count definition | DIVERGENT |

---

## Map (`/map`)

Raw trace: `docs/_audit_map_trace.md`. Measured against the property-contract §5 map commitments (parcel lines, assembly highlight, discovery states) — none of which exist yet; today's map has exactly one styling dimension.

| # | Field | Class | Observed rule | Canonical (PROPOSED / contract §5) | Status |
|---|---|---|---|---|---|
| M1 | Styling | — | Single dimension: primary_property_type. No data-state styling — POI-only, GW-only, RT-backed, engaged, stale all identical | Data-state styling: full / partial / POI-only discovery / RT-provisional; assembly highlight-together | **KNOWN-GAP (P5)** |
| M2 | POI layer | Fact (OSM) | **Does not exist** — /api/geo/pois is dead code; tenants appear only as popup badges. The "see all brand locations, fill in the blanks" discovery workflow has no surface | POI layer with discovery styling — the prospecting frontier | **KNOWN-GAP (P5, Brandon's core workflow)** |
| M3 | Exclude-known-groups | Overlay + Identity | No owner/group filter of any kind on the map | Engaged-groups exclusion filter (blocked on group identity trust — stray task) | KNOWN-GAP (workflow step 2) |
| M4 | Data transport | — | /geo/properties = unbounded full-table dump + full POI scan, fetched once; parcels bbox scan with no lat/lng index | Bbox+filter server-side, indexed; evaluate tiles when assemblies land | DIVERGENT (perf) |
| M5 | Popup assessed/zoning | Fact (GW) | gw_assessments LIMIT 1, no ORDER BY — arbitrary row | Latest valuation_date (same D12 rule) | KNOWN-BUG |
| M6 | Price filter nulls | — | Unpriced coerced to $0 (passes max, fails min); adjacent filters use null-exclusion — two policies on one bar | One declared null policy (exclude from bounded filters, count shown) | DIVERGENT |
| M7 | Brand filter universe | Overlay | User favorites only; non-favorite tenants unfilterable, silently dimmed as non-match | All registry brands filterable; favorites as default view, not the universe | DIVERGENT |
| M8 | Counters | — | Filter bar = global filtered count; panel = viewport capped at 200 with no indicator | Label universes; "showing 200 of N" | DIVERGENT (minor) |
| M9 | Popup photo | Fact (RT) | 4th photo implementation, http mixed content | Shared photo helper (D17) | KNOWN-BUG |
| M10 | Type options | — | Hardcoded list on map, API-derived elsewhere; unknown types unfilterable + gray | One source (/properties/filters) | DIVERGENT (minor) |

---

## Divergence roll-up (prioritized)

**P0 — already covered by the attribution/ledger work (do not re-fix piecemeal):**
1. B3/D7/D8 owner-gated-by-building-size + GW name overwrite + frontend masking. Fix = repoint to `property_holdings` (attribution-contract v2, Pass 8 already shipping additively). The browse screenshot is the evidence: Owner column "—" on ~¾ of rows.

**P0 — needs a decision + single-writer fix (new):**
2. B6/B7 last-sale price/date: three writers, three rules (RT `>=` no-price-guard / GW strict-`<` needs-amount / PIN-bridge selective). Also `most_recent_source_id` never updated after Pass 3 — stale the moment GW wins (verified: 41 properties currently carry source='GW' with an RT most_recent_source_id). Candidate canonical rule stated at B6; needs Brandon's ratification, then one compiler pass owns these columns.

**P1 — wrong-value bugs, small blast radius:**
3. D12 "latest" GW assessment is order-by-id. 4. D6 acreage first-record-wins, never refreshed. 5. D15 gw_sales_history no dedup key — not hypothetical: 13 duplicate row-groups exist in the table today. 6. D3/B8/F3 ownership-years triple implementation (server UTC vs browser local). 

**P2 — display/UX defects, no data risk:**
7. D16 charges [object Object]. 8. D17 photo handling (aerials dead code, mixed content). 9. F6 filter badge omits building size. 10. F1 region filter silently excludes GW/POI-only parcels. 11. D11/D18 datetime formatting + duplicated heading + dead Log Call/Send Email buttons. 12. D1 `display_address_source` discarded. 13. `asset_subclass` selected/indexed/filtered but never written.

### Cross-page roll-up (added 2026-07-31, full-app audit)

**P0 — data-loss and contract violations (fix ordering: these first):**
A. Contacts C6: `last_engaged_date` + `hubspot_id` not persisted in overrides — **engagement history is silently wiped on every compile.** One-line overrides addition; do before the next compile.
B. Contacts C1/C2: the 2026-07-21 via_entity patch and the route-level holdings walk are live contract violations — resolved by attribution steps 3-5 (repoint, then DELETE the patch), not by piecemeal fixes.
C. Groups G1: discovery staleness — every group number on screen may describe a previous compile, invisibly. Marker + run-with-compile gating.

**P1 — wrong values displayed:**
Transactions TD1/TD2/TD3 ("Unknown" parties, cloned phones, hidden mailing addresses); TD4 charges (same fix as Properties, shared component); Groups G4 value double-counting, G6 HQ pipe key, G10 tab-vs-card totals; Map M5 arbitrary assessed value; Contacts C7 years-since-sale on seller rows, C10 buy-value double-count, C12 LinkedIn save 500.

**P2 — missing surfaces the workflows need (feed P5 design):**
Transactions TB5 (filters exist in API, no UI); Map M1/M2/M3 (data-state styling, POI discovery layer, exclude-known-groups — Brandon's prospecting steps 1-2 have no surface today); Groups G11 (no merge UI reachable; two broken modals 404/405).

**Cross-cutting patterns (fix once, apply everywhere):** four photo implementations → one helper; three canonical-address formatters → one; TEXT-date ORDER BY on five surfaces; `$0 ≡ missing` in every currency formatter call; no-`.catch` fetches on most pages (permanent "Loading…" on error); FTS tables rebuilt every compile and queried by zero routes (3×); plain-INSERT non-idempotent derived tables (parties, brokers, agents, gw_sales_history); route-level reimplementations of determinations (≥7 distinct ownership/credit rules counted across routes — the two-ledger repoint eliminates them all).

**Open decisions for Brandon (blocking canonical ratification):**
- B6 tie-break: GW over RT on same-date sales — confirm.
- D6/D13: GW authoritative for parcel facts (acreage, zoning, dimensions) even when RT is newer — confirm scope.
- B4: is folder-path-derived asset class acceptable as the permanent rule, or provisional pending a classification pass?
- D7 masking: delete the frontend "Unknown Owner" fallback chain once ledger repoints, or keep as last-resort display?
