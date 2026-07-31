# Field-Derivation Inventory — Transactions Browse + Transaction Detail

Generated 2026-07-31 (session: property rewire). Companion to `_audit_properties_trace.md`.

**Key files**
- Browse UI: `frontend/src/pages/TransactionsPage.tsx` (141 lines)
- Detail UI: `frontend/src/pages/TransactionDetailPage.tsx` (253 lines)
- API: `cleo/web/routes/transactions.py`
- Writer: `cleo/compiler/writer.py` (Pass 3 :636-937; Pass 6 :1338-1417)
- Schema: `cleo/database/schema.py:52-109` (transactions), :159-168 (parties), :196-213 (mailing), :216-229 (brokers), :430-434 (fts)

## SECTION A — BROWSE (`/transactions`)

- Endpoints: `GET /transactions` (page/per_page=25/sort/order only), `GET /transactions/search?q&limit=50`, `GET /transactions/{id}/html` (drawer).
- **No URL/query-param persistence** — all useState; page/sort/search lost on reload (contrast PropertiesPage useSearchParams).
- Columns: Address (sortable; per-transaction snapshot `writer.py:685-688,795`, never refreshed unlike properties), City, Seller/Buyer (`firstParty()` of JSON arrays `writer.py:756-757,796`), Date (sortable; TEXT lexicographic sort is the page default — same C.10.8 issue as properties), Price (`formatCurrency`, $0→"—"), Source-HTML icon (`has_source_html` = has provenance columns, `transactions.py:72` — does NOT check file exists).
- Sort whitelist `{sale_date, sale_price, display_address, city}`; **no index on sale_price or display_address** — full scan sorts.
- **Filters: 4 exist in API (city/region/min_price/max_price, transactions.py:40-51), ZERO reachable from UI.** No filter panel, no /transactions/filters options endpoint.
- Search: 4 unindexed LIKEs incl. **raw JSON text** of party arrays; **no ORDER BY**; `total = len(results)` capped at 50 (lies); `fts_query` imported, `transactions_fts` rebuilt each compile, never queried.
- Selected-never-rendered: property_id, region, transaction_note, building_size_raw/value/unit.
- No empty state, no loading state, no .catch on fetches.

## SECTION B — DETAIL (`/transactions/:sourceId`)

- One endpoint: `SELECT * FROM transactions WHERE source_id=?` (57 cols) + parties join + brokers (N+1) + mailing addresses. 404 → frontend stuck on "Loading..." forever.
- **No attribution strip, activity feed, star, quick actions, or issue reporter** (property page has all).
- Header: no back-state; `{city}, {region}` unconditional comma (orphan comma when region='').
- Key facts: Sale Price, Sale Date, Building (per-transaction bldg — correct spot for verbatim), ARN (see C.9 — three writers, no provenance badge), Property link (**no route state** → property back-link wrong).
- Parties (C.5 — worst finding): `transaction_parties` has party rows (name, no contact) and contact rows (name='', contact_id) — detail page renders BOTH through one template → contact rows show literal **"Unknown"** as primary name with the real person in a badge. Browse renders only JSON arrays; detail renders only rows; blank-name parties → names on browse, "—" on detail. 'Named Individual(s)' verbatim here, treated as blank on property page — 3 treatments of one sentinel.
- Phone (C.6): side-level phone duplicated onto every party row (`writer.py:891,913,928`) — renders as if each party's own number.
- Mailing address (C.7): rendered INSIDE the non-empty-parties branch — side with unparsed names drops its mailing address. Same gating-bug class as properties C.1.
- Consideration: cash/debt/chattels/other from regex classifier; **Charges still renders [object Object] here** (fixed on properties today) — `consideration.charges` typed `string[]` (:324) while `charges_json` same-array typed `TransactionCharge[]` (:306). Charges gated inside hasConsideration. Even fixed rendering discards principal/rate/registered/due (15,232 records of mortgage data per docs/rt-compiled-field-disposition.md:47).
- Brokers: only surface in the whole app for transaction_brokers; plain INSERT (not OR IGNORE) — same non-idempotency family as gw_sales_history, also parties + broker_agents.
- Description card labeled "Description" even when rendering transaction_note (a category flag: Portfolio/Power of Sale/etc.).
- Photos (C.8 — 4th distinct implementation): street+aerial concatenated, no https upgrade (mixed content), aerials are relative paths resolved against the app origin → **every aerial 404s**; the one page surfacing aerials is the one where they cannot load.

## SECTION C — TOP DIVERGENCES

C.1 API filters unreachable from UI (4). C.2 Search lies about total (len capped 50), sort no-ops in search mode, no ORDER BY. C.3 has_source_html: two semantics (browse=columns-present, detail=file-exists), absent in search. C.4 Charges [object Object] + wrong type declaration. C.5 party-row/contact-row template collapse → "Unknown". C.6 side phone duplicated per party. C.7 mailing address hidden behind party-rows gate. C.8 photos 4th implementation, aerials guaranteed 404. C.9 arn/property_id rewritten by Pass 3, Pass 6 (LIMIT 1 no ORDER BY), and GW watcher — no provenance shown. C.10 TEXT date sort is the page default. C.11 debt:$0 renders "—" under an "Assumed Debt" label. C.12 ~30 columns selected never rendered (incl. all parcel telemetry, party metadata twins, trade names/care_of/law firms/companies). C.13 seven TS type mismatches. C.14 incl.: no INSERT OR IGNORE on parties/brokers/agents; formatDate datetime fix (today) retires properties-trace C.10.11 claim.
