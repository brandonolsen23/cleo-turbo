# Parcel Coverage — Design Proposal

Status: **proposal, awaiting approval.** Touches schema, compiler and the resolver contract.
Written 2026-08-05. Evidence record: RT79077 (Winston Churchill + Erin Mills Power Centres,
2011-06-15, $171,000,000, 18 PINs / 5 ARNs across two sites).

---

## 1. The problem, measured

### 1.1 The compiler keeps one address and one parcel

`cleo/compiler/writer.py`:

```python
display_address = addrs[0].get('display', '') if addrs else ''
# Property (one per ARN — only when we have validated geometry)
```

- **Only the first address line survives.** 169,294 address lines across 126,664 clean
  records compile into 126,664 properties. ~42,630 address lines are discarded.
- Everything else on the address object is dropped at the same point: `components`,
  `search_keys`, `variations`, `geocode_string`, `group_index`, `group_role`, `original`.
- One transaction is *defined* as one property. There is no representation of a
  multi-parcel deal.

For RT79077 the surviving address is `Winston Churchill Power Centre`. Eglinton,
Hazelton, Plantation and Vega are gone.

### 1.2 The resolver discards candidates and reports success

`pipeline/parcel_links/RT79077...json`:

```
resolved_arn : 21050400981071000000
method       : spatial_consensus
confidence   : 0.95
pip_verified : true
signals      : 13   → 5 distinct candidate ARNs → 1 kept
```

| | ARNs |
|---|---|
| In the deal per GW | 5 |
| Resolver considered | 5 (2 correct, 3 unrelated) |
| Resolver kept | 1 |

Recall 20%. The record cannot distinguish "one parcel exists" from "we found one of five".
`21050400981087000000` is a genuine deal parcel that was seen and thrown away.

### 1.3 Clean-record is also lossy

`clean-data/rt/RT79077.json`:

- Address objects carry `geocode_string` but **no coordinates**. No `lat`, `lng`, or
  geocode result of any kind.
- `site.arn` is `""`.
- `site.pin` is scalar: `{original: "13513-0019", multiple: false}`. The source value was
  `13513-0019+`; the `+` means further PINs exist. **20,025 records (12.6%)** carry it.
- All resolution output lives outside clean-data, one file per record, one ARN each.

### 1.4 Postal is transaction-scoped, applied per address

RT's export row has a single scalar `postcode`, stamped onto every address line's
`geocode_string`. For RT79077 that is `L5M 6J3` (Winston Churchill), applied to Vega
Boulevard 4.58 km away. A/B test on all 12 variations: postal changes **nothing** —
identical coordinates, 0.0 m shift, no addr_type change — and injects a false
`Postal_Code_Lo` candidate at the wrong site on 3 of 12.

---

## 2. Decisions taken

1. **Facts, not proposals.** Membership is decided by rule and written as fact. Corrections
   happen in the UI afterward, not via a confirmation queue.
2. **Membership rule: sale-match join** on `(sale_date, sale_price, normalized buyer name)`.
3. **Fan-out is not cost-constrained.** 155,092 geocodable strings corpus-wide, 116,120
   unique (25% dedupe saving) = ~32 hours one-time at the current 1 req/sec, cached
   permanently. Build the full fan-out.

### 2.1 Join key validation (measured on 126,619 records)

| Key | Unique | In collision |
|---|---|---|
| (date, price) | 90.20% | 12,412 records |
| (date, price, buyer) | **99.45%** | 696 records |
| (date, price), $4M+ only | 97.37% | 677 of 25,696 |

Collisions concentrate at round numbers: $1,000,000 (711 records), $1,200,000 (601),
$1,100,000 (571), $1,500,000 (560). Worst single pair: 12 records on 2024-06-21 at
$3,000,000.

**Rule:** join on all three. Where buyer name cannot disambiguate (696 records, 0.55%),
write the parcels with `membership_method = 'sale_match_ambiguous'` and surface in the UI.
Do not guess, do not silently drop.

Buyer normalization: uppercase, strip non-alphanumerics, remove
`INC|LTD|LIMITED|CORP|CORPORATION|CO|HOLDINGS|ONTARIO|THE`, collapse whitespace. Match if
any normalized buyer party name intersects. Per Domain Facts, the branded identifier can
live in `party_name`, `trade_name`, `care_of` or `companies_json` — normalize across all
four, not just `party_name`.

### 2.2 Why not ownership or adjacency

The three `24902` parcels adjacent to Winston Churchill are owned by *Canadian Property
Holdings Inc.* — the same buyer family — and carry **no** 2011-06-15 sale. They are a
separate acquisition. Owner-based clustering includes them; adjacency includes them;
sale-match rejects them cleanly. Their ARNs also start `2401…` (Halton) rather than
`2105…` (Mississauga).

---

## 3. Entity model

All tables below are **derived** — rebuilt by the compiler, dropped in
`drop_derived_tables()`. None are CRM tables.

### 3.1 `addresses` — canonical address

One row per distinct normalized address. The join spine.

| column | notes |
|---|---|
| `address_key` PK | hash of normalized component tuple, **not** the display string |
| `display` | title-cased canonical form |
| `street_number`, `street_name`, `street_suffix`, `street_direction` | parsed |
| `suite_type`, `suite_number` | parsed |
| `city`, `region`, `postal`, `postal_source` | `postal_source` ∈ `rt_export_transaction`, `gw_parcel`, `geocoder`, `null` |
| `address_type` | `street_address`, `street_name_only`, `legal_description`, `lot_continuation`, `rural_route`, `unknown` |
| `geocodable` | bool |
| `is_variation_of` | FK → `addresses.address_key`, null for base addresses |

`address_key` reuses the existing normalized `search_keys` logic — 220,760 unique across
the corpus today, currently computed then discarded at compile. Do not invent a parallel
hash. Hash the components, never the display string: `2825 Eglinton Avenue West` and
`2825 Eglinton Ave W` must collide.

### 3.2 `address_observations` — what a source said, where

One row per (source record × address line). This is the provenance layer.

`id`, `address_key`, `source` (`rt`/`gw`/`osm`), `source_id`, `raw_line`, `line_position`,
`group_index`, `group_role` (`name`/`label`/`address`/`legal`), `observed_at`

Preserves the raw source line verbatim alongside the normalized key, so a normalizer change
never destroys the evidence.

### 3.3 `geocode_results` — every lookup ever made

One row per distinct query string. Cache and audit trail in one.

`geocode_string` PK, `lat`, `lng`, `score`, `addr_type`, `loc_name`, `comp_score`,
`match_addr`, `house`, `street_name`, `suf_type`, `pre_dir`, `suf_dir`, `city`, `state`,
`postal`, `attributes_json` (all 44), `candidates_json` (all returned candidates, not just
the winner), `postal_included` bool, `queried_at`

Storing all candidates matters: RT79077's Vega queries returned the correct parcel *and* a
`Postal_Code_Lo` artifact 4.5 km away. Keeping only the winner hides that class of error.

### 3.4 `parcels` — canonical parcel

`arn` PK (20-digit), `pin_primary`, `geometry_json` (polygon), `centroid_lat`,
`centroid_lng`, `area_sqm`, `municipality`, `source`, `fetched_at`

### 3.5 `parcel_identifiers` — ARN ↔ PIN, many-to-many, versioned

PIN and ARN are **different granularities**, not synonyms. RT79077: 18 PINs → 5 ARNs.

`id`, `arn`, `pin`, `relationship` (`current`, `parent`, `child`), `source`, `source_id`,
`observed_at`

GW property-history exposes parent PINs (`ps-tbl-link-ph-parents-pin-…`), giving parcel
lineage across splits and merges. Capture it.

### 3.6 `resolution_signals` — every candidate, kept or not

`id`, `source`, `source_id`, `address_key` (nullable), `signal_source`
(`geocode_primary`, `geocode_variant`, `arn_lookup`, `pin_bridge`, `coord_pip`,
`sale_match`), `candidate_arn`, `candidate_pin`, `method`, `confidence`, `details_json`,
`kept` bool, `created_at`

The resolver already produces exactly this shape — 13 signals for RT79077 — then discards
twelve. Persist them all. This is the capture-every-field rule applied to resolution:
a missing row must mean "we never looked", never "we looked and dropped it".

### 3.7 `transaction_parcels` — the membership fact table

Referenced as planned in `address_normalizer/group.py` and `web/routes/address_labels.py`;
does not exist.

`id`, `source_id`, `transaction_id`, `arn`, `pin`, `membership_method`
(`sale_match`, `sale_match_ambiguous`, `geocode_direct`, `pin_bridge`, `arn_direct`),
`confidence`, `assembly_id` (nullable FK), `evidence_json`, `created_at`

### 3.8 `assemblies` — physical site grouping

Membership ("did this parcel transfer in this deal") and assembly ("which parcels form one
centre") are **different questions with different evidence**. Membership = sale match.
Assembly = spatial contiguity + RT `address_groups`.

`assembly_id` PK, `transaction_id`, `group_index`, `name`, `parcel_count`,
`total_area_sqm`, `centroid_lat`, `centroid_lng`, `method`

RT79077 → 2 assemblies: Winston Churchill (9 PINs), Erin Mills (9 PINs), 4.58 km apart.

---

## 4. Pipeline changes

### 4.1 Resolver contract

`ResolutionResult` currently returns one `resolved_arn`. Change to:

```
ResolutionResult(
    candidates: list[Candidate],   # every ARN/PIN seen, with method + confidence
    primary: str | None,           # best single, for backward compat
    cardinality_known: bool,       # did we establish how many parcels exist?
    signals: list[Signal],         # unabridged
)
```

**Confidence must account for cardinality.** Today RT79077 reports 0.95 having found 1 of
5. A result where cardinality is unknown cannot be scored the same as one where it is
established. This is the more dangerous defect than the missing parcels — downstream
consumers currently cannot tell a complete answer from a 20% one.

Per the no-targeted-fixes policy this change belongs in `cleo/resolver/`, not in any engine.

### 4.2 Clean record additions

Additive only, nothing removed:

- `property.addresses[].resolution` — coords, addr_type, candidate ARNs/PINs per address
  and per variation
- `property.addresses[].address_key`
- `site.pin.has_more` — preserve the `+` (20,025 records currently lose it)
- `site.pins[]` — list form; keep the scalar for compatibility
- `resolution.candidates[]` — record-level candidate set
- `resolution.cardinality_known`

### 4.3 Compiler

- Stop at `addrs[0]`. Write every address to `addresses` + `address_observations`.
- Populate `geocode_results`, `parcels`, `parcel_identifiers`, `resolution_signals`.
- Run the sale-match join, write `transaction_parcels`.
- Derive `assemblies` from `address_groups` + spatial clustering.
- Keep `properties` as-is so nothing downstream breaks; it becomes a convenience view over
  the primary parcel.

### 4.4 New stage: parcel expansion

Order matters — cheapest and most certain first:

1. Direct ARN/PIN from the source record
2. Geocode fan-out across all addresses and variations
3. Coordinate PIP → parcel
4. **Sale-match join** against `gw_sales_history`
5. Spatial expansion — parcels intersecting the assembly envelope, as *candidates only*

---

## 5. The acquisition gap

The sale-match join worked on RT79077 **because the GW pages had already been pulled by
hand.** Corpus-wide, `gw_sales_history` holds 2,426 rows and `gw_assessments` 1,033 against
86,102 properties — roughly 1% coverage. For a new complex transaction the join returns
nothing.

The bottleneck is therefore not discovery logic but **acquisition**: deciding which parcels
to pull GW for without already knowing the answer. Proposed sequence, out of scope for this
document:

1. Flag complexity from RT alone — `+` on the PIN (12.6% of records), `len(address_groups)
   > 1` (0.19%), legal description part count (RT79077: 43 parts across 9 plans), building
   SF versus single-parcel plausibility. **These are different populations**; a single power
   centre with 9 PINs has exactly one address group and is invisible to the second flag.
2. Spatial expansion from the resolved seed parcel to produce a candidate list.
3. Automated GW pull for candidates.
4. Sale-match filter to decide membership.

---

## 6. Backfill

1. Create tables, leave `properties` untouched.
2. Backfill `addresses` / `address_observations` from clean-data. No API calls.
3. Backfill `geocode_results` from the existing parcel cache and
   `pipeline/geocoded/`.
4. Geocode the remaining unique strings — 116,120 total, ~32 h at 1 req/sec.
   Throttle rule stands: 3 consecutive errors or 10% error rate = hard stop, no auto-retry,
   5-minute minimum cooldown.
5. Run the sale-match join, populate `transaction_parcels`.
6. Validate against RT79077: expect 5 ARNs / 18 PINs / 2 assemblies.

---

## 7. Open questions

1. **Postal.** A/B proved it contributes nothing on RT79077 and actively misleads on the
   second site. But that test was 12 addresses in dense suburban Mississauga. Rural Ontario
   — where street matching is weak and a postal centroid may be the only hit — is untested.
   Recommend a stratified A/B (~100 records weighted rural) before changing
   `address_normalizer/run.py`. Interim option: suppress postal only when
   `len(address_groups) > 1`.
2. **The 696 ambiguous records.** Confirmed `sale_match_ambiguous` and surfaced, or held
   back entirely?
3. **`properties` semantics.** Convenience view over the primary parcel, or eventually
   retired in favour of `transaction_parcels` + `parcels`?
4. **UI surface.** Per the no-CLI rule every one of these needs a screen: assembly view,
   candidate review, ambiguous-membership queue, coverage/quality dashboard.
