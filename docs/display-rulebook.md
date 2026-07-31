# Cleo Display Rulebook

**Status: DRAFT — Properties section only. Canonical rules marked PROPOSED are Claude's drafts awaiting Brandon's ratification.**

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

## Divergence roll-up (prioritized)

**P0 — already covered by the attribution/ledger work (do not re-fix piecemeal):**
1. B3/D7/D8 owner-gated-by-building-size + GW name overwrite + frontend masking. Fix = repoint to `property_holdings` (attribution-contract v2, Pass 8 already shipping additively). The browse screenshot is the evidence: Owner column "—" on ~¾ of rows.

**P0 — needs a decision + single-writer fix (new):**
2. B6/B7 last-sale price/date: three writers, three rules (RT `>=` no-price-guard / GW strict-`<` needs-amount / PIN-bridge selective). Also `most_recent_source_id` never updated after Pass 3 — stale the moment GW wins (verified: 41 properties currently carry source='GW' with an RT most_recent_source_id). Candidate canonical rule stated at B6; needs Brandon's ratification, then one compiler pass owns these columns.

**P1 — wrong-value bugs, small blast radius:**
3. D12 "latest" GW assessment is order-by-id. 4. D6 acreage first-record-wins, never refreshed. 5. D15 gw_sales_history no dedup key — not hypothetical: 13 duplicate row-groups exist in the table today. 6. D3/B8/F3 ownership-years triple implementation (server UTC vs browser local). 

**P2 — display/UX defects, no data risk:**
7. D16 charges [object Object]. 8. D17 photo handling (aerials dead code, mixed content). 9. F6 filter badge omits building size. 10. F1 region filter silently excludes GW/POI-only parcels. 11. D11/D18 datetime formatting + duplicated heading + dead Log Call/Send Email buttons. 12. D1 `display_address_source` discarded. 13. `asset_subclass` selected/indexed/filtered but never written.

**Open decisions for Brandon (blocking canonical ratification):**
- B6 tie-break: GW over RT on same-date sales — confirm.
- D6/D13: GW authoritative for parcel facts (acreage, zoning, dimensions) even when RT is newer — confirm scope.
- B4: is folder-path-derived asset class acceptable as the permanent rule, or provisional pending a classification pass?
- D7 masking: delete the frontend "Unknown Owner" fallback chain once ledger repoints, or keep as last-resort display?
