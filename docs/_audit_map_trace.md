# Field-Derivation Inventory — Map (`/map`)

Generated 2026-07-31 (session: property rewire). Companion to the other `_audit_*_trace.md` files.

## SECTION A — LAYERS, SOURCES, FILTERS

- Served by `cleo/web/routes/geo.py` (no map.py) + properties.py `/filters` and `/{id}/popup`. **No tiles** — raw GeoJSON.
- `/geo/properties`: fetched once on mount, **no LIMIT, no bbox, no params** — full-table dump + full pois scan per call; response `total` discarded.
- `/geo/parcels?bbox`: zoom ≥ 12, 300ms debounce; **no (lat,lng) index** → full scan per pan; parcel_geojson TEXT parsed per row, silent continue on failure.
- Layers: clusters (flat jade, ignore type), unclustered points, dimmed points (brand-filter non-matches, minzoom 12, never clustered), parcel fill/outline, selected parcel (amber).
- **Single styling dimension: `primary_property_type`** via propertyTypeMatchExpression. **No data-state styling at all** — POI-only/GW-only/RT-backed/engaged/stale all render identically. (Property-contract §5 map commitments: parcel lines always, assembly highlight, discovery states — none exist yet.)
- Pin vs polygon: every lat/lng row = pin; + polygon iff parcel_geojson and zoom ≥ 12 → parcel-matched properties render BOTH; pin wins clicks; amber selected-parcel path only reachable by clicking polygon edge outside its pin.
- Filters all client-side: city (exact), types (**hardcoded list** — unfilterable values paint gray fallback), price min/max (**null coerced to 0**: unpriced passes maxPrice, fails minPrice — adjacent filters use != null policy), ownership yrs, building sf (non-sf excluded per design), brand/category (favorites-only universe; splits matched/dimmed).
- Sort in list panel: latest_date = TEXT localeCompare.
- URL state via window.history.replaceState — bypasses React Router; read once on mount.

## SECTION B — POPUP + LIST PANEL

- Two-stage popup: clicked-feature fields (null-string laundering), then `/properties/{id}/popup`: property row + newest cachefly photo (**no https upgrade — 4th photo implementation**) + pois + `gw_assessments ... LIMIT 1` **no ORDER BY** (assessed value + zoning = arbitrary row; contrast analytics which orders by valuation_date DESC).
- Rendered: photo, price, type badge, address, city|zoning, owner name, date · acreage (raw float) · assessed, ≤4 tenant badges, View Property (with route state — the only correct from-state in the app).
- List panel: viewport-bounded, **hard cap 200 with no "showing 200 of N"**; header count vs filter-bar count measure different things (viewport-capped vs global).

## SECTION C — DIVERGENCES (headline)

C.1 two property counters, different universes, silent 200 cap. C.2 dimmed-neighbour styling in list panel is dead code (_matched always 1 in that source). C.3 zoom threshold documented 14, implemented 12, constant reused for 3 unrelated behaviors. **C.4 /geo/properties unbounded full dump ×2 queries.** C.5 URL state bypasses router. **C.6 brand filter universe = user favorites only; non-favorite-tenant properties unfilterable and silently dimmed.** C.7 tenant_categories + building_size_raw shipped never read; owner captured never rendered. **C.8 /api/geo/pois is dead code — there is NO POI layer on the map** (tenants only as popup badges; the discovery workflow's "see all brand locations" doesn't exist yet). **C.9 popup assessed/zoning = LIMIT 1 no ORDER BY.** C.10 popup photo = 4th implementation, http. C.11 price-filter null policy. C.12 hardcoded type options vs API-derived elsewhere. C.13 category casing alignment is accidental. C.14 parcel _matched stamped always. C.15 selected-parcel highlight uses tile-clipped geometry. C.16 no .catch on the two main fetches → permanent "Loading properties...".
