# Field-Derivation Inventory — Groups Browse + Group Detail

Generated 2026-07-31 (session: property rewire). Companion to the other `_audit_*_trace.md` files.

## Which system each surface reads

Browse + detail read **AGRP (discovery_v2) exclusively** (Phase-D cutover, groups.py:1-12). `resolve_auto_group_id()` maps GRP_ ids via `legacy_to_auto_group_map`, else 404; detail URL rewrites to canonical AGRP id. Legacy `groups` rows surface ONLY in the SPVs tab and inside AGRP analytics rollups (built FROM legacy group_analytics).

## SECTION A — BROWSE (`/groups`)

- Full URL state (useSearchParams). per_page=100. Honest COUNT(*). 19 filter params, all reachable (best browse page in the app).
- Columns: Name (A5 brand-phrase argmax); Tier; **"SPVs" = n_members (mislabel — includes numbered_corps; real SPV count only on detail)**; Props (`COALESCE(properties_total, transacted_property_count, legacy property_count)` — third fallback silently swaps definitions); Txns (LEGACY population: tp.group_id rollup) vs Buy/Sell Value (MEMBER population: auto_group_members) — **two populations in one row**; Type (COALESCE of transacted_type_mix [asset_class keys] and property_type_mix [primary_property_type keys] — two vocabularies, one badge map that only knows one of them); Engaged ("{engaged} of {count}" via contacts.current_auto_group_id); Last Txn (MAX of legacy analytics).
- Filters incl.: "Portfolio Value" = `total_assessed_value` which is **sum of purchase prices** (real assessed data loaded in analytics and never used — C.15); Region = JSON substring LIKE; Asset Class (owned) via json_extract of owned_asset_class_counts/value (legacy current_owner_group_id base).
- Search: 2 unindexed LIKEs; groups_fts (legacy) never queried.
- 26 fields selected-never-rendered.

## SECTION B — DETAIL (`/groups/:id`)

- Header: tier, n_members, SPV count, type badges; QuickActionBar **missing onCreateBuyMandate → group Buy-mandate button never renders**; no onActivityLogged → stale after logging. AttributionStrip = CRM activities, not ledger attribution.
- Stats: Properties (unified) / **Owned** (A10 latest-side-buyer walk; fallback = legacy current_owner definition — silent substitution; property_holdings unread) / Transactions (legacy population) / Buy Value ("n_buys_priced can exceed total_buys") / Sell Value / Last Txn.
- **HQ card renders the raw canonical pipe key** through titleCase → `Toronto|123|yonge|st||suite|400`; formatCanonicalAddress exists and is used by HqPicker and backend evidence — 3 implementations, display uses none. primary_address_source has FOUR values from four writers; 'user' not in A9's protected set (survives only via Stage Z ordering).
- Story/Facts: narrative from an ARBITRARY constituent SPV's group_profile (legacy-keyed, latest-updated wins). Facts + GW worklist from group_facts.
- Tabs: Properties (route recomputes unified identity/owned per-request with a DIFFERENT membership than A10 — unions current_owner + manual_owner_links; tab total can exceed the stat card above it; API sort params exist, UI never sends), Contacts (derived + manual group_contacts; header count = derived only → header ≠ table), SPVs (only legacy surface; groups.property_count = ARNs EVER bought, never decremented — displayed under the same "Properties" word as a different number), Evidence (live-derived facts + verdicts; discovery_evidence abandoned as stale), Activity.
- Computed-then-discarded: portfolio_size + portfolio_sf (3 queries), ~20 analytics columns.
- **Merge UI: none on these pages.** Legacy merge modal only on /groups/compare, which nothing links to; AGRP merge endpoint has no UI at all.

## SECTION C — DIVERGENCES (headline)

- **C.1 AGRP tables survive compiles and go stale silently**: build_auto_groups() called only from a manual dev entry point; compiler refreshes legacy analytics only; stale legacy_to_auto_group_map rows silently shrink SPV lists; new GRP ids 404. refreshed_at exists (date-only) and is never rendered. = attribution-contract sequencing item 6, still open.
- C.2 Txns vs Props/Values: two member populations in one row/adjacent cards.
- **C.3 groups.property_count = ARNs ever bought (never decremented)** — contract item 5; zero references to property_holdings/transaction_credits under cleo/web (verified).
- C.4 Buy/Sell value adds FULL price per co-buyer and self-transfers count both sides.
- C.5 Two type vocabularies coalesced; filter options (asset_class) can't select fallback badges (property_type) — filter/badge mismatch.
- C.6 HQ pipe-key rendering. C.7 four provenance strings, one unprotected. C.8 "SPVs" mislabel. C.9 engagement header ≠ tab (derived vs derived+manual). C.10 0 vs "—" inconsistency in one row. C.11 route reimplements A10 with different membership. C.12 five type mismatches (incl. last_side 'owner' missing from union; 'merged' tier reachable by URL). **C.13 dead/broken: MergeGroupsModal calls retired /groups/search → 404; ConsolidateGroupsModal POST /groups → 405; GroupComparePage unreachable from nav.** C.14 omnisearch mixes GRP (inflated count subtitle) and AGRP rows into one list. C.15 "Portfolio Value" = purchase-price sum labeled assessed. C.16 per-group refresh endpoint rebuilds ALL groups. C.17 no .catch on browse/tabs.
