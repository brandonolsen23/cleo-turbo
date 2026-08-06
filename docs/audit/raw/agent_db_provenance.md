I have everything I need. Here is the full audit.

---

# JOB 1 — THE ENRICHMENT LAYER

## 1.1 Directory / artifact map (verified on disk)

| Artifact directory | Files (actual count) | Written by | File shape / key |
|---|---|---|---|
| `clean-data/parcels/` | 125,674 | `cleo/resolver/cache.py:47` `cache_write` | `{ARN20}.json` → `{arn, geometry(GeoJSON Polygon), centroid[lat,lng], attributes, containment?}` |
| `clean-data/geocodes/` | 116,145 | `cleo/resolver/geocode_cache.py:58` `cache_write` | `{sha1(canonical_key)}.json` → `{query, key, result}`; `result:null` = cached miss |
| `clean-data/reverse_geocode/` | 34,070 | `scripts/backfill_poi_reverse_geocode.py` | `{lat:.6f},{lng:.6f}.json` → `{result:{match_addr,street,city,state,postal,loc_name,...}}` |
| `engines/rt/pipeline/parcel_links/` | 126,700 | `engines/rt/parcel_resolver/resolve_v2.py:334` via `adapter.result_to_parcel_link` | `{RT_ID}__{region}__{type}__p###__pos###.json` |
| `engines/rt/pipeline/geocoded/` | 43,708 | `engines/rt/parcel_resolver/geocode.py` (legacy Mapbox) | same filename convention → `{result:{lat,lng,relevance,place_name}}` |
| `determination/rt/` | 126,700 | `engines/rt/determine.py:186` `safe_write_json` | `{RT_ID}.json` → `{source_id, source, determined_at, provenance, parcel{…,signals[]}, geocoded_coords}` |
| `engines/gw/pipeline/parcel_links/` | 982 | `engines/gw/resolve_parcels.py:157` and `engines/gw/watcher.py:179` | `{GW_ID}.json` → `{gw_id, pin, resolutions[{arn,method,parcel_file}]}` |
| `clean-data/gw-parcel-links/` | 1,035 | `engines/gw/compile.py:371-386` (`DETERMINATION_DIR`) | `{GW_ID}.json` → `{source_id, resolved_arn, method, parcel_file, per_assessment[]}` |
| `clean-data/osm/` | 50,779 | `engines/osm/process.py` (create), then **mutated in place** by `resolve_pois_v2.py:193/232/244`, `resolve_pip.py`, `adapter.apply_result_to_poi` | `{OSM_ID}.json` — resolution fields written back into the source record |
| `engines/rt/pipeline/geocode_queue.json` | 1 | `parcel_resolver/geocode.py:35` | preflight queue |
| `engines/rt/.agmaps_token` | 1 | `parcel_resolver/token.py:122` `save_token` | bare token string |

**Note: two GW determination sidecars exist and disagree in shape.** `engines/gw/pipeline/parcel_links/` (982 files, per-ARN `resolutions[]`) is written by the resolver; `clean-data/gw-parcel-links/` (1,035 files, `resolved_arn` + `per_assessment[]`) is written by `engines/gw/compile.py`. Only the second is read (`cleo/compiler/reader.py:87`).

---

## 1.2 `cleo/resolver/` — the unified chain

### `chain.py` — `resolve(input, ctx)`

| Step | INPUT field (exact path) | External call | OUTPUT | Stored where |
|---|---|---|---|---|
| 1. PIN bridge (`chain.py:108-117`) | `ResolutionInput.pin` ← RT `site.pin.api_format` (via `adapter.py:58`) / GW `pin` | **none** — local dict from `clean-data/gw/*.json → assessments[].arn_api` (`pin_bridge.py:17-48`) | `Signal(source="pin_bridge", confidence=0.4)`; mutates `input.arn` in place | `parcel_links[].signals[]` |
| 2a. ARN cache (`chain.py:124-132`) | `input.arn` ← `site.arn.api_format` | **none** — `clean-data/parcels/{arn}.json` | `Signal("arn_cache", 0.5)` + `arn_parcel` dict | signals |
| 2b. ARN API (`chain.py:133-146`) | same | `AgMapsClient.query_by_arn` → `ws.lioservices.lrc.gov.on.ca/arcgis4/.../Assessment_Parcel_Map/MapServer/0/query?where=ASSESSMENT_ROLL_NUMBER='…'` | parcel dict | **`cache_write(arn, parcel)` → `clean-data/parcels/{arn}.json`** (`chain.py:138`) + signal |
| 3a. Geocode (`chain.py:170-178`, `252-292`) | `property.addresses[i].geocode_string` and `property.addresses[i].variations[j].geocode_string` (`adapter.py:66,86`) | `OntarioGeocoderClient.geocode` → Playwright→`lioapplications…/proxy.ashx?…/Ontario_Address_Locator/GeocodeServer/findAddressCandidates` | 44-attribute `GeocodeResult` | **`geocode_cache.cache_write(address, result)` → `clean-data/geocodes/{sha1}.json`** (`chain.py:263`) |
| 3b. Geocode→PIP (`chain.py:185-198`) | geocoded `lat/lng` | `AgMapsClient.query_by_point(lat,lng)` (envelope + local ray-cast) | `geo_arn` + `containment` | `cache_write(geo_arn, parcel)` → `clean-data/parcels/` (`chain.py:191`) |
| 4. Coords PIP (`chain.py:221-241`) | `input.coords` ← OSM `coords.lat/lng` (`engines/osm/adapter.py:49-52`) | `AgMapsClient.query_by_point` | `Signal("coords_pip", 0.90 osm / 0.80 other)` | `clean-data/parcels/` + signals |
| 5. Decide (`chain.py:295-427`) | all signals | none | `resolved_arn, method, confidence, reason` | see below |
| 6. PIP verify (`chain.py:429-454`) | best coords + `resolved_arn` | none — local ray-cast on `clean-data/parcels/{arn}.json` (`pip.py:192-211`) | `pip_verified: bool`, `+0.05` confidence | signals + `pip_verified` |

**Final output object** (`types.py:246-266`) → `RT`: `engines/rt/pipeline/parcel_links/*.json`; `OSM`: written back into `clean-data/osm/{id}.json` as `arn`, `parcel_status`, `parcel_method`, `geocode`, `resolution_confidence`, `pip_verified` (`engines/osm/adapter.py:90-121`).

### `cache.py`, `pip.py`, `pin_bridge.py`, `geocode_cache.py`, `types.py`

| File | Consumes | Calls | Produces | Stores |
|---|---|---|---|---|
| `cache.py:15-18` | ARN string | none | parcel dict | `clean-data/parcels/{ARN}.json`, atomic `.tmp`+`os.replace` (`cache.py:47-54`) |
| `pip.py` | `lat,lng` + `clean-data/parcels/*` | **zero API** | bool / ARN | nothing — pure compute. `ParcelGrid.load()` (`pip.py:94-148`) reads *every* file in `CACHE_DIR` (125K) into a 0.01° grid |
| `pin_bridge.py:17-48` | `clean-data/gw/*.json` → `pin`, `assessments[].arn_api` | **zero API** | `{pin: arn}` in-memory | nothing (rebuilt per run) |
| `geocode_cache.py` | geocode query string | none | cached result | `clean-data/geocodes/{sha1(canonical_key)}.json` |
| `types.py` | — | — | contract + `BASE_CONFIDENCE` table (`types.py:209-224`) | — |
| `osm_geocode.py` | address string | Nominatim `nominatim.openstreetmap.org/search` | dict | **in-memory only; never wired into `chain.py`.** Sole consumer is `scripts/audit_address_health.py:52` |
| `verify.py` | resolver method + geocode fields | none | `field_match`, `parcel_tier` | `parcel_links.field_match/parcel_tier` |
| `address_canonical.py` | — | — | canonical address key | used by `cleo/atoms/fingerprint.py` |

**Bug — `pip.py:192-211`.** Docstring says *"If that fails, falls back to the grid index to see if the point is inside a different parcel."* The code does not:
```python
    parcel = cache_read_safe(expected_arn)
    if parcel and pip_test_parcel(lat, lng, parcel):
        return True
    return False
```
`find_correct_parcel()` (`pip.py:214`) exists for that job and is never called from `chain.py`.

**Double cache with divergent keys.** `chain.py:259` checks `geocode_cache` with the full string *including* `", Canada"`; `ontario_geocoder.geocode()` then strips `", Canada"` at `ontario_geocoder.py:290` and keys its own in-memory `self._cache` on the stripped uppercase form. Two caches, two keys, same address.

---

## 1.3 `engines/rt/parcel_resolver/`

| File | INPUT | External call | OUTPUT | Stored |
|---|---|---|---|---|
| `ontario_geocoder.py:526-608` | address string | Ontario Address Locator `findAddressCandidates?SingleLine=…&outFields=*&maxLocations=3&outSR=4326` through the AgMaps proxy, driven by a headless Playwright page | dict of 20 named fields + `all_candidates[]` | returned to `chain.py`, persisted to `clean-data/geocodes/` |
| `ontario_geocoder.py:388-464` | `lat,lng` | `reverseGeocode?location=…` | `{match_addr,street,city,state,postal,loc_name,addr_type,score}` | `clean-data/reverse_geocode/` (by `scripts/backfill_poi_reverse_geocode.py`) |
| `ontario_geocoder.py:202-272` | — | reloads AgMaps in a new tab, sniffs `token=` off network traffic | token string | `engines/rt/.agmaps_token` via `token.save_token` |
| `agmaps.py:134-147` | 20-digit ARN | `MapServer/0/query?where=ASSESSMENT_ROLL_NUMBER='{arn}'` | parcel dict | caller writes to `clean-data/parcels/` |
| `agmaps.py:149-206` | `lat,lng` | same endpoint, `esriGeometryEnvelope` ±0.0002° | parcel dict **+ `containment`** | `clean-data/parcels/` |
| `token.py:38-105` | — | Playwright → AgMaps viewer; validates via `MapServer/0?f=json&token=` | token | `engines/rt/.agmaps_token` (`token.py:34`) |
| `cache.py` | — | — | — | pure re-export shim of `cleo/resolver/cache.py` (`parcel_resolver/cache.py:18-24`) |
| `adapter.py:105-172` | `ResolutionResult` | none | flat parcel_link dict incl. `containment`, `geocode_addr_type`, `geocode_score`, `loc_name`, `field_match`, `parcel_tier` | `engines/rt/pipeline/parcel_links/` |
| `resolve_v2.py:334` | `pipeline/addresses/*.json` | orchestrates all of the above | parcel_link | `engines/rt/pipeline/parcel_links/{same filename}` |
| `geocode.py` | `pipeline/addresses/` | **Mapbox** `api.mapbox.com/geocoding/v5/mapbox.places` | `{lat,lng,relevance,place_name}` | `engines/rt/pipeline/geocoded/` — legacy; only read now as a fallback at `determine.py:86-89` |

---

## 1.4 `engines/osm/`

| File | INPUT | External call | OUTPUT | Stored |
|---|---|---|---|---|
| `fetch.py` | Overpass QL (`node/way["brand"]` in Ontario) | `overpass-api.de` / `overpass.kumi.systems` / `maps.mail.ru` | raw JSON | `raw-data/osm/branded_pois.json`, `building_lookups.json` |
| `process.py` | raw JSON + `engines/osm/brands.csv` + `brand_aliases.json` | none | POI record with `brand`, `tracked_brand`, `category`, `building.polygon`, `building.approx_sqft` | `clean-data/osm/{OSM_ID}.json` |
| `import_pois.py` | V3 `osm_pois/v002/` | none | copies | `clean-data/osm/` |
| `resolve_pois_v2.py:182-244` | `coords.lat/lng`; fallback `address.housenumber/street/city` → `_build_geocode_string` (`:43-63`) | `AgMapsClient.query_by_point`, then `OntarioGeocoderClient.geocode` | `arn`, `parcel_status`, `parcel_method` (`spatial_osm` / `geocode_ontario`), `geocode{}` | **in-place** into `clean-data/osm/{id}.json`; new parcels into `clean-data/parcels/` |
| `adapter.py:32-121` | same fields | via `cleo.resolver.resolve` | adds `resolution_confidence`, `pip_verified` | in-place |
| `resolve_pip.py` / `resolve_local.py` | `coords` + `clean-data/parcels/` | **zero API** (`ParcelGrid`) | `arn` | in-place |
| `resolve_parcels.py` | coords | AgMaps | arn | in-place (superseded by v2) |

**DB landing point:** `cleo/compiler/writer.py:1088` reads `clean-data/osm/*.json` and writes `pois`; `writer.py:1042` mints a `properties` row for any POI-only ARN with hardcoded `primary_property_type='retail', asset_class='retail'`.

---

## 1.5 `determination/rt/` — the split layer

`engines/rt/determine.py:93-104` composes one record per RT id from `pipeline/parcel_links/` (chosen by `score_record` from `engines/rt/compile.py`, `determine.py:181-183`) and `pipeline/geocoded/`. It **preserves `signals[]`, which `engines/rt/compile.py` drops** (`determine.py:70-72`).

`cleo/compiler/writer.py:63-71` reads it and treats it as authoritative:
```python
        _det = _read_determination(source_id)
        if _det is not None:
            parcel_info = _det.get('parcel')
            geocoded_coords = _det.get('geocoded_coords')
        else:
            parcel_info = rec.get('parcel')          # writer.py:653
```
So `transactions.parcel_*` and `properties.arn/lat/lng` come from `determination/rt/` first, `clean-data/rt/*.parcel` second.

---

# JOB 2 — DB COLUMN PROVENANCE

Row counts and "populated" counts below are measured against the live `data/cleo.db` (86,132 properties / 126,701 transactions / 84,820 contacts / 138,494 groups).

## 2.1 `properties` (derived)

| column | written_by (file:line) | source of value |
|---|---|---|
| `id` | `writer.py:962` | `reconciler.get_or_create_property_id(arn)` → `id_mappings` |
| `arn` | `writer.py:962` | **computed choice** — `determination.parcel.resolved_arn`, else `site.arn.api_format` only if a cached parcel exists (`writer.py:679-685`) |
| `display_address` | `writer.py:962`; GW gap-fill `writer.py:1152`; GW-new `writer.py:1225`; watcher **overwrite** `engines/gw/watcher.py:234` | `property.addresses[0].display`, comma-respaced `writer.py:692` |
| `city` | `writer.py:962`, GW `writer.py:1158`, watcher `watcher.py:238` | `transaction.city` (**not** `property.city`) |
| `region` | `writer.py:962` | `transaction.region` |
| `postal` | `writer.py:962`, GW `writer.py:1163` | `property.postal` |
| `acreage` | `writer.py:962` | `site.acreage` |
| `land_size_sqft` | `writer.py:962`, GW COALESCE `writer.py:1179`, GW-new `writer.py:1227` | computed `acres_to_sqft(site.acreage)` (`writer.py:45-50`); GW: `assessments[0].site_area_sqft` |
| `building_size_raw/_value/_unit` | `writer.py:962` | `site.building_size_*`, latest-sale-date wins (`writer.py:740-747`) |
| `legal_description` | `writer.py:962` | `site.legal_description` |
| `current_owner_name` | `writer.py:962` (via `pd['owner_name']`), GW `writer.py:1146`, watcher `watcher.py:231`, `owner_overrides.py:141` | `buyer.parties[0].name` — **but only inside the building-size branch, see (c)/(d)** |
| `current_owner_group_id` | `writer.py:962`, `owner_overrides.py:141`, `group_merge_ops.py:32` | `group_data[normalize_group_name(owner_name)].id` |
| `most_recent_source_id` | `writer.py:962` | `source_id` of latest-dated record |
| `most_recent_sale_date` | `writer.py:962`, GW `writer.py:1317`, PIN-bridge `writer.py:1412`, watcher `watcher.py:312,351` | `transaction.sale_date` / GW `sales_history[].date` |
| `most_recent_sale_price` | same | `transaction.sale_price` / GW `sales_history[].amount` |
| `most_recent_sale_source` | `writer.py:975` ('RT'), `writer.py:1318` ('GW'), `writer.py:1413` ('RT') | computed literal |
| `transaction_count` | `writer.py:962`, recount `writer.py:1396`, `watcher.py:342` | count |
| `primary_property_type` | `writer.py:962`; POI hardcode `writer.py:1044`; GW `writer.py:1234`; watcher hardcode `watcher.py:257` | parsed from `source_folder.split('/')[1]` (`writer.py:660-664`) |
| `asset_class` | `writer.py:960/976`, `database/asset_classes.py:168` | `map_property_type_to_asset_class()` lookup |
| **`asset_subclass`** | **NEVER WRITTEN** | — (0/86,132 non-null) |
| `gw_municipality` | `writer.py:1171`, GW-new `writer.py:1226` | `gw.assessments[0].municipality` (823 rows) |
| `lat` / `lng` | `writer.py:962`, GW COALESCE `writer.py:1188-1191`, watcher `watcher.py:250` | parcel `centroid[0]/[1]`, else `determination.geocoded_coords.lat/lng`; POIs use POI coords (`writer.py:1023-1024`) |
| `parcel_geojson` | `writer.py:962` | `clean-data/parcels/{arn}.json → geometry` |
| `created_at`/`updated_at` | SQL default; `updated_at` touched at `owner_overrides.py:143` | computed |

## 2.2 `transactions` (derived) — single writer: `writer.py:775-841`

| column | source of value |
|---|---|
| `source_id` | `rec.source_id` |
| `property_id`, `arn` | resolved ARN chain; later rewritten by PIN bridge `writer.py:1381` / `watcher.py:329` |
| `sale_date`, `sale_price`, `transaction_note` | `transaction.*` |
| `display_address` | `property.addresses[0].display` |
| `city`, `region` | `transaction.city/region` |
| `postal` | `property.postal` |
| `seller_parties`, `buyer_parties` | `json.dumps([p.name for p in {side}.parties])` |
| `seller_phone`, `buyer_phone` | `{side}.phone` |
| `description` | `description.description` |
| `acreage`, `building_size_*` | `site.*` |
| `pin` | `site.pin.api_format`; `pin_display` ← `site.pin.display`; `pin_multiple` ← `site.pin.multiple` |
| `arn_display` | `site.arn.display` — **the source-stated ARN, unrelated to the `arn` column** |
| `legal_description` | `site.legal_description` |
| `parcel_method` | `determination.parcel.method` |
| `parcel_loc_name/_addr_type/_geocode_score/_field_match/_containment/_confidence/pip_verified/_tier/_reason` | `determination/rt/{id}.json → parcel.*` |
| `location` | `site.location` |
| `surface_rights_only` | `site.surface_rights_only` |
| `more_info_url` | `description.more_info_url` |
| `cash/debt/chattels/other_consideration/charges_json` | `consideration.cash/debt/chattels/other/charges` |
| `seller_/buyer_trade_name`,`_care_of`,`_law_firms_json`,`_companies_json` | `{side}.trade_name / care_of / law_firms / companies` |
| `photos_json` | `rec.photos` |
| `source_folder`, `source_position` | `rec.*` |
| `source_date` | **computed** — regex `(\d{4}-\d{2}-\d{2})` on `source_folder` (`writer.py:23-37`); only 2,447/126,701 |
| `created_at` | SQL default |

No always-NULL columns in `transactions`.

## 2.3 `contacts` (derived)

| column | written_by | source |
|---|---|---|
| `id` | `writer.py:581`; `portfolio_capture.py:315` | `id_mappings` / `MAX(CON_…)+1` |
| `name_fingerprint` | `writer.py:581` | `make_name_fingerprint` (`reconciler.py:47`) |
| `first_name`/`last_name` | `writer.py:581` | split of `{side}.contacts[].name` after honorific strip (`writer.py:536-542`) |
| `display_name` | `writer.py:581` | verbatim `{side}.contacts[].name` |
| `phone` | `writer.py:581`; override `writer.py:616`; API `contacts.py:952` | **`rec[side].phone` — the transaction SIDE phone, not the person's** (`writer.py:511`) |
| `email` | `writer.py:616` only (from `contact_field_overrides`); `portfolio_capture.py:315` | user input via `PATCH /api/contacts/{id}` (`contacts.py:952-967`) — 9 rows |
| `mobile` | `writer.py:616`; API `contacts.py:952` | user input — 1 row |
| `job_title` | `writer.py:581` | `{side}.contacts[].title`, latest sale wins |
| `company_name` | `writer.py:581` | `group_data[…].display_name` of side's first party |
| `current_group_id` | `writer.py:581`; `group_merge_ops.py:36` | derived group id |
| **`current_auto_group_id`** | `cleo/discovery_v2/legacy_map.py:63` — **discovery_v2 only, not the compiler** | 0/84,820 in live DB → **effectively dead**; 4 test suites fail on it (`docs/test-failures-diagnosis.md:24`) |
| **`contact_type`** | `writer.py:616` from `contact_field_overrides.contact_type`, which is itself **0 rows** | **NEVER effectively written** |
| `status` | `writer.py:584` `'pool'`; `contacts.py:828/863/907`; `activities.py:161` | literal / user input via `POST /contacts/{id}/engage` |
| `source` | `writer.py:584` `'transaction'`; `portfolio_capture.py:317` `'portfolio_capture'` | literal |
| `transaction_count` | `writer.py:581` | count |
| `first_seen_date`/`last_seen_date` | `writer.py:581` | min/max `transaction.sale_date` |
| **`hubspot_id`** | `writer.py:616` from `contact_field_overrides.hubspot_id` — **also 0 rows** | **NEVER effectively written** |
| `last_engaged_date` | `writer.py:616`; `contacts.py:863`; `activities.py:161` | user input — 3 rows |

## 2.4 `groups` (derived)

| column | written_by | source |
|---|---|---|
| `id` | `writer.py:366`, `writer.py:404`, `portfolio_capture.py:132` | `id_mappings` keyed on normalized name |
| `display_name` | `writer.py:366`; `group_merges.py:85` | first-seen verbatim `{side}.parties[].name` / user input via `POST /api/group-merges` |
| `normalized_name` | `writer.py:366` | `normalize_group_name` (`reconciler.py:60`) |
| `status` | `writer.py:366` `'pool'`; `writer.py:441` (overrides); `writer.py:485` `'merged'`; `activities.py:178` `'engaged'`; `group_merges.py:119` `'pool'`; `group_merge_ops.py:95` | literal / CRM |
| `property_count` | `writer.py:366` = `len(property_arns)` (buyer-side distinct ARNs, `writer.py:359-361`); `group_merge_ops.py:113` | computed |
| `transaction_count` | `writer.py:366` = party-name appearance count | computed |
| `contact_count` | `writer.py:629` | `COUNT(contacts WHERE current_group_id=…)` |
| **`hq_address`** | `writer.py:441` from `group_field_overrides` (**0 rows**); `portfolio_capture.py:132` (never fired) | **NEVER effectively written** — 0/138,494 |
| **`website`** | same | **NEVER effectively written** |
| **`hubspot_id`** | `writer.py:441` from `group_field_overrides` (0 rows) | **NEVER effectively written** |

## 2.5 Remaining derived tables

| table | column | written_by | source |
|---|---|---|---|
| `group_names` | group_id, name, normalized, source_id | `writer.py:378`; merge copy `writer.py:480`; `group_merge_ops.py:46` | party name variants |
| `transaction_parties` | id/source_id/side | `writer.py:915` (party rows), `writer.py:930` (contact rows) | — |
| | `contact_id` | `writer.py:930` only | NULL on party rows |
| | `group_id` | `writer.py:915` only; `group_merge_ops.py:40` | NULL on contact rows, NULL for `Named Individual(s)` (`writer.py:908-909`) |
| | `party_name` | `writer.py:917` | `{side}.parties[].name`; **`''` on contact rows** |
| | `contact_title` | `writer.py:932` | `{side}.contacts[].title`; **`''` on party rows** |
| | `phone` | both | side phone |
| `transaction_credits` | source_id/side/principal_type/principal_id/basis | `credit_ledger.py:94` | derived from `transaction_parties` |
| | **`via_entity_id`** | passed as literal `None` at `credit_ledger.py:64,67,69,77` | **NEVER WRITTEN** — 0/716,485 |
| `property_holdings` | all 9 | `credit_ledger.py:183` | property-timeline walk |
| `transaction_mailing_addresses` | all | `writer.py:850` | `{side}.address.display / components.* / city / province / postal / country / geocode_string` |
| `transaction_brokers` | source_id, broker_name, phone | `writer.py:878` | `broker.brokers[].brokerage or .name`, `.phone` |
| `transaction_broker_agents` | broker_id, agent_name | `writer.py:886` | `broker.brokers[].agents[]` |
| `pois` | id..osm_id | `writer.py:1088` | `clean-data/osm/*` fields |
| | `brand` | `writer.py:1094` | `tracked_brand or brand` |
| | `address`, `city`, `address_source` | `writer.py:1073-1104`; `backfill_poi_reverse_geocode.py:322` | OSM `addr:*` → else reverse-geocode cache |
| | `building_geojson`, `approx_sqft` | `writer.py:1102-1103` | `building.polygon`, `building.approx_sqft` |
| `brand_registry` | brand, category, poi_count, is_curated | `writer.py:1484` | `GROUP BY pois.brand` + membership in `engines/osm/brands.csv` |
| | **`sample_osm_tags`** | **NEVER WRITTEN** | designed at `docs/brand-system-plan.md:40`, never implemented |
| `party_fingerprints` | 18 cols | `cleo/atoms/fingerprint.py:236` | normalized `transaction_mailing_addresses` + phone + contact fp |
| `party_atoms` | 5 cols | `cleo/atoms/fingerprint.py:246` | `party_name / trade_name / care_of / companies_json / law_firms_json` |
| `gw_assessments` | 28 cols | `writer.py:1257`; partial `watcher.py:268` | `clean-data/gw/*.json → assessments[]`, `registry.*`, `quality.*` |
| `gw_sales_history` | 8 cols | `writer.py:1296`; `watcher.py:291` | `gw.sales_history[]` |
| `entities` | ent_id..last_seen | `entities.py:283` | aggregation of `entity_appearances` |
| `entity_appearances` | 6 cols | `entities.py:244` | 9 buckets — `transaction_parties`, `transactions.{seller,buyer}_*`, `gw_assessments.owner_name`, `clean-data/gw/*.owners.renderings[]`, `last_sale.party_to`, `gw_sales_history.party_to` |
| `properties_fts`/`contacts_fts`/`groups_fts`/`transactions_fts` | — | `writer.py:1449` `INSERT INTO {fts}({fts}) VALUES('rebuild')`; `groups_fts` also `portfolio_capture.py:143` | external-content rebuild |

## 2.6 CRM tables

| table | column | written_by | source |
|---|---|---|---|
| `deals` | id..priority | `deals.py:139` | **user input via `POST /api/deals`** |
| | `lost_reason` | `deals.py:169` | user input via `PATCH /api/deals/{id}` |
| | `group_id` | also `group_merge_ops.py:78` | merge redirect |
| | `hubspot_id` | **NEVER WRITTEN** | (table has 0 rows) |
| `lists` | id,name,description,owner_user_id,scope | `lists.py:144` | user input via `POST /api/lists` |
| `list_members` | all | `lists.py:192`; `group_merge_ops.py:84` | user input via `POST /api/lists/{id}/members` |
| `user_stars` | all | `stars.py:37`; deleted by `activities.py:193` | user input via `POST /api/stars` |
| `group_contacts` | `group_id` | `portfolio_capture.py:322`; `group_merge_ops.py:69` | capture / merge |
| | `auto_group_id` | `groups.py:817` | user input via `POST /api/groups/{id}/contacts` — **the route never writes `group_id`** |
| | `is_current`,`role`,`notes` | `groups.py:817`, `groups.py:847` | user input |
| `contact_notes` | contact_id,note,created_by | `notes.py:36` | user input via `POST /api/contacts/{id}/notes` |
| `group_notes` | group_id,note,created_by | `notes.py:63`; `group_merge_ops.py:52` | user input |
| `contact_phones` | contact_id,value,value_raw,label,source,status | `cleo/channels.py:65`; migration 042 `:91` | Datanyze payload / RT seed |
| | `status_changed_at` | `contacts.py:~1210` channel-verdict route | user input (3 rows) |
| | **`note`**, **`hubspot_property`** | **NEVER WRITTEN** | |
| `contact_emails` | same shape | `cleo/channels.py:76`; migration 042 `:101` | |
| | **`status_changed_at`**, **`note`**, **`hubspot_property`** | **NEVER WRITTEN** | |
| `group_merges` | source/target/merged_by | `group_merges.py:76`; `portfolio.py:230`; `discovery/engine.py:372` | user input via `POST /api/group-merges` |
| | `unmerged_at`,`unmerged_by` | `group_merges.py:113` | `POST /api/group-merges/unmerge` |
| `brand_overrides` | all | `brands.py:259` | user input via `POST /api/brands/category` |
| `user_brand_favorites` | all | `brands.py:63` (seed from curated), `brands.py:130` | user input / seed |
| **`group_overrides`** | all 6 | no writer found anywhere | **NEVER WRITTEN — 0 rows.** Only *read*, at `writer.py:387` |
| **`group_field_overrides`** | all 7 | no writer found anywhere | **NEVER WRITTEN — 0 rows.** Only read at `writer.py:417` |
| `contact_field_overrides` | contact_id, email, mobile, phone, status, linkedin_* , datanyze_raw, last_engaged_date, updated_by | `contacts.py:831/870/911/959/1042/1099/1134`; `activities.py:169` | user input via contact routes |
| | **`job_title`**, **`contact_type`**, **`hubspot_id`** | declared in `_CONTACT_OVERRIDE_FIELDS` (`contacts.py:937`) but 0 rows | **NEVER WRITTEN in practice** |
| `contact_work_history` | all | `contacts.py:1055` | LinkedIn enrichment payload |
| `sell_opportunities` | id,property_id,noi,expected_cap_rate,commission_pct,notes,decay_days | `sell_opportunities.py:220` | user input via `POST /api/sell-opportunities` |
| | `expected_price`,`deal_value` | `sell_opportunities.py:213-218`, `:262-272` | **computed** `noi/cap_rate`, `price*commission` |
| | `status`,`last_activity_at` | `sell_opportunities.py:277`; `activities.py:198` | |
| | **`seller_contact_id`**, **`seller_group_id`**, **`owner`** | accepted by the route but 0 rows in practice | never populated |
| `buy_mandates` | all | `buy_mandates.py:215`, `:249`; `activities.py:203` | user input via `POST /api/buy-mandates` |
| **`property_enrichment`** | all 7 | **no writer anywhere in the repo** | **DEAD TABLE — 0 rows, never written.** Read once at `buy_mandates.py` |
| `activities` | entity_*, activity_type, outcome, summary, created_by*, source, happened_at, contact_id, property_id, group_id | `activities.py:145`; `contacts.py:879/918` | user input via `POST /api/activities` |
| | **`next_step`**, **`external_id`**, **`group_id`** | in the INSERT, always NULL in practice | never populated |
| `group_profile` | group_id, canonical_name, summary, narrative_md, business_lines, corp_address, domain, website, partners, source_url, web_asserted, captured_by | `portfolio_capture.py:160/173` | web-capture payload |
| | **`corp_phone`**, **`fax`**, **`emails`**, **`socials`**, **`confidence`** | in the DDL, **not in either INSERT/UPDATE column list** (`portfolio_capture.py:160-182`) | **NEVER WRITTEN** |
| | `registry_confirmed` | default 0 only | never set to 1 |
| `group_aliases` | all | `portfolio_capture.py:193` | capture payload |
| `group_match_keys` | all incl. `sweepable` | `portfolio_capture.py:280` | capture payload; `sweepable` computed at `:264/:272` |
| `manual_owner_links` | arn, group_id, relationship, status, source, source_url, confidence, web_asserted, registry_confirmed, captured_by | `portfolio_capture.py:519`, `:688` | web-capture |
| | `property_id`, `status` | `owner_overrides.py:99/114/146/154/167` | resolved on ARN |
| | `approved_at`, `approved_by` | `portfolio.py:266` | user input via approve endpoint |
| | **`conflict_note`** | `owner_overrides.py:167` — only on the conflict branch | 0 rows (no conflicts yet) |
| **`property_capture`** | all 21 | **no writer anywhere** | **DEAD TABLE — never written, never read** |
| **`property_tenants`** | all 12 | **no writer anywhere** | **DEAD TABLE — never written, never read** |
| `manual_properties` | arn, display_address, city, source, source_url, confidence, captured_by | `portfolio_capture.py:492` | capture stub |
| | `resolved_pid` | `owner_overrides.py:124` | reconciled on ARN |
| | **`province`**, **`postal`** | in DDL, **not in the INSERT column list** | **NEVER WRITTEN** |
| **`adjudications`** | all 21 | **no writer anywhere** (`group_facts.adjudication_id` is passed as `None`, `portfolio_capture.py:458`) | **DEAD TABLE** |
| `group_facts` | auto_group_id, field, value, value_json, source, source_url, confidence, effective_from/to, status | `portfolio_capture.py:452` | capture payload |
| | **`adjudication_id`** | passed but always `None` | **NEVER WRITTEN** |

## 2.7 System / reference tables

| table | column | written_by | source |
|---|---|---|---|
| `id_mappings` | all | `reconciler.py:142/154/166`; `entities.py:290`; `organizations/loader.py:53`; `migrations/backfill_id_mappings.py` | anchor→ID |
| **`ai_usage`** | all | `ai.py:387` | AI sidebar; **0 rows — never exercised**; never read by any route |
| `users` | all | `cleo/web/auth.py:114` | user creation |
| `audit_log` | action, entity_type, entity_id, details_json | `cleo/web/audit.py:29` | `log_action()` |
| | **`user_id`** | in the INSERT but **0/54 populated** | effectively never written |
| `app_meta` | key,value | `reconciler.py:124` (`next_pro/con/grp_id`), `entities.py:294` (`next_ent_id`), `organizations/loader.py:124`, `database/group_ids.py:37` | counters |
| `asset_classes` | all | `database/asset_classes.py:136` | hardcoded seed |
| `tenant_categories` | all | `database/tenant_categories.py:120` | hardcoded seed |
| `group_analytics` | 27 cols | `cleo/analytics/groups.py:384` | aggregation over `transaction_parties` + `properties` |
| | `hq_lat`,`hq_lng` | `analytics/groups.py:350` reads its **own prior value** back (`:259-264`) — no bootstrap writer exists | **NEVER WRITTEN (0/138,494)** |
| | `avg_distance_from_hq_km`,`max_distance_from_hq_km` | `analytics/groups.py:364-366`, gated on `hq_lat is not None` | **NEVER WRITTEN — dead by dependency** |
| `data_issues` | all | `owner_overrides.py:172`; `engines/gw/quality.py:138`; `engines/rt/scanner/run.py:144`; resolved by `data_quality.py:137/179` | rule scans (0 rows currently) |
| `discovery_evidence` / `discovery_runs` / `discovery_cluster_names` | all | `cleo/discovery/engine.py:202/232/266/535` | discovery v1 |
| `discovery_exclusions` | all | `discovery.py:225` | user input |
| `discovery_ground_truth` | all | `cleo/discovery/validation.py:65` | hand-curated |
| `labeling_*` | all | `cleo/labeling/operations.py:52/98/109/219/242` | labeling tool |
| | `labeling_sessions.completed_at` | in DDL, never set | **NEVER WRITTEN** |
| `bond_yields` | all | `cleo/rates/ingest.py:59` | **Bank of Canada Valet API** |

---

## (a) COLUMNS NEVER WRITTEN — dead columns

| table.column | evidence |
|---|---|
| `properties.asset_subclass` | 0/86,132; indexed (`schema.py:376`), selected (`properties.py:102`), filtered (`buy_mandates.py:287`) |
| `contacts.current_auto_group_id` | 0/84,820 by the compiler; only `discovery_v2/legacy_map.py:63` |
| `contacts.contact_type` | 0/84,820 |
| `contacts.hubspot_id` | 0/84,820 |
| `groups.hq_address` | 0/138,494 |
| `groups.website` | 0/138,494 |
| `groups.hubspot_id` | 0/138,494 |
| `transaction_credits.via_entity_id` | literal `None` at `credit_ledger.py:64,67,69,77` |
| `brand_registry.sample_osm_tags` | not in `writer.py:1484` column list |
| `contact_phones.note`, `.hubspot_property` | not in any INSERT |
| `contact_emails.status_changed_at`, `.note`, `.hubspot_property` | not in any INSERT |
| `contact_field_overrides.job_title`, `.contact_type`, `.hubspot_id` | 0 rows despite `contacts.py:937` |
| `group_profile.corp_phone`, `.fax`, `.emails`, `.socials`, `.confidence` | absent from `portfolio_capture.py:160/173` |
| `manual_properties.province`, `.postal` | absent from `portfolio_capture.py:492` |
| `group_facts.adjudication_id` | `None` at `portfolio_capture.py:458` |
| `manual_owner_links.conflict_note` | only on an untriggered branch |
| `group_analytics.hq_lat`, `.hq_lng` | no bootstrap writer; `analytics/groups.py:259` reads its own output |
| `group_analytics.avg_distance_from_hq_km`, `.max_distance_from_hq_km` | dead by dependency on the above |
| `audit_log.user_id` | 0/54 |
| `labeling_sessions.completed_at` | never set |
| `activities.next_step`, `.external_id`, `.group_id` | 0/7 |
| `sell_opportunities.seller_contact_id`, `.seller_group_id`, `.owner` | 0/2 |
| `deals.hubspot_id` | table empty; no route sets it |
| all of `property_enrichment`, `property_capture`, `property_tenants`, `adjudications` | no writer exists |

## (b) TABLES NEVER READ by any API route or the frontend

| table | rows | note |
|---|---|---|
| `properties_fts`, `contacts_fts`, `groups_fts`, `transactions_fts` | populated | **Rebuilt every compile (`writer.py:1446-1452`) and never queried.** `search.py:25-60` uses `LIKE %q%` instead. Only `group_facts_fts` is queried (`search.py:83`) |
| `transaction_credits` | 716,485 | only read for a count in the compile report (`writer.py:139`) |
| `property_holdings` | 570,289 | only read for a count (`writer.py:150`) |
| `group_aliases` | 1 | written by capture, never read |
| `group_match_keys` | 7 | written by capture, read only inside `portfolio_capture.py` sweep |
| `property_capture` | 0 | no writer, no reader |
| `property_tenants` | 0 | no writer, no reader |
| `adjudications` | 0 | no writer, no reader |
| `id_mappings` | 468,014 | compiler-internal only (mentioned in `ai_tools.py:70` catalog) |
| `ai_usage` | 0 | written by `ai.py:387`, never read |
| `app_meta` | 6 | compiler-internal |
| `group_overrides`, `group_field_overrides` | 0 | read only by the compiler |
| `labeling_reviewed_index` | 689 | written by `operations.py:242`, no route reads it |
| `contact_phones`, `contact_emails` | 38,486 / 10 | reachable only through `_CHANNEL_TABLES` string interpolation (`contacts.py:1204`) — not via any `FROM` clause; frontend never names them |
| `party_atoms` / `party_fingerprints` | 1.09M / 253K | read only by explorer/test_lab debug routes |

Nothing in `frontend/src` references `property_capture`, `property_tenants`, `group_match_keys`, `group_aliases`, `transaction_credits`, `property_holdings`, or `adjudications`.

## (c) EVERY COLUMN WHOSE VALUE INVOLVES A CHOICE

### C1. Which parcel a transaction is — the largest determination in the system
Affects `transactions.arn`, `transactions.property_id`, `transactions.parcel_*`, `properties.id`, `properties.arn`, `properties.lat/lng`, `properties.parcel_geojson`.

`cleo/resolver/chain.py:334-427` — a six-priority ladder:
```python
    # Priority 1: OSM rooftop coordinates
    if coords_signal and coords_signal.candidate_arn:          # chain.py:334
    # Priority 2: ARN and geocode agree -> VERIFIED
        if arn_candidate and best_geo_arn and arn_candidate == best_geo_arn:   # :347
    # Priority 3: consensus
        elif consensus_arn and consensus_count >= 2:            # :353
    # Priority 4: PointAddress overrides the source ARN
        elif (best_geocode and best_geocode.addr_type == "PointAddress"
              and best_geocode.score >= 90 and best_geo_arn):   # :367-368
            if arn_candidate and arn_candidate != best_geo_arn:
                resolved_arn = best_geo_arn
                reason = f"geocode_overrode_arn_{arn_candidate}" # :373
    # Priority 5: StreetAddress disagrees -> trust the ARN, but only if cached
            if arn_parcel:                                       # :384
                reason = f"street_geocode_disagrees_{best_geo_arn}"
```
Thresholds: consensus `>= 2` (`chain.py:353`, `_consensus` at `:494-511`); `score >= 90`; and the silent unresolve:
```python
                if dist > 500:                                   # chain.py:414
                    resolved_arn = None
                    reason = f"arn_too_far_{int(dist)}m"
```

### C2. `transactions.parcel_confidence` — the score
`types.py:209-224`:
```python
BASE_CONFIDENCE = {VERIFIED:0.95, SPATIAL_CONSENSUS:0.90, SPATIAL_COORDS:0.90,
                   SPATIAL_GEOCODE:0.85, SPATIAL_OVERRIDE:0.80,
                   ARN_ONLY:0.50, PIN_BRIDGE:0.40, ...}
STREET_ADDRESS_PENALTY = -0.15
PIP_VERIFIED_BONUS = 0.05
```
Plus signal-level: `conf = 0.85 if geo.addr_type == "PointAddress" else 0.70` (`chain.py:203`), `conf = 0.90 if input.source == "osm" else 0.80` (`chain.py:231`), `confidence = min(confidence + PIP_VERIFIED_BONUS, CONFIDENCE_CAP)` (`chain.py:438`).

### C3. `transactions.parcel_tier` — verified / probable / review
`cleo/resolver/verify.py:92-105`:
```python
    contained = (containment == 'contained')
    if loc_bucket(loc_name) == 'parcel' and fmatch and contained and agrees_with_placement:
        return VERIFIED
    if addr_type == 'PointAddress' and contained and agrees_with_placement:
        return PROBABLE
    return REVIEW
```
and `verify.py:120-126` routes by method class (`_STRONG_METHODS` / `_GEOCODE_METHODS` at `:108-109`). Called from `adapter.py:164`.

### C4. `transactions.parcel_field_match`
`verify.py:65-77` — house must match **exactly**, street canonical-equal after suffix/direction expansion, city compared only when both sides supply one. Wired at `adapter.py:154-163`.

### C5. `transactions.parcel_containment`
`agmaps.py:172-206` — a three-stage fallback, each producing a different label:
```python
        for feature in features:
            if rings and _point_in_polygon(lng, lat, rings[0]):
                parcel["containment"] = "contained"          # :179
        if buffer_deg < 0.001:
            return self.query_by_point(lat, lng, buffer_deg=buffer_deg * 3)   # :185
        ... best = closest centroid
            parcel["containment"] = "nearest_centroid"       # :202
        parcel["containment"] = "features0"                  # :205
```
`nearest_centroid` and `features0` are guesses stored as if they were resolutions.

### C6. `pois.address` / `pois.address_source` — synthesized score on reverse geocode
`ontario_geocoder.py:437-451`:
```python
        if loc_name.startswith('PARCEL'):   score = 95; addr_type = 'PointAddress'
        elif loc_name.startswith('Street'): score = 85; addr_type = 'StreetAddress'
        elif 'Postal' in loc_name:          score = 60; addr_type = 'Postal'
        else:                               score = 70; addr_type = ''
```
There is no score in a reverse-geocode response; this invents one.

### C7. `transactions.parcel_*` best-candidate selection per RT id
`determine.py:181-183` — an RT id can have several classified/address files (page/position variants); `score_record()` from `engines/rt/compile.py` picks one, and only that one's parcel link becomes the determination.

### C8. Geocoder candidate selection
`ontario_geocoder.py:556` — `c = candidates[0]`. Up to 3 are requested (`maxLocations=3`) and all 3 are stored in `all_candidates`, but only index 0 drives the decision.

### C9. PIN→ARN bridge — first-wins
`pin_bridge.py:42-47`:
```python
        for assessment in gw.get('assessments', []):
            arn = assessment.get('arn_api', '').strip()
            if arn and not all(c == '0' for c in arn):
                pin_to_arn[pin] = arn
                break  # Use first valid ARN
```
A multi-assessment PIN silently resolves to whichever assessment appeared first in the file.

### C10. `properties.arn` — resolved vs stated
`writer.py:677-685`:
```python
        arn = ''
        if resolved_arn:
            arn = resolved_arn
        elif site_arn and read_parcel(site_arn):
            arn = site_arn
        # If site_arn exists but has no cached parcel, DON'T create a ghost property
```

### C11. `properties.display_address / city / region / most_recent_*` — latest sale wins
`writer.py:730-737`:
```python
            if tx.get('sale_date','') and (not pd['sale_date'] or tx['sale_date'] >= pd['sale_date']):
```
`>=` means for ties the **last file read in sorted filename order** wins.

### C12. `properties.current_owner_name` / `current_owner_group_id` — nested inside the building-size branch
`writer.py:740-755`:
```python
            if site.get('building_size_raw') and tx.get('sale_date','') and (
                not pd['building_size_sale_date']
                or tx['sale_date'] >= pd['building_size_sale_date']
            ):
                pd['building_size_raw'] = ...
                # Current owner = buyer of most recent transaction
                buyer_parties = rec.get('buyer', {}).get('parties', [])
                if buyer_parties:
                    pd['owner_name'] = buyer_parties[0].get('name','')
```
The owner is only assigned when the record also carried a building size. Live DB corroborates: `building_size_raw` 20,615 populated; `current_owner_name` 21,314; `current_owner_group_id` 19,988 — against 75,773 properties that have a `most_recent_source_id`. **~55,000 properties have a known most-recent buyer and no owner recorded.** Also note `buyer_parties[0]` — the first of N co-buyers is chosen arbitrarily.

### C13. `properties.most_recent_sale_source` — RT vs GW conflict resolution
`writer.py:1316-1321` (GW wins if newer) and `writer.py:1411-1416` (RT wins if newer). Both use `most_recent_sale_date < ?`, so an equal date leaves whichever ran first.

### C14. GW enrichment — gap-fill vs clobber
`writer.py:1152-1164`:
```python
                        updates.append("display_address = COALESCE(NULLIF(display_address, ''), ?)")
```
vs the incremental path `engines/gw/watcher.py:233-240`:
```python
                    if gw_prop.get('display_address'):
                        updates.append("display_address = ?")
```
**Same column, two opposite policies.** A watcher-ingested GW file overwrites the RT address; a full compile does not.

### C15. `properties.land_size_sqft`
`writer.py:45-50` converts `site.acreage × 43560`; `writer.py:1177-1180` gap-fills from GW `site_area_sqft` **or** `acres_to_sqft(acreage)` — a preference of one measurement over another.

### C16. `transactions.property_id` — orphan PIN bridge, LIMIT 1
`writer.py:1362-1367`:
```python
            gw_row = conn.execute(
                "SELECT arn, property_id FROM gw_assessments "
                "WHERE pin = ? AND arn != '' AND property_id IS NOT NULL LIMIT 1", (o_pin,))
```

### C17. `groups.id` / `normalized_name` — merging distinct legal entities
`reconciler.py:60-71`:
```python
LEGAL_SUFFIXES = ['INCORPORATED','INC.','INC','CORPORATION','CORP.','CORP',
                  'LIMITED','LTD.','LTD','LLC','LP','LLP','CO.','CO']
    for suffix in LEGAL_SUFFIXES:
        if name.endswith(' ' + suffix):
            name = name[:-len(suffix)-1].strip()
```
"Smith Holdings Inc", "Smith Holdings Ltd" and "Smith Holdings LP" become one `GRP_`. Only the trailing suffix is stripped, so "X Inc Ltd" keeps "INC".

### C18. `contacts.id` / `name_fingerprint` — merging distinct people
`reconciler.py:47-57` + `LEADING_HONORIFICS` at `:27-35`. `"Dr Harry Aronowicz"` and `"Harry Aronowicz"` collapse. The comment at `:24-26` documents the deliberate exclusion of `HON` because it is a Chinese given name — i.e. this rule is known to be locale-lossy.

### C19. `entities.fingerprint` — the **opposite** policy from groups
`entities.py:43-47`:
```python
_FP_STRIP = re.compile(r"[^\w\s&()-]")
    return " ".join(_FP_STRIP.sub("", name.upper()).split()).strip()
```
Documented at `entities.py:21-24`: *"Legal suffixes are KEPT — 'X Holdings Inc' and 'X Holdings (II) Inc' are distinct registered entities."* Two identity systems over the same strings with contradictory merge rules.

### C20. `entities.canonical_name` — most-frequent spelling wins
`entities.py:277` — `a["names"].most_common(1)[0][0]`. Ties resolve by insertion order.

### C21. `entity_appearances` — party splitting applied to exactly one bucket
`entities.py:126-135` with a 20-line justification at `:107-125`: splitting all buckets touched 1,015 rows and was *"wrong roughly half the time"*; `owner_side` alone touches 74 and is *"right about 90% of the time."* Also applied to `gw_owner` (`:178`), `gw_last_sale_party` (`:212`), `gw_sale_party` (`:238`) — but not `care_of`, `law_firm`, `trade_name`, `company`.

### C22. `property_holdings.disposed_basis` — `named` vs `property_traded`
`credit_ledger.py:132-151`:
```python
            for principal in list(open_h):
                if principal in B:
                    continue   # self-transfer or re-buy: holding survives
                if principal in S:  disp_basis = 'named'
                else:               disp_basis = 'property_traded'
```

### C23. `property_holdings.property_key` — the digit rule
`credit_ledger.py:24-30`:
```python
    if not addr or not addr[0].isdigit():
        return None   # vague/legal-description address: credits only, no holdings
```

### C24. `manual_owner_links.status` + `properties.current_owner_group_id` — override conflict policy
`owner_overrides.py:134-178`:
```python
        has_rt_owner = tx_count > 0
        if not has_rt_owner:            # fill
        elif cur_gid and cur_gid == gid:  # confirmed
        else:                            # conflict — do NOT overwrite, log data_issues
```
And the D4 confidence gate at `portfolio_capture.py:511-516`:
```python
        if not registry and (confidence is None or confidence < 0.90):
            status = "pending"
```

### C25. `properties.asset_class`
`writer.py:960` → `map_property_type_to_asset_class` (`database/asset_classes.py:143-150`) over `RT_MAPPING`. Hardcoded overrides: POI properties get `'retail'` (`writer.py:1044`); GW properties default to `'commercial'` (`writer.py:1222`); watcher hardcodes `'commercial','retail'` (`watcher.py:257`).

### C26. `brand_registry.is_curated`
`writer.py:1482` — membership in `engines/osm/brands.csv` `Brand Name` column, exact string match.

### C27. `group_analytics.geographic_radius_km`, `centroid_lat/lng`
`analytics/groups.py:359-379` — centroid is an unweighted mean; radius is max pairwise distance ÷ 2, **sampled to the first 25 + last 25 properties** when a group has >50:
```python
                sample = coords if len(coords) <= 50 else coords[:25] + coords[-25:]
```

### C28. `links.confidence` (spine)
`cleo/spine/roles.py:125-140`:
```python
CONFIDENCE = {M_RT_RAW:1.0, M_GW_RAW:1.0, M_OSM:0.9, M_VARIANT:0.8,
              M_LEGAL_PLAN:0.9, M_LEGAL_CONC:0.4, M_GEOCODE_CACHED:0.7,
              M_RESOLVER:0.95, M_RESOLVER_CANDIDATE:0.5, M_PARTY:1.0}
WEAK_METHODS = {M_LEGAL_CONC, M_RESOLVER_CANDIDATE}
```
`method_for_legal` (`:151`) picks 0.9 vs 0.4 purely on `key_class == "concession"`.

### C29. `identity_parcel` — geometry wins
`spine/build.py:88-90`:
```python
        elif fields.get("has_geometry") and not cur.get("has_geometry"):
            self.parcels[key] = fields
```

### C30. `identity_address.lat/lng` — cache lookup ladder
`spine/build.py:632-640` tries the exact cached query string, then two reconstructions, first hit wins.

### C31. `sell_opportunities.expected_price` / `deal_value`
`sell_opportunities.py:213-218` and the re-derive rules at `:262-272` — computed unless the user explicitly set them in the same PATCH.

### C32. `contacts.phone / job_title / current_group_id` — latest-sale-date wins
`writer.py:565-573`:
```python
                if sale_date and (not cd['last_seen'] or sale_date > cd['last_seen']):
                    cd['last_seen'] = sale_date
                    if phone: cd['phone'] = phone
```

### C33. `transaction_parties.group_id = NULL` for suppressed names
`writer.py:908-912` — `'Named Individual(s)'` gets a row with no group. Also filtered out of `groups` entirely at `writer.py:339`.

### C34. Group merge chain resolution
`writer.py:462-468` and `owner_overrides.py:37-44` — both follow A→B→C chains with a `visited` cycle guard, independently implemented.

## (d) COLUMNS WHOSE NAME NO LONGER MATCHES, OR THAT DUPLICATE ANOTHER

| column | problem |
|---|---|
| `contacts.phone` | Holds the transaction **side** phone (`rec[side].phone`, `writer.py:511`), not the person's phone. Two contacts on the same side get the same number. Duplicates `contact_phones.value` (38,486 rows) — and the channel verdicts there are never consulted when rendering `contacts.phone` |
| `transactions.arn_display` | Not a display form of `transactions.arn`. `arn` = resolver output; `arn_display` = `site.arn.display`, the source-stated ARN. They routinely differ (`transactions.arn` 103,587 populated vs `arn_display` 78,743) |
| `transaction_parties.party_name` / `.contact_title` | Two disjoint row kinds in one table. Party rows: `party_name` set, `contact_title=''` (`writer.py:917`). Contact rows: `party_name=''`, `contact_title` set (`writer.py:932`). 455,095 rows / 271,014 with `party_name` / 181,514 with `contact_title` |
| `properties.acreage` + `properties.land_size_sqft` | Same fact twice; `land_size_sqft` is `acreage × 43560` (`writer.py:707`), except when GW gap-fills it from a *measured* sqft (`writer.py:1179`) — so the two silently diverge for GW-enriched rows |
| `transactions.acreage` | Duplicates `properties.acreage`; no `land_size_sqft` counterpart on transactions, so the unified land-area contract is only half applied |
| `pois.address_source = 'reverse_geocode_failed'` | A failure *status*, not a source (`writer.py:1085`) |
| `group_contacts.group_id` vs `.auto_group_id` | The PK is `(group_id, contact_id)`, but the live route writes only `auto_group_id` (`groups.py:817`) while `portfolio_capture.py:322` and `group_merge_ops.py:69` write only `group_id`. Two writers, two keys, one table |
| `activities.group_id` vs `.auto_group_id` | Same split; `group_id` 0/7 populated, `auto_group_id` 2/7 |
| `contacts.hubspot_id` ↔ `contact_field_overrides.hubspot_id` | Duplicate, both dead |
| `contacts.last_engaged_date` ↔ `contact_field_overrides.last_engaged_date` | Deliberate mirror (migration 045) but genuinely duplicated state that can drift |
| `contacts.status` ↔ `contact_field_overrides.status` | Same |
| `contacts.email`/`.mobile` ↔ `contact_field_overrides.email`/`.mobile` ↔ `contact_emails`/`contact_phones` | **Three** stores for the same fact |
| `groups.hq_address` ↔ `group_field_overrides.hq_address` ↔ `group_profile.corp_address` ↔ `auto_groups.primary_address` | Four homes for one fact; only the last is actually written (`groups.py:894`) |
| `groups.website` ↔ `group_field_overrides.website` ↔ `group_profile.website` ↔ `group_profile.domain` | |
| `groups.status` ↔ `group_field_overrides.status` | |
| `properties.current_owner_name` vs `gw_assessments.owner_name` | Different renderings of "the owner"; `entities.py:183-194` documents that MPAC and registry disagree on 33% of GW records and that MPAC is `"N/A"` on 267 |
| `properties.gw_municipality` vs `.city` | Two municipality fields, different vocabularies |
| `properties.transaction_count` vs `groups.transaction_count` | `groups.transaction_count` counts party-name *appearances* (`writer.py:355-356`), not transactions — a group named twice on one deal counts twice |
| `groups.property_count` | Counts distinct **buyer-side** ARNs ever (`writer.py:359-361`) — a lifetime-acquisition count, not current holdings, despite the name |
| `data_issues` vs `issues` | Two issue tables; `data_issues` (schema.py:1097) is rule-scan output, `issues` (migration-created, not in schema.py) is the human bug tracker. CLAUDE.md lists `issues` under CRM and `data_issues` under System |
| `engines/gw/pipeline/parcel_links/` vs `clean-data/gw-parcel-links/` | Two GW determination sidecars with different schemas; only the second is read |

---

## 2.8 `drop_derived_tables()` vs CRM/persistent vs CLAUDE.md

### What `drop_derived_tables()` actually drops (`schema.py:1307-1333`)
`entity_appearances`, `entities`, `party_atoms`, `party_fingerprints`, `brand_registry`, `gw_sales_history`, `gw_assessments`, `pois`, `transaction_broker_agents`, `transaction_brokers`, `transaction_mailing_addresses`, `transaction_credits`, `property_holdings`, `transaction_parties`, `group_names`, `transactions`, `properties`, `contacts`, `groups`, `properties_fts`, `contacts_fts`, `groups_fts`, `transactions_fts` — **23 tables.**

### Comparison with CLAUDE.md:66-87

| CLAUDE.md says | Reality | Verdict |
|---|---|---|
| Derived: properties, transactions, contacts, groups, group_names, transaction_parties, transaction_mailing_addresses, transaction_brokers, transaction_broker_agents, pois, gw_assessments, gw_sales_history (**12**) | 23 are dropped | **MISMATCH — 11 missing** |
| — | `entities`, `entity_appearances` | **missing from CLAUDE.md** (dropped) |
| — | `party_fingerprints`, `party_atoms` | **missing** (dropped) |
| — | `brand_registry` | **missing** (dropped) |
| — | `transaction_credits`, `property_holdings` | **missing** (dropped) |
| — | `properties_fts`, `contacts_fts`, `groups_fts`, `transactions_fts` | **missing** (dropped) |

| CRM in CLAUDE.md | Reality | Verdict |
|---|---|---|
| deals, lists, list_members, group_contacts, contact_notes, group_notes, contact_phones, contact_emails, sell_opportunities, buy_mandates, activities, property_enrichment, brand_overrides, user_brand_favorites, group_overrides, group_field_overrides, contact_field_overrides, contact_work_history, group_merges, labeling_*, user_stars, issues (**25**) | all correct (none dropped) | OK as far as it goes |
| — | `group_profile`, `group_aliases`, `group_match_keys`, `manual_owner_links`, `property_capture`, `property_tenants`, `manual_properties` (portfolio capture, `schema.py:746-903`) | **MISSING from CLAUDE.md** — persistent, never dropped |
| — | `adjudications`, `group_facts`, `group_facts_fts` (`schema.py:912-981`) | **MISSING** — persistent |
| — | `organizations`, `org_memberships`, `org_inbox`, `entity_alias_rulings` (migration 046, loaded at `schema.py:1285-1288`) | **MISSING** |
| — | `bond_yields` (`schema.py:1268`) | **MISSING** — reference data, explicitly "keep OUT of drop_derived_tables()" |
| — | `auto_group_*`, `discovery_v2` family, `brand_*_index/summary`, `places`, `industry_stopwords` (~50 tables) | **MISSING entirely from CLAUDE.md** |

| System in CLAUDE.md | Reality | Verdict |
|---|---|---|
| users, audit_log, app_meta, data_issues, asset_classes, tenant_categories, ai_usage (**7**) | | |
| — | **`id_mappings`** | **MISSING — this is the single most important non-rebuildable table.** `scripts/backup_db.py:50-51` correctly flags it: *"stable identity — the single most important thing here"* |
| — | `group_analytics` | **MISSING** |
| — | `discovery_evidence`, `discovery_runs`, `discovery_exclusions`, `discovery_ground_truth`, `discovery_cluster_names` | **MISSING** |

### The third list — `scripts/backup_db.py:49-69` `CRITICAL_TABLES` (37 entries)
Includes `id_mappings`, `app_meta`, `auto_group_user_edits`, `auto_group_overrides`, `auto_anchor_overrides`, `defining_brands`, `entity_alias_rulings`, `organizations`, `org_memberships`, `org_inbox` — **all of which CLAUDE.md omits.** But it in turn omits `group_profile`, `group_aliases`, `group_match_keys`, `manual_owner_links`, `manual_properties`, `property_capture`, `property_tenants`, `group_facts`, `adjudications`, `bond_yields`. **Every captured portfolio-ownership row is outside the "critical" backup set.**

Three lists (`schema.py:drop_derived_tables`, `CLAUDE.md:70-85`, `backup_db.py:49`), no two agree.

---

## 2.9 Other structural findings

1. **`gw_sales_history`'s `CREATE TABLE` is inside the `DERIVED_INDEXES` string** (`schema.py:408-419`), not `DERIVED_TABLES`. It works because both are `executescript`'d back to back at `schema.py:1293-1294`, but the table is invisible to anyone reading `DERIVED_TABLES`.

2. **`group_analytics` is derived but never dropped.** `analytics/groups.py:384` uses `INSERT OR REPLACE`, so rows for groups that vanish from clean-data persist forever. Currently benign (138,494 rows = exactly the group count).

3. **`engines/gw/watcher.py:268` writes a truncated `gw_assessments` row** — 20 columns vs the compiler's 28. `land_registry_status`, `registration_type`, `lro`, `municipality`, `has_mpac_data`, `is_active`, `address_parsed`, `parcel_resolved` are NULL until the next full compile.

4. **`writer.py:1044` mints POI properties with `INSERT OR IGNORE`** — silently discards a POI-sourced property when the ARN already exists from a race with Pass 3.

5. **`_org_tables_ddl()` failures are swallowed** (`schema.py:1297-1300`, bare `except Exception: pass`), so a fresh DB can silently lack the org substrate.