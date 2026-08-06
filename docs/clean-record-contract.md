# Clean Record Contract

Ratified 2026-08-06. Applies to every source: RT, GW, and anything added later.

**A clean record says what the source said. Nothing else.**

No geocoding, no parcel resolution, no inference. Those are *determinations* and
live in sidecar files. If a field's value would change when an algorithm
changes, it does not belong in a clean record.

---

## 1. The two rules

**Rule 1 — Raw-faithful.** Every field is something the source document stated,
or a mechanical normalization of it (case, whitespace, abbreviation expansion,
range expansion). A clean record recompiled from the same raw file must be
byte-identical regardless of what the resolver, geocoder or database is doing.

**Rule 2 — Same concept, same name, same shape.** A consumer reading
`site.legal_keys` must not need to know whether the record came from RT or GW.

---

## 2. The shared shape

```
source_id          "RT79077" | "GW00001"
source             "rt" | "gw" | "osm"
source_file        the raw file this came from
compiled_at        ISO timestamp

property
  city             display-cased
  region
  postal
  postal_source    where the postal came from, see §4
  addresses[]      RT: many. GW: one, mirrored from property.display_address
    original       verbatim source line
    display        title-cased
    components     street_number, street_name, street_suffix,
                   street_direction, suite_type, suite_number
    search_keys[]  normalized join keys — the same generator for every source
    variations[]   range expansions, each with its own search_key
    geocodable     bool
    type           street_address | street_name_only | legal_description |
                   lot_continuation | rural_route | unknown

site
  pin              { original, display, api_format, multiple, has_more }
  arn              { original, display, api_format }   (RT)  | string (GW)
  legal_description        verbatim text, never reformatted
  legal_identifiers[]      structured, see cleo/legal/types.py
  legal_keys[]             flat match keys
  legal_instruments[]      "RO-492820"
  legal_parse_status       parsed | partial | unparsed
  legal_part_count         int
```

`search_keys` and `legal_keys` are the join spine. Both are produced by shared
code — `engines/rt/address_normalizer/expand.py` and `cleo/legal/` — so RT and
GW key identically for identical land. That is the whole point.

---

## 3. Legal descriptions — one contract, two dialects

`cleo/legal/` exposes `parse(text, dialect, municipality)` returning the same
`ParseResult` for every source. The dialect is **always explicit and never
guessed**, because using the wrong one does not under-parse, it mis-attributes:

```
CON 2 PT LOT 19 PLAN 363 LOT 17 RP 13R7727 PARTS 1,2 BLOCK 467

rt dialect -> 363:PT1 363:PT2 363:LOT19 363:LOT17 363:BLK467   four wrong
gw dialect -> TILLSONBURG|CONC2:LOT19  363:LOT17
              13R7727:PT1  13R7727:PT2  13R7727:BLK467          correct
```

RT is line-based: a plan named on one line owns the parts on the next.
GW is a flat string: a new designator opens a new segment and units bind only
to the segment currently open.

**Key scoping.** Plan numbers are unique province-wide and are never scoped.
Concession, township-lot and range numbering restart in every township, so
those keys carry their scope in the string itself —
`YARMOUTH|CONC4:LOT22` — rather than in a column a caller might forget to
filter on. Where GW names a township explicitly it beats the municipality.

**Evidence tiering.** Plan keys are survey-precise (`legal_plan`, confidence
0.9). Geographic keys are a rough historical grid (`legal_conc`, 0.4) and never
establish parcel membership on their own.

---

## 4. Known asymmetries, deliberate

These are real differences between the sources, not drift:

| | RT | GW |
|---|---|---|
| addresses | many per record | one |
| legal descriptions | one per record | one per assessment, rolled up into `site` |
| ARN | often absent | usually present, per assessment |
| postal | one per transaction, stamped on every address (`postal_source: rt_export_transaction`) | per property (`gw_parcel`) |
| sales history | not present | present, per parcel |

`postal_source` exists because RT's postal is transaction-scoped and applied to
addresses it may not belong to — for RT79077 the Erin Mills addresses carry the
Winston Churchill postal, 4.5 km away. The field records how much to trust it.

---

## 5. Determinations live in sidecars

| source | clean records | determinations |
|---|---|---|
| RT | `clean-data/rt/` | `engines/rt/pipeline/parcel_links/` |
| GW | `clean-data/gw/` | `clean-data/gw-parcel-links/` |

A determination sidecar holds `resolved_arn`, `method`, `parcel_file`,
confidence, and every candidate the resolver considered.

`cleo/compiler/reader.py` merges the GW sidecar back onto `record['parcel']`
when iterating, so existing consumers see exactly what they always did.

---

## 6. Adding a source

1. Parse raw → structured, verbatim.
2. Run addresses through `engines/rt/address_normalizer` — do not write another
   normalizer.
3. Add a dialect to `cleo/legal/` if the legal-description grammar differs.
   Do not reuse an existing dialect on a grammar it was not written for.
4. Emit the §2 shape.
5. Determinations to a sidecar, never into the clean record.
6. Add the source to `cleo/spine/build.py`.

---

## 7. Compliance as of 2026-08-06

| | RT | GW |
|---|---|---|
| addresses with `search_keys` | 100% | **96.5%** (was 6.6%) |
| legal descriptions parsed | 97.6% | **97.2%** (was 0%) |
| legal keys per record | 4.2 | **5.0** |
| determinations out of clean records | yes | **yes** (was no) |
| shared address normalizer | yes | **yes** (was no) |

In the spine, GW now contributes 5,113 legal links where it previously
contributed none, and **659 of its legal keys (17.6%) are already shared with
an RT record** — joins that did not exist yesterday.

Not yet unified: `site.arn` is an object in RT and a string in GW. Low priority
— both normalize to the same 20 digits through `cleo/spine/keys.parcel_key()` —
but it is a known wart, not a decision.
