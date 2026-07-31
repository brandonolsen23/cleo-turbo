I have everything I need. Here is the full inventory.

---

# Field-Derivation Inventory — Properties Browse + Property Detail

**Key files**
- Browse UI: `/Users/brandonolsen/Developer/cleo-turbo/frontend/src/pages/PropertiesPage.tsx`
- Detail UI: `/Users/brandonolsen/Developer/cleo-turbo/frontend/src/pages/PropertyDetailPage.tsx`
- Formatters: `/Users/brandonolsen/Developer/cleo-turbo/frontend/src/lib/utils.ts`, `/Users/brandonolsen/Developer/cleo-turbo/frontend/src/lib/theme.ts`
- API: `/Users/brandonolsen/Developer/cleo-turbo/cleo/web/routes/properties.py`, `pois.py`, `activities.py`, `_attribution.py`
- Writers: `/Users/brandonolsen/Developer/cleo-turbo/cleo/compiler/writer.py`, `owner_overrides.py`, `/Users/brandonolsen/Developer/cleo-turbo/cleo/analytics/groups.py`
- Schema: `/Users/brandonolsen/Developer/cleo-turbo/cleo/database/schema.py:21-50` (properties), `:52+` (transactions)

---

## SECTION A — BROWSE PAGE (`/properties`)

### A.0 Endpoints called
| Call | Where | Endpoint |
|---|---|---|
| filter options | `PropertiesPage.tsx:89` | `GET /properties/filters` |
| tenant map (all properties, unpaginated) | `PropertiesPage.tsx:90` | `GET /pois/tenant-map` |
| rows | `PropertiesPage.tsx:115` | `GET /properties?...&per_page=25` |

Request params assembled at `PropertiesPage.tsx:96-113`; `per_page` hardcoded `"25"` (line 98).

### A.1 Page chrome

| UI element | Frontend expression | API field | SQL / computation | Origin |
|---|---|---|---|---|
| Heading "Properties" | `PropertiesPage.tsx:186-188` | — | — | static |
| Result count `"12,345 results"` | `data ? \`${data.total.toLocaleString()} results\` : "Loading..."` — `:190` | `total` | `properties.py:93` `db.execute(f"SELECT COUNT(*) FROM properties p WHERE {where}", params)` | count of `properties` rows post-filter |
| Search box | `handleSearchChange` 300 ms debounce → `?q=` — `:142-146` | `q` | `properties.py:82-87`: `"(p.display_address LIKE ? OR p.city LIKE ? OR p.current_owner_name LIKE ?)"` with `like_val = f"%{q.strip()}%"` | LIKE, not FTS. `fts_query` is imported at `properties.py:7` and never used. |
| Pagination "Page N of M" | `:370` `Page {data.page} of {data.pages}` | `page`,`pages` | `properties.py:114` `"pages": (total + per_page - 1) // per_page` | — |
| Filter badge count | `:164-166` `[city, region, assetClass, minPrice, maxPrice, brand, category, minOwnership, maxOwnership].filter(Boolean).length` | — | — | **Omits `building_size_min/max`** — see C.9 |

### A.2 Table columns

| Column | Frontend expression (file:line) | API field | SQL fragment (file:line) | DB column | Writer / origin |
|---|---|---|---|---|---|
| **Address** (sortable `display_address`) | `{p.display_address}`, `title={p.display_address \|\| undefined}` — `:328` | `display_address` | `properties.py:100` `f"SELECT p.id, p.arn, p.display_address, ..."` | `properties.display_address` | RT: `writer.py:686-688` `display_address = addrs[0].get('display','')` then `_re.sub(r',(?!\s)', ', ', display_address)`; updated only on newest sale `writer.py:729` `pd['display_address'] = display_address or pd['display_address']`; INSERT `writer.py:958-973`. POI-created props: `writer.py:1032-1033` `_decompose_simple`/`_format_display`. GW gap-fill only: `writer.py:1148` `"display_address = COALESCE(NULLIF(display_address, ''), ?)"`. No `—` fallback on browse (renders blank). |
| **City** (sortable `city`) | `{p.city}` — `:329` | `city` | same SELECT, `properties.py:100` | `properties.city` | `writer.py:699` `'city': tx.get('city','')`; refreshed on newest sale `writer.py:730`. GW gap-fill `writer.py:1154` `"city = COALESCE(NULLIF(city, ''), ?)"`. |
| **Owner** (not sortable, header `:307-309`) | `{p.current_owner_name \|\| "—"}` — `:331` | `current_owner_name` | `properties.py:101` `"p.most_recent_sale_price, p.current_owner_name, p.current_owner_group_id, "` | `properties.current_owner_name` | **See C.1 — Pass 3 gating bug.** `writer.py:744-751`, overwritten by GW `writer.py:1140-1143`, then Pass 7 `owner_overrides.py:136-150`. |
| **Class** (not sortable) | `assetClassLabel(p.asset_class) !== "—" ? assetClassLabel(p.asset_class) : "—"` — `:334` (tautology; `assetClassLabel` already returns `"—"` for null — `utils.ts:175-178`) | `asset_class` | `properties.py:102` `"p.transaction_count, p.lat, p.lng, p.asset_class, p.asset_subclass, "` | `properties.asset_class` | `writer.py:956` `asset_class = map_property_type_to_asset_class(pd['property_type'])`, inserted `writer.py:972`. `primary_property_type` itself comes from the **source folder path**: `writer.py:656-661` — `folder_parts = source_folder.split('/')`; `property_type = folder_parts[1]` only if `len>=2 and not folder_parts[0].startswith('_') and folder_parts[1] != 'all'`. Mapping table `cleo/database/asset_classes.py:73-96` (`RT_MAPPING`), function `:143-150`. POI-created props hardcode `'retail','retail'` (`writer.py:1040`); GW-created use `gw.registry.property_type or 'commercial'` → `map_property_type_to_asset_class` (`writer.py:1218-1219`). |
| **Tenants** | `(tenantMap[p.id] \|\| []).slice(0,3).map(b => <Badge>{b}</Badge>)` + `{(tenantMap[p.id]?.length ?? 0) > 3 && <Badge>+{tenantMap[p.id].length - 3}</Badge>}` — `:338-347` | separate endpoint | `pois.py:88-90` `"SELECT property_id, brand FROM pois WHERE property_id IS NOT NULL ORDER BY property_id, brand"`, de-duped per property in Python `pois.py:91-99` | `pois.brand`, `pois.property_id` | **`pois`, not `property_enrichment`.** Pass 4 `writer.py:1083-1101`; brand value is `poi.get('tracked_brand') or poi.get('brand','')` (`writer.py:1090`); source is OSM. Property link: `writer.py:1008-1011` by ARN. |
| **Last Sale** (sortable `most_recent_sale_date`, right-aligned) | `formatDate(p.most_recent_sale_date)` — `:350`; `utils.ts:81-86` → `new Date(date + "T00:00:00")`, `toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric"})`, `"—"` if null | `most_recent_sale_date` | `properties.py:100` | `properties.most_recent_sale_date` | Pass 3 RT `writer.py:726-727` (`>=` newest sale) → INSERT `writer.py:971`; Pass 5 GW override `writer.py:1312-1317`; Pass 6 PIN-bridge re-derive `writer.py:1407-1412`. See C.2. |
| **Price** (sortable `most_recent_sale_price`) | `formatCurrency(p.most_recent_sale_price)` — `:351`; `utils.ts:12-15` → `"—"` when `amount == null \|\| amount === 0`, else `toLocaleString("en-CA",{style:"currency",currency:"CAD",min/maxFractionDigits:0})` | `most_recent_sale_price` | `properties.py:101` | `properties.most_recent_sale_price` | same three writers as above |
| **Ownership** (sortable `ownership_years`) | `formatOwnership(p.ownership_years)` — `:352`; `utils.ts:63-66` → `"—"` if `years == null \|\| years < 0`, else `` `${years.toFixed(1)} yrs` `` | `ownership_years` | **computed at query time**, `properties.py:97`: `ownership_expr = "ROUND((julianday('now') - julianday(p.most_recent_sale_date)) / 365.25, 1)"`, aliased at `:104` `f"{ownership_expr} AS ownership_years "` | none (derived) | derived from `most_recent_sale_date`. **Not stored.** See C.3. |
| Empty state | `colSpan={8}` "No properties match your filters." — `:355-361` | — | — | — |
| Row click | `navigate(\`/properties/${p.id}\`, { state: { from: "properties" } })` — `:326` | `id` | `properties.py:100` `p.id` | `properties.id` | `registry.get_or_create_property_id(arn)` — `writer.py:694`, `cleo/compiler/reconciler.py` |

Selected but never rendered on browse: `arn`, `region`, `most_recent_sale_source`, `current_owner_group_id`, `transaction_count`, `lat`, `lng`, `asset_subclass`, `building_size_raw/value/unit` (`properties.py:100-104`).

### A.3 Sort

Whitelist `properties.py:35-38`:
```python
allowed_sorts = {
    "most_recent_sale_date", "most_recent_sale_price",
    "display_address", "city", "transaction_count", "ownership_years",
}
```
- Fallback to `most_recent_sale_date` if not in set (`:39-40`); `order` coerced to `desc` unless `asc` (`:41-42`).
- Sort column build `properties.py:98`: `sort_col = ownership_expr if sort == "ownership_years" else f"p.{sort}"`.
- ORDER BY `properties.py:105`: `f"FROM properties p WHERE {where} ORDER BY {sort_col} {order} LIMIT ? OFFSET ?"`.
- **Frontend default** `PropertiesPage.tsx:62-63`: `sort = "most_recent_sale_date"`, `order = "desc"` — matches API default (`properties.py:29-30`).
- Toggling: clicking the active column flips order; clicking a new column forces `desc` (`PropertiesPage.tsx:149-161`).
- `transaction_count` is a legal sort but has no column header.

### A.4 Filters — exact WHERE clauses (`properties.py:44-88`)

| Filter control | UI (file:line) | Param | WHERE fragment (file:line) | Option source |
|---|---|---|---|---|
| Asset Class (`SelectFilter`) | `:216-224`, labels via `assetClassLabel` | `asset_class` | `:65-67` `conditions.append("p.asset_class = ?")` | `properties.py:203-205` `"SELECT DISTINCT asset_class FROM properties WHERE asset_class IS NOT NULL ORDER BY asset_class"` |
| Region | `:225-233` | `region` | `:50-52` `conditions.append("p.region = ?")` | `:194-196` `"SELECT DISTINCT region FROM properties WHERE region != '' ORDER BY region"` |
| City | `:234-242` | `city` | `:47-49` `conditions.append("p.city = ?")` | `:191-193` `"SELECT DISTINCT city FROM properties WHERE city != '' ORDER BY city"` |
| Sale Price (`RangeFilter`, "Min $"/"Max $") | `:243-250` | `min_price`,`max_price` | `:53-58` `"p.most_recent_sale_price >= ?"` / `"p.most_recent_sale_price <= ?"` | free numeric |
| Ownership (yrs) | `:251-258` | `min_ownership_years`,`max_ownership_years` | `:68-73` — `"p.most_recent_sale_date IS NOT NULL AND (julianday('now') - julianday(p.most_recent_sale_date)) / 365.25 >= ?"` and the `<= ?` twin. **Unrounded**, unlike the SELECT expression which is `ROUND(...,1)`. | free numeric |
| Building Size (sf) | `:259-266` | `building_size_min`,`building_size_max` | `:74-81` — `conditions.append("p.building_size_unit = 'sf'")` then `"p.building_size_value >= ?"` / `"p.building_size_value <= ?"`. **The `unit='sf'` guard is added whenever either bound is present**, so any property whose unit is not literally `'sf'` (incl. NULL unit) is excluded. | free numeric |
| Tenant Brand | `:267-275` | `brand` | `:59-61` `"p.id IN (SELECT property_id FROM pois WHERE brand = ?)"` | `:197-199` `"SELECT DISTINCT brand FROM pois WHERE brand != '' ORDER BY brand"` |
| Tenant Category | `:276-284` | `category` | `:62-64` `"p.id IN (SELECT property_id FROM pois WHERE category = ?)"` | `:200-202` `"SELECT DISTINCT category FROM pois WHERE category != '' ORDER BY category"` |

`where = " AND ".join(conditions) if conditions else "1=1"` — `properties.py:89`.

`building_size_value`/`unit` origin: RT `bldg` export field → `engines/rt/compile.py:109-110` `bldg_raw = export.get('bldg') or None; bldg_value, bldg_unit = parse_building_size(bldg_raw)`; parser `engines/rt/building_size.py:67-108` (rejects PIN-shaped and address-shaped strings, returns `(value, None)` when no recognizable unit).

---

## SECTION B — DETAIL PAGE (`/properties/:id`)

### B.0 Endpoints
| Call | Where | Endpoint |
|---|---|---|
| main payload | `PropertyDetailPage.tsx:459` | `GET /properties/{id}` → `properties.py:265-401` (`prop = db.execute("SELECT * FROM properties WHERE id = ?")` — `:268`) |
| attribution strip | `AttributionStrip.tsx:25` | `GET /properties/{id}/attribution` → `properties.py:404-406` → `_attribution.py:4-71` |
| activity feed | `ActivityFeed.tsx:47` | `GET /activities/entity/property/{id}` → `activities.py:113-126` |
| star state | `StarButton.tsx:27-29` | `GET /stars/check?entity_type=property&entity_id=...` |

Everything else on the page (transactions, parties, mailing addresses, POIs, GW assessments, GW sales, owner HQ) is embedded in the single `/properties/{id}` response.

### B.1 Header zone

| UI | Frontend expression | SQL / computation | DB column | Writer |
|---|---|---|---|---|
| Back link "← Properties" / "← Map" | `:520-532`; `cameFrom = (location.state as {from?:string})?.from` — `:456` | — | — | route state set by browse row click (`PropertiesPage.tsx:326`) and MapPage |
| Address (H1) | `<Heading data-trace="address">{prop.display_address}</Heading>` — `:536` | `properties.py:268` `SELECT *`; **plus POI fallback** `properties.py:333-338`: if `display_address` blank, take first POI with an address and set `result["display_address_source"] = p.get("address_source") or "poi"` | `properties.display_address` / `pois.address` | as A.2; POI address_source at `writer.py:1069,1079` (`'osm'`/`'reverse_geocoded'`/`'reverse_geocode_failed'`). **`display_address_source` is returned but never rendered** (not in `PropertyDetail` type). |
| City, Region | `` {prop.city}{prop.region ? `, ${prop.region}` : ""} `` — `:538` | `SELECT *` | `properties.city`, `.region` | `writer.py:699-700`, `:730-731` |
| Property-type badge | `{propertyTypeLabel(prop.primary_property_type)}` with `color={propertyTypeColor(...)}` — `:539-543`; label map `theme.ts:34-49`, color map `theme.ts:30-32` | `SELECT *` | `properties.primary_property_type` | `writer.py:656-661` (source-folder derived), `:715`, `:733`; POI path `'retail'` (`:1040`); GW path `gw.registry.property_type or 'commercial'` (`:1218`) |
| Attribution strip / **"Never contacted"** | `AttributionStrip.tsx:32-39` — renders when `data.total_activities === 0` | `_attribution.py:12-14` `f"SELECT COUNT(*) FROM activities WHERE {fk_column} = ?"` with `fk_column='property_id'` | `activities.property_id` | `activities.py:145-156` INSERT sets `property_id` via `_resolve_fks(db, body.entity_type, body.entity_id)` (`:140`) |
| "First contacted" / "Last contacted" lines | `AttributionStrip.tsx:41-61` — `` `${ev.user_name ?? "Unknown user"} · ${formatDate(ev.happened_at)} · ${ev.activity_type}${ev.outcome ? ` → ${ev.outcome}` : ""}` `` | `_attribution.py:24-50` — `ORDER BY a.happened_at ASC, a.id ASC LIMIT 1` / `DESC ... DESC LIMIT 1`, `LEFT JOIN users u ON u.id = a.created_by_user_id` | `activities.*`, `users.display_name` | manual CRM writes |
| "N activities · User (n) · …" | `AttributionStrip.tsx:63-75` — `data.by_user.filter(u=>u.user_name).map(u=>\`${u.user_name} (${u.count})\`).join(" · ")` | `_attribution.py:52-64` `GROUP BY a.created_by_user_id ORDER BY count DESC` | — | — |
| QuickActionBar (Star/Starred, Log activity, Add to list, Create deal, Sell opportunity) | `QuickActionBar.tsx:35-56`; star label `StarButton.tsx:67` `starred ? "Starred" : "Star"` | `/stars/check` | `stars` table | CRM |

### B.2 Stat cards (`:563-619`) — five cards

| Card | Value expression | Sub-label | SQL | DB column | Writer |
|---|---|---|---|---|---|
| **Last Sale Price** | `formatCurrency(prop.most_recent_sale_price)` — `:573-575` | badge `{prop.most_recent_sale_source}` colored `=== "RT" ? "blue" : "amber"` — `:567-571` | `SELECT *` | `most_recent_sale_price`, `most_recent_sale_source` | RT: `writer.py:971` inserts literal `'RT'` (`pd['sale_price'], 'RT'`). GW: `writer.py:1312-1317` `"UPDATE properties SET most_recent_sale_price = ?, most_recent_sale_date = ?, most_recent_sale_source = 'GW' WHERE id = ? AND (most_recent_sale_date IS NULL OR most_recent_sale_date < ?)"`. PIN bridge: `writer.py:1407-1412` same shape with `'RT'`. |
| **Last Sale Date** | `prop.most_recent_sale_date ? formatDate(prop.most_recent_sale_date) : "—"` — `:581` | `` `Source: ${prop.most_recent_sale_source === "RT" ? "Realtrack" : "GeoWarehouse"}` `` — `:583-587` (renders only if source non-null; **anything not `"RT"` labels as GeoWarehouse**) | `SELECT *` | `most_recent_sale_date` | as above |
| **Ownership** | `formatOwnership(computeOwnershipYears(prop.most_recent_sale_date))` — `:593` | literal `"since last sale"` — `:595-597` | **nothing** — the detail endpoint returns no `ownership_years` | derived client-side | `utils.ts:68-75`: `new Date(saleDate + "T00:00:00")`, `now = new Date()`, `Math.round((diffMs / (365.25*24*60*60*1000)) * 10) / 10`. **Browser clock + local timezone.** See C.3. |
| **Building** | `{prop.building_size_raw \|\| "—"}` — `:603` | `{prop.building_size_raw ? "as last reported" : ""}` — `:605-607` | `SELECT *` | `properties.building_size_raw` | Denormalized onto `properties` in Pass 3, `writer.py:736-743`: gate `if site.get('building_size_raw') and tx.get('sale_date','') and (not pd['building_size_sale_date'] or tx['sale_date'] >= pd['building_size_sale_date'])` → assigns `building_size_raw/value/unit` + `building_size_sale_date` (a scratch key, **not** persisted; no such column in `schema.py:21-50`). Seeded at `writer.py:704-707` from the first record seen for the ARN, with `'building_size_sale_date': tx.get('sale_date','') if site.get('building_size_raw') else ''`. Inserted `writer.py:967-969`. Raw string is displayed verbatim — no unit formatting. |
| **Site** | `prop.acreage ? \`${prop.acreage} ac\` : latestGw?.acreage ? \`${latestGw.acreage} ac\` : "—"` — `:613` | `{latestGw?.zoning ? \`Zoned: ${latestGw.zoning}\` : ""}` — `:615-617` | `SELECT *`; `latestGw = prop.gw_assessments?.[0]` — `:504`, and GW list is `properties.py:341-343` `"SELECT * FROM gw_assessments WHERE property_id = ? ORDER BY gw_id"` | `properties.acreage`, `gw_assessments.acreage/zoning` | `properties.acreage`: `writer.py:702` `'acreage': site.get('acreage')` — **only ever set from the first record for the ARN, never refreshed on later sales** (unlike price/date/address). Origin `engines/rt/classifier/site.py:50-53` `re.search(r'(\d+\.?\d*)\s+acre', line, re.IGNORECASE)`. GW: `writer.py:1271` `assessment.get('acreage')`, `:1264` `assessment.get('zoning','')`. **`latestGw` is misnamed** — see C.7. |
| **Tenants badge row** | `prop.pois.map(poi => <Badge color={categoryColor(poi.category)}>{poi.brand}</Badge>)` — `:622-632`; `categoryColor` `theme.ts:68-71` | — | `properties.py:322-327` `"SELECT id, source, brand, category, name, lat, lng, address, city, phone, website, address_source FROM pois WHERE property_id = ? ORDER BY brand"` | `pois.*` | Pass 4 `writer.py:1083-1101` |

### B.3 Owner card (`:639-775`)

| UI | Frontend expression | SQL | DB column | Writer |
|---|---|---|---|---|
| Owner name | `resolvedOwnerName` — `:646-648`. Computed `:509-512`:<br>`ownerIsBlank = !prop.current_owner_name \|\| prop.current_owner_name === "N/A" \|\| prop.current_owner_name === "Named Individual(s)"`<br>`resolvedOwnerName = ownerIsBlank ? (latestBuyerParties[0]?.party_name \|\| prop.transactions?.[0]?.buyer_parties?.[0] \|\| "Unknown Owner") : prop.current_owner_name` | `SELECT *` + `properties.py:297-306` parties query | `properties.current_owner_name`, `transaction_parties.party_name`, `transactions.buyer_parties` | **See C.1.** Writers in order: Pass 3 `writer.py:744-751`; Pass 5 GW `writer.py:1140-1143`; Pass 7 `owner_overrides.py:139-144`. `transaction_parties` inserted `writer.py:910-914`; `'Named Individual(s)'` handled `writer.py:904-905` (row kept, `gid = None`). `buyer_parties` JSON `writer.py:757`, `:796`. |
| **"View Portfolio" link** | rendered iff `prop.current_owner_group_id`; `to={\`/groups/${prop.current_owner_group_id}\`}` — `:650-658` | `SELECT *` | `properties.current_owner_group_id` | Pass 3 `writer.py:749-751` `norm = normalize_group_name(owner_name); if norm in group_data: pd['owner_group_id'] = group_data[norm]['id']` — **inside the building-size gate**. Pass 7 `owner_overrides.py:140-144` sets it for dark properties only (`has_rt_owner = tx_count > 0` false). **GW Pass 5 never sets it** (`writer.py:1140-1143` sets only the name). |
| Owner HQ address (Google-search link + MapPin) | `prop.owner_hq_address` — `:660-671`; href `https://www.google.com/search?q=${encodeURIComponent(prop.owner_hq_address)}` | 3-tier fallback in `properties.py`:<br>1. `:366-377` `"SELECT g.hq_address, ga.hq_lat, ga.hq_lng FROM groups g LEFT JOIN group_analytics ga ON ga.group_id = g.id WHERE g.id = ?"` (only if `current_owner_group_id`)<br>2. `:379-389` `"SELECT display, city, province, postal, geocode_string FROM transaction_mailing_addresses WHERE source_id = ? AND side = 'buyer'"` → `ma["geocode_string"] or ma["display"]`<br>3. `:391-399` first `gw_assessments.owner_mailing` where `m.upper() != "N/A"` | `groups.hq_address`, `group_analytics.hq_lat/hq_lng`, `transaction_mailing_addresses.*`, `gw_assessments.owner_mailing` | `groups.hq_address`: `writer.py:416-430` (`group_field_overrides`), `portfolio_capture.py:133-134`. Mailing addresses: `writer.py:845-863`. `gw_assessments.owner_mailing`: `writer.py:1273` `assessment.get('owner_mailing_address','')`. |
| Primary contact block | `primaryContact` — `:507-508`: `latestBuyerParties = (prop.transactions?.[0]?.parties \|\| []).filter(p => p.side === "buyer")`; `primaryContact = latestBuyerParties.find(p => p.contact_name) \|\| null`. Name `:681`, title `({primaryContact.contact_title})` `:700-702`, phone `formatPhone(contact_phone \|\| phone)` `:705-714`, email `:716-725` | `properties.py:297-306`: `"SELECT tp.side, tp.party_name, tp.contact_title, tp.phone, tp.contact_id, tp.group_id, c.display_name as contact_name, c.phone as contact_phone, c.email as contact_email, c.status, c.last_engaged_date FROM transaction_parties tp LEFT JOIN contacts c ON tp.contact_id = c.id WHERE tp.source_id = ?"` | `transaction_parties.*`, `contacts.*` | contact rows `writer.py:925-929` (`party_name=''`, `contact_title` set); `contacts` built in Pass 2 (`writer.py:501+`) |
| "Last Engaged: …" | `formatDate(primaryContact.last_engaged_date)` — `:727-731` | same join, `c.last_engaged_date` | `contacts.last_engaged_date` | **CRM runtime, not compiler**: `activities.py:161` `"UPDATE contacts SET status='engaged', last_engaged_date=COALESCE(?, datetime('now')) ..."`; `contacts.py:863`. Note it stores a `datetime('now')` string but `formatDate` appends `"T00:00:00"` (`utils.ts:82`) → falls through to `return date` for datetime strings. |
| **Provenance "From RT147059 (Mar 4, 2024)"** | `` From {prop.transactions?.[0]?.source_id} ({formatDate(prop.transactions?.[0]?.sale_date)}) `` — `:733-735` (contact branch) and `:750-752` (phone-only branch) | `properties.py:279-285` `"... FROM transactions WHERE property_id = ? ORDER BY sale_date DESC"` | `transactions.source_id`, `.sale_date` | `writer.py:770-837`. **Not** `properties.most_recent_source_id` (which exists, `schema.py:36`, set at `writer.py:971` from `pd['source_id']`, and is never rendered anywhere). |
| Fallback phone-only branch | `prop.transactions[0].buyer_phone` — `:738-754`, `formatPhone(...)` | `properties.py:281` `"seller_phone, buyer_phone, "` | `transactions.buyer_phone` | `writer.py:797` `rec.get('buyer',{}).get('phone','')` |
| "No contact on file for this property" callout | `:756-762` | — | — | — |
| "Log Call" / "Send Email" buttons | `:767-774` | — | — | **Dead buttons — no `onClick` handler.** |

### B.4 Map (`:778-812`)

| UI | Expression | SQL | Writer |
|---|---|---|---|
| Satellite map | rendered iff `prop.lat && prop.lng && MAPBOX_TOKEN` — `:779`; style `mapbox://styles/mapbox/satellite-streets-v12` (`:33`) | `SELECT *` → `properties.lat/lng` | `writer.py:947-948` parcel centroid `parcel['centroid'][0]/[1]`; fallback `writer.py:951-954` Mapbox `geocoded_coords`; GW backfill `writer.py:1184-1187` `"lat = COALESCE(lat, ?)"` |
| Parcel polygon | `parcelFC` memo `:464-474` wrapping `prop.parcel_geojson` in a one-feature FeatureCollection; fill/outline colors `getRadixHex(propertyTypeColor(prop.primary_property_type \|\| ""), 9/11)` — `:789-790`; zoom `parcelFC ? 16.5 : 15` (`PropertySatelliteMap.tsx:42`) | `properties.py:275-276` `if result.get("parcel_geojson"): result["parcel_geojson"] = json.loads(...)` | `writer.py:946` `json.dumps(parcel['geometry'])`; GW `writer.py:1190` `"parcel_geojson = COALESCE(parcel_geojson, ?)"` |
| Owner-HQ diamond marker | `hqLat={prop.owner_hq_lat ?? undefined}` etc. — `:793-795`; `PropertySatelliteMap.tsx:79-99` | `properties.py:368` `ga.hq_lat, ga.hq_lng` | `group_analytics.hq_lat/hq_lng` — **`cleo/analytics/groups.py:253-264` only *preserves* existing values** (`existing_geo`), `:350` `hq_lat, hq_lng = existing_geo.get(gid, (None, None))`, written back `:391,:401`. Nothing in the repo computes them; `cleo/discovery_v2/group_analytics.py:19` explicitly lists them as *"Skipped… (will be derived from auto_groups.primary_address)"*. |
| "Map unavailable" / coords | `{prop.lat.toFixed(4)}, {prop.lng.toFixed(4)}` + "Set VITE_MAPBOX_TOKEN to enable" — `:798-806` | — | — |
| "No location data" | `:807-811` | — | — |

### B.5 Photo gallery (`PropertyPhotoGallery`, `:49-131`, invoked `:818-820`)

| UI | Expression | Source |
|---|---|---|
| Collection | `:492-502` — loops `prop.transactions`, pushes `street_photo_urls` and `aerial_photo_urls` (both `.filter(isFullUrl)`) and `standalone_photo_url`; `isFullUrl = url.startsWith("http://") \|\| url.startsWith("https://")` (`:494`); `normalizeUrl` upgrades `http://`→`https://` (`:493`) | `transactions.photos_json` → `properties.py:293` `td["photos_json"] = json.loads(td.get("photos_json") or "{}")` |
| "Property Photos (N)" | `({photos.length})` — `:76` | |
| "from N transactions" | `hasMultipleDates` from `dateGroups` reduce over `p.date \|\| "Unknown"` — `:64-69`, `:77-81` | |
| Hero caption | `` {selected.sourceId}{selected.date ? ` · ${formatDate(selected.date)}` : ""} — {selectedIdx + 1}/{photos.length} `` — `:96` | |
| Keyboard nav | ArrowLeft/ArrowRight — `:54-61` | |

Writer: `writer.py:824` `json.dumps(rec.get('photos', {}))`. Extraction `engines/rt/parsers/detail.py:451-484`:
```python
result['street_photo_urls'] = re.findall(
    r'<img src="(http://realtrack\.cachefly\.net/photos/[^"]+)"', html)
result['aerial_photo_urls'] = re.findall(
    r'href="(/assets/files/[^"]+)"[^>]*rel="shadowbox\[aerials\]"', html)
```
**Aerials and standalone are always relative paths (`/assets/files/...`), so `isFullUrl` drops 100% of them** — the gallery is street photos only. Third, separate photo-selection logic lives in the map popup: `properties.py:231-243` `"SELECT photos_json FROM transactions WHERE property_id = ? AND photos_json LIKE '%cachefly%' ORDER BY sale_date DESC LIMIT 1"`.

### B.6 Transaction timeline (`:825-876`)

Merged timeline built inline `:827-837`: RT entries from `prop.transactions`, GW entries from `prop.gw_sales_history`, then `timeline.sort((a,b) => (b.date || "").localeCompare(a.date || ""))` — **string compare, not date compare**. `totalCount = timeline.length` renders in the badge `:844` (`data-trace="tx_count"`) — note this is RT+GW rows, **not** `properties.transaction_count`.

`gw_sales_history` from `properties.py:358-362`: `"SELECT sale_date, amount, sale_type, party_to, notes FROM gw_sales_history WHERE property_id = ? ORDER BY sale_date DESC"`.

#### RT row (`TransactionRow`, `:137-356`)

| UI | Expression | SQL | Writer |
|---|---|---|---|
| Default open | `useState(isLatest)` — `:138` | — | — |
| Date | `formatDate(t.sale_date)` — `:162` | `properties.py:280` | `writer.py:794` `tx.get('sale_date')` |
| Price | `formatCurrency(t.sale_price)` — `:164-166` | `properties.py:280` | `writer.py:794` |
| **"RT" badge** | `<Badge variant="outline" color="blue">RT</Badge>` — `:167` — **hardcoded literal, never data-driven** | — | — |
| **"Latest" badge** | `{isLatest && <Badge color="jade">Latest</Badge>}` — `:168`; `isLatest={i === 0}` from the merged sort `:859` | — | — |
| Seller (collapsed) | `{t.seller_parties?.[0] \|\| "—"}` — `:173` | `properties.py:291` `json.loads(seller_parties)` | `writer.py:756`, `:796` |
| Buyer (collapsed) | `{t.buyer_parties?.[0] \|\| "—"}` — `:178` | `properties.py:292` | `writer.py:757`, `:796` |
| Seller/Buyer full lists | `t.seller_parties?.map(...)` `:193-195`; buyer `:240-242` | | |
| Party contacts (name link, ↗ contact link, LinkedIn search, title, phone, email) | `sellerContacts`/`buyerContacts` = `(t.parties \|\| []).filter(p => p.side === "…" && p.contact_name)` — `:149-150`; LinkedIn href `https://www.linkedin.com/search/results/all/?keywords=${encodeURIComponent(c.contact_name)}` `:206`,`:253` | `properties.py:297-306` | `writer.py:918-929` |
| Side phone fallback | `sellerContacts.length === 0 && t.seller_phone` → `formatPhone(t.seller_phone)` `:220-225`; buyer `:273-278` | `properties.py:281` | `writer.py:797` |
| Mailing address `✉ …` | `formatMailingAddress(t.seller_mailing_address)` `:226-230` / buyer `:279-283`; `utils.ts:104-112` joins `display, city, province, postal` with `", "` | `properties.py:310-317` `"SELECT side, display, city, province, postal FROM transaction_mailing_addresses WHERE source_id = ?"` then `td[f"{ad['side']}_mailing_address"] = ad` | `writer.py:845-863` |
| Consideration block | gate `hasConsideration = t.cash != null \|\| t.debt != null \|\| t.chattels != null \|\| t.other_consideration != null` — `:145`; labels Cash / Assumed Debt / Chattels / Other, each `formatCurrency(...)` — `:295-298` | `properties.py:282` `"cash, debt, chattels, other_consideration, charges_json, "` | `writer.py:811-814` from `rec['consideration']`; classifier `engines/rt/classifier/consideration.py:43-62` |
| **"Charges: …"** | `` Charges: {charges.join(", ")} `` — `:300-304`, where `charges = t.charges_json \|\| []` (`:146`). **Renders `[object Object]`** — see C.4. | `properties.py:294` `td["charges_json"] = json.loads(td.get("charges_json") or "[]")` | `writer.py:815` `json.dumps(consideration.get('charges', []))`; each element is the dict built at `engines/rt/classifier/consideration.py:88-94`: `{'chargee': …, 'principal': None, 'rate': '', 'registered': '', 'due': ''}` |
| Transaction note | `{t.transaction_note}` — `:311-315` | `properties.py:280` | `writer.py:794` `tx.get('transaction_note','')` |
| Inline photos | `photos = t.photos_json?.street_photo_urls \|\| []` — `:142`; `.slice(0,6)`, `+N more` — `:324-338`. **No `isFullUrl` filter, no `normalizeUrl`** — see C.5. | `properties.py:293` | `writer.py:824` |
| Source-id badge + HTML button | `<Badge>{t.source_id}</Badge>`; `{t.source_id?.startsWith("RT") && <SourceHtmlButton sourceId={t.source_id} />}` — `:345-346` | `properties.py:280` | — |
| "View Full Record" | `navigate(\`/transactions/${t.source_id}\`)` — `:348-350` | — | — |

#### GW row (`GwSaleRow`, `:362-396`)

| UI | Expression | Writer |
|---|---|---|
| Date | `formatDate(sale.sale_date)` — `:369` | `writer.py:1297` `sale.get('date','')` |
| Amount | `formatCurrency(sale.amount)` — `:371-373` | `writer.py:1298` |
| **"GW" badge** | hardcoded amber — `:374` | — |
| **Sale-type badge ("Transfer", "Sale", …)** | `{sale.sale_type && <Badge variant="soft" color="gray">{sale.sale_type}</Badge>}` — `:375-377` | `writer.py:1299` `sale.get('type','')` |
| "Latest" badge | `{isLatest && …}` — `:378` | — |
| "Transferred to" | `{sale.party_to}` — `:381-387` | `writer.py:1300` |
| Notes | `{sale.notes}` — `:389-393` | `writer.py:1301` |
| Empty state | "No transaction history available" — `:847-850` | — |

Insert (Pass 5): `writer.py:1291-1302` — plain `"INSERT INTO gw_sales_history (gw_id, property_id, arn, sale_date, amount, sale_type, party_to, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"` — **no `OR IGNORE`, no unique key**.

### B.7 Activity section (`:881-884`)

Outer card renders `<Text size="3" weight="medium">Activity</Text>` (`:882`), then `<ActivityFeed …>` which itself renders `<Heading size="3">Activity</Heading>` (`ActivityFeed.tsx:64`) — **duplicated heading** (see C.8).

| UI | Expression | SQL |
|---|---|---|
| Type badge | `activityTypeLabel(a.activity_type)`, color `activityTypeColor(...)` — `ActivityFeed.tsx:100-106` | `activities.py:121-125` `"SELECT * FROM activities WHERE entity_type = ? AND entity_id = ? ORDER BY happened_at DESC, id DESC LIMIT ?"` |
| Outcome | `a.outcome.replace(/_/g, " ")` — `:107-111` | |
| Date | `formatDate(a.created_at)` — `:112-114` — **uses `created_at`, while the query orders by `happened_at`** | |
| "by …" | `{a.created_by}` — `:115-119` | |
| Summary / "Next: …" | `:121-130` | |
| Empty | "No activities logged yet." — `:75-78` | |

### B.8 Tabs (`:889-1095`)

Tab list: "Site Details" always; "Assessment (N)" iff `prop.gw_assessments.length > 0` (`:892-896`); "Tenants (N)" iff `prop.pois.length > 0` (`:897-901`).

**Site Details tab** (`:905-973`) — `DataList`, each row conditional:

| Label | Expression | Source | Writer |
|---|---|---|---|
| Acreage | `{prop.acreage} acres` — `:911` | `properties.acreage` | `writer.py:702` (first-record-wins) |
| Building Size | `{prop.building_size_raw}` — `:917` | `properties.building_size_raw` | `writer.py:736-743` |
| Frontage | `{latestGw.frontage_ft} ft` — `:923` | `gw_assessments.frontage_ft` | `writer.py:1268` |
| Depth | `{latestGw.depth_ft} ft` — `:929` | `gw_assessments.depth_ft` | `writer.py:1269` |
| Zoning | Badge `{latestGw.zoning}` — `:935` | `gw_assessments.zoning` | `writer.py:1264` |
| Ownership Type | `{latestGw.ownership_type}` — `:941` | `gw_assessments.ownership_type` | `writer.py:1267` `gw_registry.get('ownership_type','')` |
| Postal Code | `{prop.postal}` — `:947` | `properties.postal` | `writer.py:701` `prop.get('postal','')`; GW gap-fill `writer.py:1159` |
| ARN + copy button | `<code>{prop.arn}</code>`, `copyArn` `:484-488` `navigator.clipboard.writeText(prop.arn)`, icon turns jade for 1500 ms | `properties.arn` | `writer.py:663-679` — `resolved_arn` from determination/parcel preferred; `site_arn` only if `read_parcel(site_arn)`; all-zeros rejected (`:666`, `:670`) |
| Legal Description | `whiteSpace: "pre-line"` — `:961-970` | `properties.legal_description` | `writer.py:708` `site.get('legal_description','')` |

**Assessment tab** (`:976-1058`) — one card per `prop.gw_assessments` entry (`ORDER BY gw_id`, `properties.py:342`):

| Label | Expression | Column | Writer (`writer.py`) |
|---|---|---|---|
| header badges | `{gw.gw_id}`, `Code: {gw.property_code}` — `:984-985` | `gw_id`, `property_code` | `:1261`, `:1265` |
| Assessed Value | `formatCurrency(gw.assessed_value)` — `:991` | `assessed_value` | `:1262` |
| Valuation Date | `{gw.valuation_date}` — `:996` — **raw string, no `formatDate`** | `valuation_date` | `:1263` |
| Zoning | Badge — `:1002` | `zoning` | `:1264` |
| Ownership | `:1008` | `ownership_type` | `:1267` |
| **Owner (MPAC)** | `:1014` | `owner_name` | `:1272` `assessment.get('owner_names_mpac','')` |
| Mailing Address | `:1020` | `owner_mailing` | `:1273` `assessment.get('owner_mailing_address','')` |
| Description | `:1026` | `property_description` | `:1266` |
| Dimensions | `` {gw.frontage_ft ? `${gw.frontage_ft} ft frontage` : ""}{gw.frontage_ft && gw.depth_ft ? " × " : ""}{gw.depth_ft ? `${gw.depth_ft} ft depth` : ""} `` — `:1033-1035` | `frontage_ft`,`depth_ft` | `:1268-1269` |
| Site Area | `{gw.acreage} acres` — `:1042` | `acreage` | `:1271` |
| Legal Description | `pre-line` — `:1049` | `legal_description` | `:1274` |

Returned but unrendered on this tab: `pin`, `site_area_sqft`, `land_registry_status`, `registration_type`, `lro`, `municipality`, `has_mpac_data`, `is_active`, `address_parsed`, `parcel_resolved`, and the nested `sales_history` (`properties.py:348-353`).

**Tenants tab** (`:1061-1094`): `{poi.brand}` `:1067`, category badge `categoryColor(poi.category)` `:1068-1070`, `{poi.address}` `:1073`, `formatPhone(poi.phone)` `:1079`, "Website" link `:1082-1087`. All from `pois` (`properties.py:322-327`), written Pass 4 `writer.py:1083-1101`. `poi.address_source` is returned but not rendered and is absent from the `PoiOnProperty` type (`types/index.ts:1054-1066`).

---

## SECTION C — DIVERGENCES AND ODDITIES

### C.1 `current_owner_name` / `current_owner_group_id` — gated by building size (Pass 3)

`writer.py:735-751`, verified with exact indentation:

```python
            # Track most recently reported building size (latest non-null wins)
            if site.get('building_size_raw') and tx.get('sale_date', '') and (
                not pd['building_size_sale_date']
                or tx['sale_date'] >= pd['building_size_sale_date']
            ):
                pd['building_size_raw'] = site.get('building_size_raw')
                pd['building_size_value'] = site.get('building_size_value')
                pd['building_size_unit'] = site.get('building_size_unit')
                pd['building_size_sale_date'] = tx['sale_date']
                # Current owner = buyer of most recent transaction
                buyer_parties = rec.get('buyer', {}).get('parties', [])
                if buyer_parties:
                    owner_name = buyer_parties[0].get('name', '')
                    pd['owner_name'] = owner_name
                    norm = normalize_group_name(owner_name)
                    if norm in group_data:
                        pd['owner_group_id'] = group_data[norm]['id']
```

The owner assignment is nested **inside** the building-size branch, not inside the "Update with most recent transaction" branch above it (`writer.py:725-733`). The comment says "buyer of most recent transaction"; the code means "buyer of the most-recent transaction **that also reported a `bldg` value**". Consequences:

- A property whose transactions never carry a `bldg` value gets `current_owner_name = ''` and `current_owner_group_id = NULL` — Owner column shows `"—"`, no "View Portfolio" link, `resolvedOwnerName` falls to `buyer_parties[0]`/"Unknown Owner" (`PropertyDetailPage.tsx:509-512`).
- A property sold in 2024 (no bldg) after a 2015 sale (with bldg) shows the **2015 buyer** as current owner, while the "Last Sale Date" card shows 2024. The two cards disagree by construction.
- Chained: because the owner block is under the *same* condition as `pd['building_size_sale_date']`, changing the bldg-tracking rule silently changes ownership.

Also note the seed at `writer.py:695-717` sets `'owner_name': ''` / `'owner_group_id': None` — there is no "first record" owner default.

Overwrite chain after Pass 3:
- **Pass 5** `writer.py:1140-1143` — `if owner_name: updates.append("current_owner_name = ?")`. Unconditional overwrite by MPAC/registry name (no COALESCE), and it **does not touch `current_owner_group_id`**. Result: a property can display an MPAC owner name while "View Portfolio" points at the group derived from a different (RT buyer) name, or is absent.
- **Pass 7** `owner_overrides.py:134-178` — only fills when `has_rt_owner = tx_count > 0` is false (`:136`); otherwise it flags a conflict and leaves the derived value (`:159-178`).

### C.2 Last-sale price/date written by three different rules

| Pass | Code | Rule |
|---|---|---|
| 3 (RT) | `writer.py:726-728` then INSERT `:971` | in-memory max over `tx['sale_date'] >= pd['sale_date']`; source literal `'RT'` |
| 5 (GW) | `writer.py:1312-1317` | `most_recent = max(dated_sales, key=lambda s: s['date'])` (`:1309`), then `UPDATE … WHERE id = ? AND (most_recent_sale_date IS NULL OR most_recent_sale_date < ?)`; requires **both** `s.get('date') and s.get('amount')` (`:1307`) — a dated GW sale with a null amount is invisible to the property card but still shows in the timeline |
| 6 (PIN bridge) | `writer.py:1397-1412` | `"SELECT sale_date, sale_price FROM transactions WHERE property_id = ? AND sale_date IS NOT NULL AND sale_date != '' AND sale_price IS NOT NULL ORDER BY sale_date DESC LIMIT 1"` then the same `< ?` guard — **only for properties touched by the PIN cache** (`affected_props = set(v[0] for v in pin_cache.values() if v)`, `:1384`), so a property that gains a transaction through some other route never gets re-derived |

Pass 3 has no `sale_price IS NOT NULL` guard; Pass 6 does. Pass 3 accepts `>=` (later record for the same date wins); Passes 5 and 6 use strict `<` (existing value wins on ties).

`most_recent_source_id` is set once in Pass 3 (`writer.py:971`) and **never updated** by Passes 5 or 6 — so when the headline sale is GW-sourced, `most_recent_source_id` still names an RT record. The UI sidesteps this by reading `prop.transactions?.[0]?.source_id` for the "From RT…" line instead.

### C.3 Ownership years — three implementations

| Where | Expression |
|---|---|
| Browse column | `properties.py:97` `ROUND((julianday('now') - julianday(p.most_recent_sale_date)) / 365.25, 1)` — SQLite, server clock, UTC |
| Browse filter | `properties.py:69,72` `(julianday('now') - julianday(p.most_recent_sale_date)) / 365.25 >= ? / <= ?` — same formula **unrounded** |
| Detail card | `utils.ts:68-75` `computeOwnershipYears` — `new Date(saleDate + "T00:00:00")` (parsed in the **browser's local timezone**), `now = new Date()`, `Math.round((diffMs / (365.25*24*60*60*1000)) * 10) / 10` |

So the "Ownership" number on the browse row and on the detail card for the same property are computed on different clocks in different timezones and can differ by 0.1. The filter can also admit a row whose displayed (rounded) value sits outside the requested range. `formatOwnership` masks negatives as `"—"` (`utils.ts:64`) — a future-dated sale silently reads as no data.

The detail sub-label is the literal string `"since last sale"` (`PropertyDetailPage.tsx:595-597`) — it is *not* "since acquisition by current owner", even though the card sits directly under the owner narrative.

### C.4 "Charges: [object Object]"

- Render: `PropertyDetailPage.tsx:300-304` — `` Charges: {charges.join(", ")} ``, `charges = t.charges_json || []` (`:146`).
- API: `properties.py:294` `td["charges_json"] = json.loads(td.get("charges_json") or "[]")`.
- Writer: `writer.py:815` `json.dumps(consideration.get('charges', []))`.
- Producer: `engines/rt/classifier/consideration.py:88-94` and `:99-105` — every element is a **dict**:
  ```python
  current_charge = {
      'chargee': chargee_match.group(1).strip(),
      'principal': None,
      'rate': '',
      'registered': '',
      'due': '',
  }
  ```
- The TypeScript type lies about this: `types/index.ts:231` `charges_json: string[] | null` (same at `:306` for `TransactionDetail`), which is why the compiler never caught `Array<object>.join()`.

Net effect: any transaction with a chargee block renders `Charges: [object Object], [object Object]`. Note the block is also gated behind `hasConsideration` (`:145`) — a transaction with charges but no cash/debt/chattels/other never shows them at all.

### C.5 Photo URL handling differs in three places on the same page

| Place | Code | Behaviour |
|---|---|---|
| Gallery collection | `PropertyDetailPage.tsx:492-502` | filters `isFullUrl`, applies `normalizeUrl` (http→https) |
| Inline photos in an expanded transaction row | `PropertyDetailPage.tsx:142` `const photos = t.photos_json?.street_photo_urls || []`, rendered `:324-332` | **no filter, no https upgrade** — emits raw `http://realtrack.cachefly.net/...` `<img>` tags, which browsers block as mixed content on an https app |
| Map popup | `properties.py:231-239` `"… WHERE property_id = ? AND photos_json LIKE '%cachefly%' ORDER BY sale_date DESC LIMIT 1"` then `street_photos[0]` | server-side, LIKE-based, also raw http |

And because `aerial_photo_urls` / `standalone_photo_url` are always relative (`engines/rt/parsers/detail.py:471-482` capture `/assets/files/...`), the `isFullUrl` guard means **the gallery can never show an aerial or standalone photo** — the `type: "aerial" | "standalone"` discriminator in `PhotoItem` (`:42-47`) is dead code.

### C.6 `properties.transaction_count` vs the timeline badge

- Badge: `PropertyDetailPage.tsx:844` `{totalCount}` = merged RT transactions + GW sales rows (`:837`).
- Column: `properties.transaction_count` — `writer.py:720` `pd['tx_count'] += 1` (RT only), `0` for POI-created (`:1040`) and GW-created (`:1224`) properties, recounted only for PIN-bridge-affected properties (`writer.py:1387-1394`).
- Also a legal browse sort key (`properties.py:37`) with no column header.

These are different numbers by design but are both labelled "transactions" in the UI, and `transaction_count` is what `owner_overrides.py:134` uses to decide whether a property is "dark".

### C.7 `latestGw` is not the latest

`PropertyDetailPage.tsx:504` `const latestGw = prop.gw_assessments?.[0];` — but the API orders that list `properties.py:342` `"SELECT * FROM gw_assessments WHERE property_id = ? ORDER BY gw_id"` (ascending, lexicographic on the GW id string). So the Site stat card's acreage/zoning (`:613-617`) and the Site Details tab's Frontage/Depth/Zoning/Ownership Type (`:920-943`) come from the **lowest-gw_id** assessment, not the most recent one. Multi-assessment parcels get an arbitrary pick. Note also `writer.py:1242` `a_id = gw_id if idx == 0 else f'{gw_id}_{idx + 1}'`, so a single GW record produces rows whose `gw_id` are identical — the ordering is not even deterministic across siblings.

### C.8 Duplicated "Activity" heading

`PropertyDetailPage.tsx:882` renders `<Text size="3" weight="medium" className="mb-3 block">Activity</Text>`, and the child `ActivityFeed.tsx:64` renders `<Heading size="3">Activity</Heading>` immediately below it. Two "Activity" headings, ~8 px apart, in different type styles. (`ActivityFeed`'s docstring at `:1-3` says it's for SellOpportunity/BuyMandate pages, where the parent presumably supplied no heading.)

### C.9 Filter-panel active count omits Building Size

`PropertiesPage.tsx:164-166`:
```js
const activeFilterCount = [
  city, region, assetClass, minPrice, maxPrice, brand, category, minOwnership, maxOwnership,
].filter(Boolean).length;
```
`minBuildingSize` / `maxBuildingSize` are read from the URL (`:76-77`), sent to the API (`:112-113`), and rendered as a control (`:259-266`) — but never counted. With only a building-size filter set, the badge reads 0, the "Clear all" button (gated on `activeCount > 0`, `FilterPanel.tsx:296`) is hidden, and the panel border/background stay in the inactive style — while the result set is silently filtered.

### C.10 Smaller items

1. **`asset_subclass` is never written.** Selected on browse (`properties.py:102`), indexed (`schema.py:349`), filtered on by buy mandates (`buy_mandates.py:287`) — but no compiler pass assigns it. Always NULL.
2. **Tautology** `PropertiesPage.tsx:334`: `assetClassLabel(p.asset_class) !== "—" ? assetClassLabel(p.asset_class) : "—"`. `assetClassLabel` already returns `"—"` for null/empty (`utils.ts:176`).
3. **`fts_query` imported and unused** — `properties.py:7`. Browse search is `LIKE '%…%'` on three columns (`:83-85`) with no index; `properties_fts` is rebuilt every compile (`writer.py:1442-1448`) and never queried by this route.
4. **`formatCurrency` maps `0` to `"—"`** (`utils.ts:13`) — a genuine $0/nominal transfer is indistinguishable from missing data on both pages.
5. **`$0.00`-style GW `sale_type` badge** — `GwSaleRow` shows `sale_type` raw with no label mapping (`:375-377`), so whatever GW emits ("Transfer", "TRANSFER", "Sale") renders verbatim.
6. **`gw_sales_history` has no dedup key.** `writer.py:1291` is a bare `INSERT INTO gw_sales_history` (contrast the `INSERT OR IGNORE` used for `properties`, `pois`, `gw_assessments`, `transactions`). Re-running Pass 5 against a non-empty table multiplies timeline rows and inflates the `tx_count` badge.
7. **`gw_sales_history` is delivered twice** in the detail payload — nested per assessment as `sales_history` (`properties.py:348-353`) and flat as `gw_sales_history` (`:358-363`). The UI uses only the flat one (`:831`); the nested copy is pure payload weight.
8. **`ORDER BY sale_date DESC` on TEXT columns.** `properties.py:285` and `:360` sort ISO-ish date strings lexicographically; `''` and malformed dates land at the end under DESC, so `transactions[0]` (which drives the owner card's provenance line, the primary-contact resolution at `:507`, and the owner-HQ mailing-address fallback at `properties.py:381`) is "the lexicographically greatest sale_date", not provably the newest.
9. **`activities` read two different ways.** `ActivityFeed` queries `WHERE entity_type = ? AND entity_id = ?` (`activities.py:122`); `AttributionStrip` queries `WHERE property_id = ?` (`_attribution.py:13`). Both are populated on insert (`activities.py:140,151-155`), but any row written outside that endpoint (import, backfill) can appear in one widget and not the other.
10. **`ActivityFeed` sorts by `happened_at` but displays `created_at`** — `activities.py:123` vs `ActivityFeed.tsx:113`. A back-dated activity sorts by its real date and displays its entry date.
11. **`formatDate` on datetime strings.** `utils.ts:82` does `new Date(date + "T00:00:00")`; for `last_engaged_date` and `created_at`, which are written as `datetime('now')` (i.e. `"2026-07-31 14:22:01"`), that concatenation yields an invalid date and the function returns the raw string (`:84`). So "Last Engaged" and activity dates render as unformatted SQL timestamps.
12. **Dead buttons.** "Log Call" and "Send Email" in the owner card (`PropertyDetailPage.tsx:768-773`) have no `onClick`.
13. **`display_address_source` computed and discarded.** `properties.py:337` sets it when the address is POI-derived; the UI never reads it, so a reverse-geocoded address is presented with the same authority as an RT address. (`address_source` values written at `writer.py:1069,1079,1081` include `'reverse_geocode_failed'`.)
14. **Owner-HQ map marker depends on a column nothing writes.** `group_analytics.hq_lat/hq_lng` are only carried forward (`cleo/analytics/groups.py:253-264`, `:350`); `cleo/discovery_v2/group_analytics.py:19` documents them as skipped/TODO. Any group without legacy coordinates never gets the diamond marker, regardless of `hq_address`.
15. **Region filter vs. GW/POI properties.** POI-created properties insert `region = ''` (`writer.py:1040`) and GW-created ones omit `region` entirely (`writer.py:1221-1224`). The Region select is built from `WHERE region != ''` (`properties.py:195`), so selecting any region silently excludes every GW-only and POI-only parcel.
16. **`properties.acreage` never refreshes.** Unlike price/date/address (`writer.py:726-733`), `acreage` is captured only in the first-seen dict (`writer.py:702`) and is not re-assigned on later transactions — the Site card can show acreage from a 2009 record on a property last sold in 2025.