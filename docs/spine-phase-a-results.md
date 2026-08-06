# Spine Phase A — Results

Built 2026-08-05. All 12 Phase A tasks complete. Zero API calls.
Spec: `docs/spine-phase-a.md`.

---

## What got built

| table | rows |
|---|---|
| `links` | 1,224,300 |
| `identity_legal` | 408,016 |
| `identity_address` | 202,372 |
| `identity_parcel` | 139,732 |
| `identity_pin` | 76,110 |
| `link_rejects` | 30,030 |

Build time **45 seconds** over 126,663 RT records, 125,643 cached parcel
polygons, 50,778 OSM POIs, 1,033 GW records and the resolver's `parcel_links`.

Rebuild any time with `python -m cleo.spine.build`.

### Links by role

```
legal_part              519,361
property_address        146,389
mailing_address_buyer   115,448
resolved_parcel         103,444
site_pin                 87,009
mailing_address_seller    84,550
site_arn                 78,619
poi_located_at           39,690
candidate_parcel         24,574
address_variant          23,162
gw_pin                    1,028
gw_address                1,026
```

### Links by method

```
rt_raw              512,015     stated verbatim on the record
legal_plan          451,789     plan + part, survey-precise
resolver            103,444     resolver's chosen parcel
legal_conc           67,572     concession + lot, weak evidence
osm                  39,690
resolver_candidate   24,574     seen and previously discarded
variant              23,162
gw_raw                2,054
```

---

## What was recovered that used to be thrown away

- **24,574 candidate parcels** the resolver considered and discarded because
  its output contract is one ARN. RT79077 alone recovers 4.
- **106,067 cached geocodes** attached to address identities. They had been
  sitting in `clean-data/geocodes/` and were never loaded anywhere queryable.
- **125,642 parcel polygons** loaded as `identity_parcel`.
- **30,030 rejected lines** recorded in `link_rejects` rather than silently
  dropped, so a missing identity always means "we never looked".

---

## RT79077 acceptance — all gates pass

```
legal_part               43     across 9 distinct plans
property_address          6
address_variant           8
site_pin                  1     has_more = True
resolved_parcel           1
candidate_parcel          4     previously discarded
mailing_address_buyer     1     TORONTO|175 bloor street east
mailing_address_seller    1     VAUGHAN|7501 keele street
```

Traversal by shared legal key, **no geocoding involved**:

| record | shared keys | date | price | address |
|---|---|---|---|---|
| RT13896 | 4 | 1999-03-08 | $5,060,506 | Winston Churchill Boulevard |
| RT24486 | 4 | 2002-03-01 | $13,225,000 | 2933 Eglinton Avenue West |
| RT186374 | 1 | 2024-08-01 | $8,150,000 | 2955 Hazelton Place |

The 1999 assembly, the 2002 sale, the 2011 package and the 2024 carve-out —
the same land across four decades, from legal descriptions that were an
unparsed text blob this morning.

---

## Correctness rules enforced in code

1. **`mailing_address_*` is never a path to a parcel.** Enforced centrally in
   `cleo/spine/traverse.py`, not left to callers. 20,733 addresses are both a
   mailing address and a property address, so the string cannot distinguish
   them — only `role` can.
2. **A geocode never mints a parcel.** Cached geocode results carry no ARN
   field at all. Only PIP-confirmed geometry from the parcel cache sets
   `has_geometry`. Verified by a gate.
3. **Scope is baked into keys, never stored beside them.** Addresses
   (`MISSISSAUGA|2825 eglinton avenue west`) and concession keys
   (`MISSISSAUGA|CONC1:LOT101`) are city-scoped. ARNs, PINs and plan numbers
   are province-unique and stay unscoped.
4. **Concession keys are weak evidence** (`legal_conc`, confidence 0.4 against
   `legal_plan` 0.9) and never establish parcel membership alone.
5. **Junk does not mint an identity.** Same rule for property and mailing
   addresses — a line needs a street name containing a letter.

---

## Verification

21 gates in `tests/test_spine_build.py`, all passing, including:

- no link references a missing identity (zero orphans across all four types)
- every concession key is city-scoped; no plan key is
- every address key is city-scoped; no numeric-only identities
- geometry only ever comes from the parcel cache
- a shared HQ never joins unrelated deals
- `entities` 156,899 / `entity_appearances` 319,459 / `properties` 86,102 /
  `transaction_mailing_addresses` 207,121 — all unchanged

Full suite: 619 → 675 passing. 62 failures and 11 errors, **unchanged from
baseline** (pre-existing, concentrated in `test_discovery_v2_*` and
`test_consolidation_infrastructure`).

The UI mailing path is untouched — no file under `cleo/web/routes/` or
`frontend/` was modified in any of these commits.

---

## Known gaps and honest caveats

- **79,209 address identities have no coordinates.** The geocode cache holds
  116,092 entries against 202,372 address identities; the shortfall is mostly
  mailing addresses and range variants that were never geocoded. Not a bug —
  it is the Phase B backlog, and now it is *visible* rather than invisible.
- **14,090 parcels have no geometry** (139,732 total, 125,642 with polygons).
  These are ARNs stated on records or proposed by the resolver that were never
  fetched from AgMaps.
- **1,857 address folders still hold more than one parcel.** Mostly correct —
  one address genuinely covering several parcels is normal for a power centre.
  Not worth chasing to zero; `transaction_parcels` (Phase C) is where that gets
  represented properly.
- **`RT169181`** has a 0-byte classified file from an earlier truncated run.
  1 record of 126,663 fails to compile. Pre-existing.
- **62 pre-existing test failures** were red before this work and are still red.
  Worth understanding before more lands on top of them.
- **GW coverage is still ~1%** — 1,033 records against 86,102 properties. The
  sale-match join that found RT79077's parcels only works where GW data has
  been pulled. That is the real Phase B bottleneck, and no amount of spine
  work fixes it.

---

## Next

Phase B (enrichment) and Phase C (adjudication) are specified in
`docs/parcel-coverage-design.md`. The sale-match join
`(sale_date, sale_price, buyer)` tested at **99.45% uniqueness** and is ready
to build on top of the spine — but it needs GW coverage to be worth running at
scale.

The immediately useful next step is smaller: **nothing in the UI can see any of
this yet.** 1.2M links, 24,574 recovered candidate parcels and four decades of
RT79077's history are queryable from Python and invisible in the app.
