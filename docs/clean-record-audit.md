# Clean Record Audit — RT vs GW

Audited 2026-08-06. **Read-only. Nothing changed.**

Question asked: *are RT and GW clean records both complete and unified, so that
Raw → Clean carries everything valuable with nothing external or determined
mixed in?*

**Verdict: RT yes. GW no — four ways.** Do not build connections on top of GW
clean records until these are settled.

---

## RT — good

| | |
|---|---|
| ARN | 99.6% of records that have one in source land it in `site.arn` |
| PIN | captured, and the `+` "more PINs exist" marker now survives (13.3%) |
| legal descriptions | 97.6% parsed into structured keys, avg 4.2 per record |
| addresses | fully decomposed: components, search_keys, range variations |
| determined data | none — decision D9 keeps resolution out of clean records |

The one known defect is `RT169181`, a 0-byte classified file from an old
crashed run. One record of 126,663.

---

## GW — four problems

### 1. Legal descriptions are unparsed, and the RT parser makes them *wrong*

1,033 of 1,034 GW records carry a legal description at
`assessments[].legal_description`. Nothing parses it.

Worse: pointing the RT parser at GW text does not merely under-perform, it
produces **incorrect keys**, because GW writes a different dialect.

```
GW text : CON 2 PT LOT 19 PLAN 363 LOT 17 RP 13R7727 PARTS 1,2 BLOCK 467
produces: 363:PT1  363:PT2  363:LOT19  363:LOT17  363:BLK467
```

Correct reading:

```
CON 2, PT LOT 19       concession 2, part lot 19
PLAN 363, LOT 17       plan 363 lot 17
RP 13R7727, PARTS 1,2  reference plan 13R-7727, parts 1 and 2
BLOCK 467              block 467
```

Four of the five keys are wrong. `363:PT1` and `363:PT2` attribute
RP 13R7727's parts to plan 363. `363:LOT19` attributes a concession lot to a
registered plan. Running the RT parser over GW would inject false matches into
the spine — **worse than leaving it unparsed**, because a wrong key silently
joins land that is not related.

Across the GW corpus the RT parser reports 30.4% parsed / 64.1% partial /
5.5% unparsed and yields 0.7 keys per record against RT's 4.2 — but the 30.4%
"parsed" figure is not a success rate, it is a mis-parse rate.

**GW dialect differences observed:**

| GW writes | RT writes |
|---|---|
| `CON 10` | `Conc 10` |
| `PT LOT 7`, `PT LT 16` | `Part Lot 7` |
| `RP 41R7145` | `Plan 41R-7145` |
| `PARTS 1 3 6 7` (space-separated) | `Parts 1, 3, 6, 7` |
| `9 TO 11` | `9-11` |
| `NP 717`, `M1420`, `RANGE 1 SLR` | — |
| `YARMOUTH CON 8`, `GRIMSBY CON 1` (township prefix) | — |
| `N/S`, `S/S` (side of street) | — |
| `PT PT 1` (part of a part) | — |

**Nothing has leaked.** The spine currently holds **0** GW legal links — the
builder never called the parser on GW. The damage is potential, not actual.

### 2. Addresses bypass the shared normalizer

**966 of 1,034 GW records have no parsed address components and no
search_keys.** GW clean records carry only `property.display_address` as a
single string.

RT decomposes every address into street number / name / suffix / direction /
suite, generates search_keys, and expands ranges into variations. GW does none
of it.

The consequence is a unification failure, not just a missing field: GW and RT
addresses are normalised by different code, so the same building can produce
two different keys. My spine builder worked around this by lowercasing the GW
display string, which happens to agree when GW already spells words out
("678 Broadway Street") and will diverge the moment abbreviations appear
("678 Broadway St").

Current overlap: **205 of 828 GW address keys (24.8%) match an RT key.** Some
of that shortfall is legitimate — GW was pulled for properties RT may not cover
— but the normalisation gap makes the number untrustworthy either way.

### 3. Determined data is sitting in clean records

RT follows decision D9: clean = pre-geocoding, pre-resolution. GW does not.

| field | records |
|---|---|
| `quality.parcel_resolved` | 1,033 |
| `property.geocode_string` | 1,031 |
| `assessments[].parcel_method` | 982 |
| `parcel.method` | 948 |
| `parcel.resolved_arn` | 945 |

`parcel.resolved_arn` is a *determination* — the output of parcel resolution —
living in what is supposed to be a raw-faithful record. `parcel_method` names
the algorithm that produced it. If resolution logic changes, these become
stale facts embedded in the clean layer with nothing marking them as derived.

(`geocode_string` is a derived *input* rather than a determination, and RT
carries it too, so it is the least objectionable of these — but it should be
consistent by decision, not by accident.)

### 4. Field naming is not unified

| concept | RT | GW |
|---|---|---|
| legal description | `site.legal_description` | `assessments[].legal_description` |
| ARN | `site.arn` (`{original, display, api_format}`) | `assessments[].arn` + `arn_api`, and `parcel.resolved_arn` |
| PIN | `site.pin` (`{…, has_more}`) | `pin` (bare string, top level) |
| address | `property.addresses[]` (structured list) | `property.display_address` (string) |
| city | `property.city` | `property.city` **and** `property.municipality` |

Every downstream consumer has to special-case the source. That is exactly the
mix-matched data problem worth preventing now rather than later.

---

## What this means for sequencing

The spine is sound for RT and thin-but-correct for GW: 1,033 GW PIN links,
1,033 GW parcel links, 1,026 GW address links, **0** GW legal links. Nothing
false has been recorded.

But GW is 1,034 records against 86,102 properties today. When Phase B raises
that number, every one of these four problems multiplies. **Fixing them at 1k
records is cheap; fixing them at 80k is a reprocess.**

Recommended order:

1. **GW legal parser** — shared module with an RT dialect and a GW dialect, one
   output contract. Highest risk if skipped, because wrong keys are worse than
   no keys.
2. **Route GW addresses through the shared normalizer** — the same
   components/search_keys/variations RT gets. This is what makes the two
   sources actually joinable.
3. **Move determination out of GW clean records** — either strip
   `parcel.resolved_arn` and friends to a sidecar like RT's `parcel_links/`, or
   consciously ratify that GW clean records include resolution and document
   why.
4. **Agree a unified field contract** — one name and shape per concept across
   RT, GW and any future source.

None of this is started. All four touch the pipeline and need a decision.
