# Spine — Phase A Implementation Spec

**The spine is a precondition for enrichment, not a product of it.**

Status: **spec, awaiting go.** Creates new derived tables. Does not modify existing
tables, the resolver, or any engine stage.

Scope: build the identity and link tables from data already sitting on disk.
**Zero API calls.** Enrichment (Phase B) and adjudication (Phase C) are out of scope.

---

## 1. Why this order

Enrichment results currently have nowhere to land. `parcel_links` computes 13 signals
for RT79077, keeps 1, discards 12 — not because the signals are bad, but because the
output contract is one ARN. Geocoding 116,120 strings before the spine exists reproduces
that failure at scale.

The governing rule, from the link-record model:

> Geocoders never create an identity — they only ever write a link row.
> An identity is minted only when a candidate is PIP-confirmed.

A geocoder cannot write a link row into a table that does not exist.

### 1.1 The enrichment is already on disk

This is the part that makes Phase A cheap. Measured 2026-08-05:

| `clean-data/` | files | contains |
|---|---|---|
| `rt/` | 126,664 | RT clean records |
| `parcels/` | 125,643 | **ARN → polygon geometry + centroid + attributes** |
| `geocodes/` | 116,092 | **query → lat/lng, score, addr_type, loc_name, 44 attrs** |
| `osm/` | 50,779 | branded POIs with coords |
| `reverse_geocode/` | 34,070 | lat/lng → parsed address |
| `gw/` | 1,034 | parcel/owner/sales-history records |

116,092 cached geocodes against 116,120 unique geocode strings corpus-wide. The
geocoding is effectively **done**. It has simply never been loaded into anything
queryable. Phase A attaches it.

### 1.2 What already exists in the DB

The party half of the graph is built and correct — do not rebuild it:

| table | rows |
|---|---|
| `entities` | 156,899 |
| `entity_appearances` | 319,459 |
| `id_mappings` | 466,317 |

`entity_appearances` already carries `side` + `role` — the exact shape proposed below,
shipped for one identity type. Phase A adds the *location* half using the same pattern,
and the two halves meet at `source_id`.

### 1.3 Measured yield (clean-data, no API calls)

| identity | distinct |
|---|---|
| `identity_legal` | 385,445 |
| `identity_address` | 194,085 |
| `identity_pin` | 75,437 |
| `identity_arn` | 63,761 |

| link role | rows |
|---|---|
| `legal_part` | 526,897 |
| `property_address` | 169,294 |
| `mailing_address_buyer` | 119,037 |
| `mailing_address_seller` | 88,084 |
| `site_pin` | 87,009 |
| `site_arn` | 78,619 |
| `address_variant` | 34,501 |
| **total** | **1,103,441** |

`identity_legal` is now the largest identity type in the system — larger than address,
PIN and ARN combined. It did not exist before 2026-08-05.

**Traversal already works.** RT79077 via shared legal keys, no geocoding:

```
RT24486    4 shared keys   2002-03-01   $13,225,000   2933 Eglinton Avenue West
RT13896    4 shared keys   1999-03-08   $5,060,506    Winston Churchill Boulevard
RT186374   1 shared key    2024-08-01   $8,150,000    2955 Hazelton Place
```

The 1999 assembly, the 2002 sale, the 2011 package, the 2024 carve-out. Corpus-wide,
**66.7% of records (84,509) gain at least one neighbour** this way.

---

## 2. Tables

All **derived** — rebuilt by the spine builder, dropped in `drop_derived_tables()`.
No CRM table is touched. See CLAUDE.md → "Derived vs CRM Tables".

### 2.1 `identity_address`

```sql
CREATE TABLE identity_address (
  address_key   TEXT PRIMARY KEY,   -- "MISSISSAUGA|2825 eglinton avenue west"
  city          TEXT NOT NULL,
  normalized    TEXT NOT NULL,      -- the search_key half, without the city
  display       TEXT,
  street_number TEXT, street_name TEXT, street_suffix TEXT, street_direction TEXT,
  suite_type    TEXT, suite_number TEXT,
  region        TEXT, postal TEXT,
  postal_source TEXT,               -- rt_export_transaction | gw_parcel | geocoder | NULL
  address_type  TEXT,               -- street_address | street_name_only | rural_route
  geocodable    INTEGER,
  is_variation_of TEXT REFERENCES identity_address(address_key),
  n_links       INTEGER
);
```

Reuses the existing `search_keys` normalization. Do **not** invent a parallel hash —
`2825 Eglinton Avenue West` and `2825 Eglinton Ave W` must still collide.

#### 2.1.1 The key is city-scoped and junk is rejected (Option C)

Until now the address string has never been used to match anything. Properties are
keyed by ARN; `display_address` is presentation text; `search_keys` were computed at
normalize and dropped at compile. There are zero uses of `search_key` in the DB
compiler. **Phase A is the first time an address becomes a key**, which is why this
surfaces now — the flaw is old, but nothing depended on it.

Measured over 113,090 address folders built from `search_keys[0]` as it stands, using
resolved ARN as ground truth for "is this the same land":

| option | folders | folders mixing 2+ parcels | worst folder | transactions affected |
|---|---|---|---|---|
| A. address only (today) | 113,090 | 2,757 (2.44%) | 194 parcels | 22,845 |
| B. city + address | 124,319 | 2,453 (1.97%) | 26 parcels | 9,831 |
| **C. city + address, junk rejected** | **110,267** | **1,857 (1.68%)** | **24 parcels** | **5,864** |

Worst offenders under A are not addresses at all:

```
"1"               194 different parcels across 38 cities
"2"               163 parcels, 33 cities
"0"               149 parcels, 29 cities
"various suites"  116 parcels, 45 cities
"conc 1"          114 parcels, 175 cities
```

**Decision: Option C.**

1. **City is baked into the key**, not stored beside it — same rule as concession keys
   (§2.4.1). A key that is only safe when the caller remembers a `WHERE` clause will
   eventually be joined without it. Format: `CITY|normalized`, city uppercased.
   Cross-city mixing goes from 3,716 folders to 0.

2. **Junk lines do not mint an identity.** A line qualifies only if:
   - `address_type` is not `legal_description` or `lot_continuation`, and
   - the parsed `street_name` is non-empty and contains at least one letter.

   This drops 22,905 of 169,294 address lines from identity creation. They are **not
   deleted** — they still produce a `links` row against the transaction with
   `evidence_json` carrying the raw line. They simply cannot become a folder other
   records get filed into. Legal-typed lines already become `identity_legal` entries,
   so nothing is lost.

**Residual: 1,857 folders still mix parcels, and this is mostly correct.** Same address,
same city, genuinely spanning more than one parcel — 2825 Eglinton Ave W really does
cover several parcels at Winston Churchill. Do not chase this number to zero; a single
address covering multiple parcels is the normal case for a power centre, and
`transaction_parcels` (Phase C) is where that gets represented properly.

### 2.2 `identity_pin`

```sql
CREATE TABLE identity_pin (
  pin       TEXT PRIMARY KEY,   -- 9 digits, no dash
  display   TEXT,               -- 13513-0019
  n_links   INTEGER
);
```

### 2.3 `identity_parcel`

```sql
CREATE TABLE identity_parcel (
  arn           TEXT PRIMARY KEY,   -- 20 digits
  geometry_json TEXT,               -- polygon, from clean-data/parcels/
  centroid_lat  REAL, centroid_lng REAL,
  area_sqm      REAL,
  municipality  TEXT,
  attributes_json TEXT,
  source        TEXT, fetched_at TEXT,
  n_links       INTEGER
);
```

**The only identity holding geometry.** That makes it the arbiter — and the reason
18.3% of records that never reach one still need the other three identity types.

### 2.4 `identity_legal`

```sql
CREATE TABLE identity_legal (
  legal_key   TEXT PRIMARY KEY,   -- 43R-23352:PT18  |  MISSISSAUGA|CONC1:LOT101
  key_class   TEXT NOT NULL,      -- plan | concession   (drives confidence, see 2.4.2)
  plan        TEXT, plan_type TEXT,
  concession  TEXT,
  unit_type   TEXT,               -- PT | LOT | BLK | U
  unit_number TEXT,
  municipality TEXT,              -- populated for concession keys
  needs_township INTEGER DEFAULT 0,
  n_links     INTEGER
);
```

#### 2.4.1 Municipality is baked into concession keys, not stored beside them

Plan numbers (`43R-23352`) are globally unique in Ontario and need no scoping.
Concession numbering **restarts in every geographic township**.

Measured effect of scoping by municipality:

| | keys | avg records/key | worst |
|---|---|---|---|
| unscoped | 16,317 | 4.14 | 214 |
| **city-scoped** | 39,865 | **1.70** | **51** |

**Decision: bake the municipality into the key string** — `MISSISSAUGA|CONC1:LOT101` —
rather than keeping it in a column that every join has to remember to filter on. A key
that is only safe when the caller adds a `WHERE` clause will eventually be joined
without it. Self-contained keys cannot be misused.

Plan keys stay unscoped. Only concession keys are prefixed.

#### 2.4.2 Concession keys are a weaker evidence class

Even scoped, concession keys average 1.70 records against 1.34 for plan keys, and 69
keys still touch more than 20 records. The cause is amalgamation: modern Kingston
absorbed several former townships, so `KINGSTON:CONC2:LOT9` still spans 32 records.
Concession + lot is a rough historical grid; plan + part is survey-precise.

Therefore:

- `key_class='plan'` → link `method='legal_plan'`, high confidence
- `key_class='concession'` → link `method='legal_conc'`, low confidence
- **A concession key never establishes parcel membership on its own.** It requires
  corroboration from a plan key, PIN, ARN, or geometry.

This keeps all 16,317 rural keys as leads without letting them assert facts they cannot
support. Dropping them instead would cost most rural coverage — and rural land is
exactly where addresses are weakest and the legal description is the only identifier.

The 69 residual amalgamated-city keys are flagged `needs_township=1` and left alone. A
proper fix needs a geographic-township lookup table; that is deferred, not forgotten.

### 2.5 `links` — the spine

```sql
CREATE TABLE links (
  id            INTEGER PRIMARY KEY,
  source_type   TEXT NOT NULL,      -- rt | gw | osm
  source_id     TEXT NOT NULL,      -- RT79077, GW01022, OSM_48773
  identity_type TEXT NOT NULL,      -- address | pin | parcel | legal
  identity_key  TEXT NOT NULL,
  role          TEXT NOT NULL,      -- see 2.5.1
  method        TEXT NOT NULL,      -- rt_raw | gw_raw | osm | consensus | variant | pip | ...
  confidence    REAL,
  evidence_json TEXT,
  created_at    TEXT
);
CREATE INDEX idx_links_source   ON links(source_type, source_id);
CREATE INDEX idx_links_identity ON links(identity_type, identity_key);
CREATE INDEX idx_links_role     ON links(role);
```

One row per assertion. A source record never points at another source record — it only
emits assertions. Every relationship is discovered, never stated.

#### 2.5.1 Role vocabulary

```
property_address      address named on the transaction
address_variant       range expansion of a property address
site_pin              PIN stated on the record
site_arn              ARN stated on the record
resolved_parcel       parcel the resolver settled on
candidate_parcel      parcel considered and not chosen   <- currently discarded
legal_part            plan + part/lot/block from the legal description
mailing_address_side  buyer/seller mailing address       <- see 2.5.2
poi_located_at        OSM POI position
```

#### 2.5.2 Mailing addresses: role carries forward a separation that already exists

**These are already labelled today and that must not regress.** `property.addresses`
(the land) and `buyer.address` / `seller.address` (where mail goes) are separate fields
in the clean record, and `transaction_mailing_addresses` is its own table — 207,121 rows
with a `side` column. That structural separation is what lets the UI show an HQ pin and
link out to Google Maps.

The risk is created *by this phase*. The spine deliberately merges both kinds into one
`identity_address` table, because discovering that a buyer's head office is also
somebody else's property is real signal. But merging dissolves the protection that
separate tables were providing:

| mailing address | transactions using it |
|---|---|
| 330 University Avenue | 525 |
| 161 Bay Street | 489 |
| 1700 Langstaff Road | 474 |
| 40 King Street West | 429 |

278 addresses are shared by 50+ transactions — downtown towers full of registered
offices. And **20,733 addresses are both a mailing address on one transaction and the
property that sold on another**. The string alone cannot tell you which it is.

So `role` is not new labelling. It is the existing labelling, re-expressed on the link
so it survives the merge. `mailing_address_*` links are stored and queryable — they are
how you find that three companies share a head office — but:

**`mailing_address_*` roles are excluded from parcel traversal.** This stops "mails from
here" collapsing into "sold this". It is the single most important correctness rule in
the schema, and it must be enforced in the traversal helper, not left to each caller.

Side-level, not party-level: RT gives one address block per side, so when a side has
several entities the source genuinely does not say which one sits there — 14,315
side-blocks (6.9%) have 2+ org parties. RT79077's buy side lists 175 Bloor St E for all
three Canadian Property Holdings entities; correct here, but luck rather than evidence.
`evidence_json` carries a nullable party ref, filled only when the side has exactly one
org (192,805 blocks, 93.1%).

---

## 3. Build order

Each step is idempotent and independently re-runnable.

1. **Create tables** — no writes to existing tables.
2. **`identity_address`** from `clean-data/rt/` `search_keys` + variations + mailing
   addresses, and `clean-data/osm/` addresses.
3. **`identity_pin`** from RT `site.pin` and GW `pin`.
4. **`identity_legal`** from RT `site.legal_keys` + per-address `legal_keys`, carrying
   municipality from the record's city.
5. **`identity_parcel`** by loading all 125,643 files in `clean-data/parcels/` —
   geometry, centroid, attributes. No API.
6. **`links`** — walk every clean record and emit one row per assertion, per §2.5.1.
7. **Attach cached geocodes** — for every `identity_address` with a geocode string,
   look up `clean-data/geocodes/`; on a hit write a `links` row
   (`identity_type='parcel'`, `method='geocode_cached'`) when the result carries an ARN,
   else record the coordinate on the address identity. **Never mint `identity_parcel`
   from a geocode alone** — only PIP confirmation mints a parcel.
8. **Backfill `candidate_parcel`** from the `signals[]` already sitting in
   `pipeline/parcel_links/`. RT79077 alone recovers 4 discarded candidates.
9. **Counts + verification** (§4).

---

## 4. Verification gates

Ship nothing until all pass.

**RT79077 acceptance:**
- 12 `property_address` + `address_variant` links
- 43 `legal_part` links across 9 plans
- 1 `site_pin` link, `has_more = True`
- ≥ 2 `resolved_parcel` / `candidate_parcel` links (today's resolver keeps 1 of 5)
- traversal by legal key returns RT24486, RT13896, RT186374

**Corpus:**
- `links` total ≥ 1,103,441
- `identity_legal` ≈ 385,445, `identity_address` ≈ 194,085, `identity_pin` ≈ 75,437
- `identity_parcel` ≈ 125,643 (all cached polygons loaded)
- no `links` row references a missing identity key
- no `CONC*` legal identity lacks a municipality
- `mailing_address_*` never appears in a parcel traversal path

**Regression:**
- `entities`, `entity_appearances`, `id_mappings` row counts unchanged
- every CRM table untouched
- full test suite no worse than baseline (62 failures, 11 errors as of 2026-08-05)

---

## 5. Out of scope

- **Phase B — enrichment.** Geocoding uncached strings, spatial expansion, GW
  acquisition. The remaining ~28 unique geocode strings are trivial; the real Phase B
  work is GW coverage (1,034 records against 86,102 properties).
- **Phase C — adjudication.** Sale-match join `(date, price, buyer)` at 99.45%
  uniqueness, assembly grouping, `transaction_parcels`. Specified in
  `docs/parcel-coverage-design.md`.
- **Resolver contract change.** Returning candidate lists and cardinality-aware
  confidence. Phase A works around it by reading `signals[]` directly.
- **UI.** Per the no-CLI rule every one of these needs a screen eventually.

---

## 6. Known issues carried in

- `RT169181` has a 0-byte classified file, truncated by an earlier run. 1 record of
  126,663 fails to compile. Pre-existing.
- 62 test failures / 11 errors at baseline, concentrated in `test_discovery_v2_*` and
  `test_consolidation_infrastructure`. Unrelated to this work but they are red.
- 2.8% of legal descriptions still unparsed — named historical tracts
  ("German Co Tract", "Front Con Raleigh") with no numeric concession.
- Line-break name fragments: 282 across 269 transactions, concentrated in SPV portfolio
  buyers (Centurion 45, Dream Summit 23, Mizrahi 9). A party half issue, not Phase A,
  but it will distort any owner-side rollup built on top of the spine.
