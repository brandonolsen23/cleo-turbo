# Field-Derivation Inventory — Contacts Browse + Contact Detail

Generated 2026-07-31 (session: property rewire). Companion to `_audit_properties_trace.md`, `_audit_transactions_trace.md`. Cross-referenced against `docs/attribution-contract.md` (v2).

## SECTION A — BROWSE (`/contacts`)

Files: ContactsPage.tsx (453) · contacts.py:21-200 · writer.py:501-626 (Pass 2) · discovery_v2/legacy_map.py:63-71 · discovery_v2/group_analytics.py:224-347.

- URL state: proper useSearchParams (unlike Transactions). per_page=100 hardcoded.
- Search: 3 unindexed LIKEs (display_name/company_name/phone); contacts_fts rebuilt every compile, never queried.
- Filters: Status (pool/engaged hardcoded); Contact Type (compiler never writes it — CRM-only values); Txns min/max (`contacts.transaction_count` = per-side appearance count); Buy Value (correlated subquery, **no DISTINCT source_id** — double-counts multi-row sides); Building Size (route-level ownership rule: buyer on property's most_recent_source_id — the exact shortcut attribution step 5 deletes); Region (via parties join); **"Asset Class (owned)"** — label lies: SQL comment says "full history, not current-ownership" (json_extract over auto_group_analytics.transacted_type_mix).
- Columns: Name; Group (auto_group via c.current_auto_group_id ← legacy_map from current_group_id; `_anonymized_individuals`→"—"); City (mailing city by **ORDER BY tp.source_id DESC** — lexicographic recency proxy); Phone (side-level phone stamped per contact, writer.py:511,567-568; channel verdicts NOT consulted — dead numbers still render); Type (dominant_type from transacted_type_mix, fallback legacy property_type_mix); Txns; Buy Value; Status.
- Default sort `last_seen_date` — not a rendered column, not clickable; first_seen_date sortable only by URL editing. No indexes for any sortable column.
- Active-filter chip undercounts (omits 5 params). No .catch.

## SECTION B — DETAIL (`/contacts/:id`)

9 endpoints per page view; contacts.py detail endpoint is 566 lines. Header (avatar/LinkedIn/status/QuickActionBar without onActivityLogged → stale after logging); Stats cards (Transactions incl. via_entity; Portfolio Size; Tenure; Last Activity); Group card (HQ w/ source annotation, HqPicker); Contact Info (edit exposes only job title but PATCH still diffs phantom email/mobile/phone); Channels card (contact_phones/emails, verdict pills, datanyze badges, phone_tenure_tag); Notes (hardcoded "manual" badge — no source column); Tabs: Map (portfolio vs signed-by toggle; tenure-colored footprint), Transactions (side/via/tenure badges, brand badges = **current** POI tenants on historical rows, "Ownership" = years-since-sale even on seller and via rows), Career (contact_brand_tenures keyed on name fingerprint; LinkedIn reconcile by substring), Activity.

## SECTION C — DIVERGENCES (headline)

- **C.1 The 2026-07-21 via_entity endpoint patch is STILL LIVE** (contacts.py:304-354) — the rollup v2 explicitly rejected and step 4 deletes. Poisons: Transactions stat+tab, via badges, last_activity_date, properties_unified, career "N transactions credited".
- **C.2 Route re-implements the holdings walk** (contacts.py:404-453) with NO digit-start addr-key guard (Windsor Conc-1 class bug) and via-rows allowed to flip ownership — v1 behavior v2 rejected. property_holdings computes it correctly and is unread.
- **C.3 Three ownership rules on one card** (sizedReported · owned · total = rule A · rule B · rule B; ledger rule C disagrees with both).
- **C.4 Rule A leaks into browse building-size filter.**
- **C.5 current_group_id = parties[0]-of-latest-named-side** propagates to ~8 surfaces via legacy→auto map.
- **C.6 Namesake collapse**: UNIQUE name_fingerprint keys careers/phones/tenures — shared names merge people, no marker.
- **C.7 last_activity_date violates the Bauer acceptance case** (via-rows surface entity's 2026 sale as the person's activity).
- **C.8 Browse Txns ≠ detail Transactions ≠ ledger named-credits** — three counts, one label.
- **C.9 "Ownership" column = years-since-sale in browser, shown on seller and via rows**; holdings' acquired/disposed + property_traded signal unread.
- **C.10 Address-canonical built two ways** (canonical column vs hand-rebuilt legacy key: empty suite-type '' vs 'suite') — tenure map "Unattributed" while txn tab attributes; flagged LEGACY in code.
- C.11 city recency = source_id sort. C.12 buy value double-counts. **C.13 last_engaged_date + hubspot_id not in overrides → lost every compile** ("Never contacted" reverts while badge says engaged). C.14 /promote vs /engage divergence; last_engaged_date stamps only once (WHERE status='pool'). **C.15 PATCH linkedin_url = guaranteed 500** (no such column; only caller shows "Failed to save"). C.16 dead edit path double-writes. C.17 two unreferenced endpoints incl. a FOURTH ownership rule (/contacts/{id}/properties); address_tenure_tags computed per-load for a removed UI. C.18 six type mismatches. C.19 dead UI/filters. C.20 no .catch anywhere; stale after activity log. C.21 notes "manual" badge asserts what schema can't hold. **C.22 Ledgers are write-only**: zero reads in cleo/web + frontend; schema comment still advertises retired v1 basis 'entity_named_elsewhere'. C.23 POI brand badges are current tenants on historical rows. C.24 ~14 queries/view, two for unrendered output.
