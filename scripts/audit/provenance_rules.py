"""The hand-curated half of the provenance audit.

Everything in here was established by reading the code, and every entry cites
the file:line that proves it. The introspection scripts supply counts; this
file supplies meaning. Keep the citations - a rule without one is a guess.

TIERS
-----
source      A source system stated it. RT HTML, GW HTML, OSM. Verbatim or
            losslessly normalised (case, whitespace, unit, padding).
derived     We computed it from a source fact by a repeatable rule, or an
            external service returned it for a source fact we sent. Geocode
            coordinates, parcel polygons, split name parts, legal keys.
            Deterministic given the same input. NOT a choice.
determined   We CHOSE. One of several candidates was picked, a conflict was
            resolved, a threshold was applied, or two differently-named things
            were merged. Reversible only if the losers were kept.
dead        Nothing writes it, or nothing reads it.

The line that matters: derived answers "what does this fact imply".
determined answers "which of these competing facts do I believe".
"""

# ---------------------------------------------------------------- stages

STAGES = [
    ("raw",       "Raw capture",   "Source HTML/JSON exactly as scraped. Never edited."),
    ("clean",     "Clean facts",   "One record per source record. Parsed, normalised, nothing chosen."),
    ("enrich",    "Enrichment",    "External lookups keyed on clean facts. Geocoder, AgMaps, PIP."),
    ("link",      "Linking",       "Identities minted and deduped; records joined to them."),
    ("determine", "Determination", "Choices, with the losers kept and the reason logged."),
    ("app",       "App",           "API + UI. Currently unplugged."),
]

# ------------------------------------------------------- table classification
#
# tier, stage, note. Tables absent from this map are reported as UNCLASSIFIED
# by classify.py rather than silently defaulted - an unknown table is a finding.

TABLES = {
    # ---- derived-from-clean, rebuilt by the compiler ----
    "properties":        ("determined", "determine", "One row per ARN. Address/owner/latest-sale all pick a winner. C10-C15."),
    "transactions":      ("determined", "determine", "Facts, EXCEPT the parcel_* block which is the resolver's choice. C1-C5."),
    "transaction_parties":     ("source", "clean", "Verbatim party names per side. contact_id/group_id columns are determined."),
    "transaction_mailing_addresses": ("source", "clean", "Verbatim mailing block per side."),
    "transaction_brokers":     ("source", "clean", ""),
    "transaction_broker_agents": ("source", "clean", ""),
    "contacts":          ("determined", "determine", "id keyed on first+last fingerprint. Merges distinct people. C18."),
    "groups":            ("determined", "determine", "STRIPS legal suffixes. Merges distinct registered entities. C17. DELETE."),
    "group_names":       ("determined", "determine", "Follows groups. DELETE."),
    "pois":              ("source", "clean", "OSM verbatim; .arn and .address are determined. C6."),
    "gw_assessments":    ("source", "clean", "GW verbatim per ARN."),
    "gw_sales_history":  ("source", "clean", "GW verbatim per transfer."),
    "entities":          ("derived", "link", "Fingerprint KEEPS legal suffixes - deliberately the opposite of groups. C19."),
    "entity_appearances": ("source", "link", "One row per sighting. Faithful. Splitting applied to owner_side only. C21."),

    # ---- spine ----
    "links":             ("source", "link", "MIXED TIER - source, derived and determined rows share one table with no tier column. THE GAP."),
    "link_rejects":      ("source", "link", "What was not minted and why. Keep."),
    "identity_address":  ("derived", "link", "Deduped address identities. lat/lng columns are enrichment. C30."),
    "identity_pin":      ("source", "link", ""),
    "identity_parcel":   ("derived", "enrich", "Geometry from the parcel cache. C29."),
    "identity_legal":    ("derived", "link", "Parsed legal keys, 3 dialects."),

    # ---- determination / analytics ----
    "property_holdings": ("determined", "determine", "570,289 rows. Read only for a count. C22-C23."),
    "transaction_credits": ("determined", "determine", "716,485 rows. Read only for a count."),
    "group_analytics":   ("determined", "determine", "hq_lat/hq_lng never bootstrapped. C27."),
    "party_atoms":       ("derived", "link", "1.09M rows. Debug routes only."),
    "party_fingerprints": ("derived", "link", "253K rows. Debug routes only."),
    "brand_registry":    ("determined", "determine", "is_curated is a judgement. C26."),
    "manual_owner_links": ("determined", "determine", "User override. C24. KEEP - this is real user work."),
    "group_facts":       ("determined", "determine", "Portfolio capture output."),
    "group_profile":     ("determined", "determine", ""),
    "manual_properties": ("source", "determine", "User-entered."),
    "group_merges":      ("determined", "determine", "USER-CREATED merges. 170 rows. KEEP - migrate, do not delete."),

    # ---- CRM / user data (never rebuilt) ----
    "deals": ("source", "app", "User."),
    "lists": ("source", "app", "User."),
    "list_members": ("source", "app", "User."),
    "contact_notes": ("source", "app", "User."),
    "group_notes": ("source", "app", "User."),
    "contact_phones": ("source", "clean", "From RT contact blocks. Not reachable via any FROM clause."),
    "contact_emails": ("source", "clean", "10 rows."),
    "sell_opportunities": ("source", "app", "User. 2 rows."),
    "buy_mandates": ("source", "app", "User."),
    "activities": ("source", "app", "User. 7 rows."),
    "issues": ("source", "app", "User."),
    "user_stars": ("source", "app", "User."),
    "contact_work_history": ("determined", "determine", "48 rows."),
    "contact_field_overrides": ("source", "app", "User override. KEEP."),
    "group_overrides": ("source", "app", "User override. 0 rows."),
    "group_field_overrides": ("source", "app", "User override. 0 rows."),
    "brand_overrides": ("source", "app", "User override."),
    "user_brand_favorites": ("source", "app", "User."),
    "labeling_sessions": ("source", "app", "User labelling."),
    "labeling_verdicts": ("source", "app", "User labelling. TRAINING DATA - keep."),
    "labeling_links": ("source", "app", ""),
    "labeling_seeds": ("source", "app", ""),
    "labeling_reviewed_index": ("derived", "app", "Written, never read."),

    # ---- system ----
    "users": ("source", "app", ""),
    "audit_log": ("source", "app", "54 rows, user_id never set."),
    "app_meta": ("source", "app", "ID counters. Compiler-internal. CRITICAL - do not drop."),
    "id_mappings": ("source", "app", "468,014 rows. Stable-ID anchor. CRITICAL - do not drop."),
    "asset_classes": ("source", "app", "Reference."),
    "tenant_categories": ("source", "app", "Reference."),
    "data_issues": ("derived", "app", ""),
    "ai_usage": ("derived", "app", "Written, never read."),

    # ---- dead ----
    "properties_fts":   ("dead", "app", "Rebuilt every compile, never queried. search.py uses LIKE."),
    "contacts_fts":     ("dead", "app", "Same."),
    "groups_fts":       ("dead", "app", "Same."),
    "transactions_fts": ("dead", "app", "Same."),
    "property_enrichment": ("dead", "app", "No writer."),
    "property_capture": ("dead", "app", "No writer, no reader."),
    "property_tenants": ("dead", "app", "No writer, no reader."),
    "adjudications":    ("dead", "app", "No writer, no reader."),
    "group_aliases":    ("dead", "app", "1 row. Written by capture, never read."),
    "group_match_keys": ("dead", "app", "7 rows. Capture-internal."),
    "group_contacts":   ("dead", "app", "0 rows."),
    "auto_groups":      ("dead", "determine", "118,193 rows. contacts.current_auto_group_id is 0-filled. DELETE."),

    # ---- discovery_v2 : the PREVIOUS attempt at a determination stage ----
    #
    # 13.2M rows of auto-grouping machinery that predates this restructure.
    # It is determination-stage work built before the fact layer was settled,
    # which is exactly the ordering problem we are fixing. Classified honestly
    # so the size of it is visible; none of it should be trusted as input.
    "discovery_evidence":      ("determined", "determine", "13,200,592 rows. Pairwise evidence behind auto-grouping."),
    "discovery_runs":          ("determined", "determine", ""),
    "discovery_cluster_names": ("determined", "determine", ""),
    "discovery_exclusions":    ("determined", "determine", ""),
    "discovery_ground_truth":  ("source", "determine", "Hand-labelled truth. KEEP - training data."),
    "atom_discovery_runs":     ("determined", "determine", ""),
    "candidate_clusters":      ("determined", "determine", ""),
    "operator_candidates":     ("determined", "determine", ""),
    "operator_candidate_sides":   ("determined", "determine", ""),
    "operator_candidate_anchors": ("determined", "determine", ""),
    "anchor_uniqueness":       ("derived", "determine", ""),
    "auto_group_members":      ("determined", "determine", "265,240 rows."),
    "auto_group_analytics":    ("determined", "determine", ""),
    "auto_group_anchors":      ("determined", "determine", ""),
    "auto_group_anchor_tenures": ("determined", "determine", ""),
    "auto_group_user_edits":   ("source", "determine", "4 rows of USER edits. KEEP."),
    "auto_group_merges":       ("source", "determine", "User. 0 rows."),
    "auto_group_overrides":    ("source", "determine", "User. 0 rows."),
    "auto_group_verdicts":     ("source", "determine", "User. 0 rows."),
    "auto_anchor_overrides":   ("source", "determine", "User. 0 rows."),
    "auto_conflict_flags":     ("determined", "determine", ""),
    "auto_contact_tenures":    ("determined", "determine", ""),
    "contact_brand_tenures":   ("determined", "determine", ""),
    "legacy_to_auto_group_map": ("determined", "determine", "136,267 rows. GRP_ -> AGRP_ bridge. DELETE with both."),
    "entity_alias_rulings":    ("source", "determine", "User rulings. 0 rows."),
    "_pending_tenures":        ("dead", "determine", "29,043 rows. Temp table left behind."),

    # ---- brand n-gram indexes : derived, deterministic, rebuildable ----
    "brand_token_index":        ("derived", "determine", ""),
    "brand_token_summary":      ("derived", "determine", ""),
    "brand_bigram_index":       ("derived", "determine", ""),
    "brand_bigram_summary":     ("derived", "determine", "Missing on a fresh DB - 3 discovery tests fail on it."),
    "brand_trigram_index":      ("derived", "determine", ""),
    "brand_trigram_summary":    ("derived", "determine", ""),
    "brand_fourgram_index":     ("derived", "determine", ""),
    "brand_fourgram_summary":   ("derived", "determine", ""),
    "brand_fivegram_index":     ("derived", "determine", ""),
    "brand_fivegram_summary":   ("derived", "determine", ""),
    "brand_long_phrase_index":  ("derived", "determine", ""),
    "brand_long_phrase_summary": ("derived", "determine", ""),
    "brand_stem":               ("derived", "determine", ""),
    "brand_stem_phrase_map":    ("derived", "determine", ""),
    "defining_brands":          ("source", "determine", "User-pinned brands. KEEP."),
    "industry_stopwords":       ("source", "determine", "Reference list."),

    # ---- aggregate summaries : derived, rebuildable ----
    "address_unit_summary":         ("derived", "determine", ""),
    "address_root_summary":         ("derived", "determine", ""),
    "address_base_summary":         ("derived", "determine", ""),
    "contact_fingerprint_summary":  ("derived", "determine", ""),
    "phone_summary":                ("derived", "determine", ""),

    # ---- reference / external ----
    "bond_yields":     ("source", "app", "External reference series."),
    "places":          ("source", "app", "Ontario place-name reference."),
    "organizations":   ("source", "app", "4 rows."),
    "org_memberships": ("source", "app", "284 rows."),
    "org_inbox":       ("source", "app", "0 rows."),
    "group_facts_fts": ("derived", "app", "The ONLY FTS table actually queried (search.py:83)."),
}

# ------------------------------------------------------- the determinations
#
# Every place the pipeline CHOOSES. This is the list that has to move out of
# the fact layer. `losers_kept` answers the only question that matters for
# auditability: if we change our mind, can we?

DETERMINATIONS = [
    # ---- id assignment ----
    dict(id="D-GRP", what="groups.id / normalized_name",
         choice="Strips legal suffixes, so 'Imperial Oil Inc', 'Imperial Oil Ltd' and "
                "'Imperial Oil Limited' become ONE id.",
         where="cleo/compiler/reconciler.py:159-167",
         losers_kept=False,
         note="Directly contradicts entities.fingerprint, which keeps suffixes on "
              "purpose. Two ID systems, opposite answers, same question. 158,081 ENT_ "
              "vs 138,494 GRP_."),
    dict(id="D-AGRP", what="auto_groups / contacts.current_auto_group_id",
         choice="Auto-grouping from discovery_v2.",
         where="cleo/discovery_v2/legacy_map.py:63",
         losers_kept=False,
         note="118,193 rows; the pointer column is 0-filled. Dead determination."),
    dict(id="D-CON", what="contacts.id / name_fingerprint",
         choice="Keyed on UPPERCASE first+last only. Every 'Michael Hutchinson' in "
                "Ontario is one person.",
         where="cleo/compiler/reconciler.py",
         losers_kept=False,
         note="Demonstrated: CON_03685 spans Aylmer (Elgin) and Stratford (Huron) "
              "with unrelated companies."),
    dict(id="D-ENT", what="entities.canonical_name",
         choice="Most frequent raw spelling wins.",
         where="cleo/compiler/entities.py:276",
         losers_kept=True, note="All spellings survive in entity_appearances.raw_name."),

    # ---- parcel resolution ----
    dict(id="D-PARCEL", what="transactions.arn / property_id / properties.arn",
         choice="Six-priority ladder picks ONE ARN: OSM coords > ARN==geocode > "
                "consensus(>=2) > PointAddress(score>=90) > StreetAddress > ARN.",
         where="cleo/resolver/chain.py:334-427",
         losers_kept=True,
         note="Losers survive in determination/rt/*.json signals[] and as "
              "candidate_parcel links. RT79077: 5 ARNs, 1 chosen."),
    dict(id="D-500M", what="transactions.arn (silent unresolve)",
         choice="A stated ARN more than 500m from the geocode is DISCARDED entirely.",
         where="cleo/resolver/chain.py:406-419",
         losers_kept=True, note="reason='arn_too_far_{n}m'. Threshold is arbitrary."),
    dict(id="D-CONF", what="transactions.parcel_confidence / links.confidence",
         choice="Hardcoded score per method, plus -0.15 street penalty, +0.05 PIP bonus.",
         where="cleo/resolver/types.py:209-224",
         losers_kept=True, note="Method name is retained, so the score is recomputable."),
    dict(id="D-TIER", what="transactions.parcel_tier",
         choice="verified / probable / review from loc_name + field_match + containment.",
         where="cleo/resolver/verify.py:92-105",
         losers_kept=True,
         note="field_match is broken: adapter passes city='' because RT components "
              "has no city key, so the city arm never runs. 2,777 of 6,000 read 0."),
    dict(id="D-POSTAL", what="geocode candidate filtering",
         choice="Postal-level geocodes discarded outright.",
         where="cleo/resolver/chain.py:179-181", losers_kept=False),

    # ---- record selection ----
    dict(id="D-DEDUP1", what="which duplicate RT record survives",
         choice="Weighted score: join_verified +10, detail +5, export +3, city agree +2.",
         where="engines/rt/dedup.py:35-68",
         losers_kept=False,
         note="BUG: bonus terms reference export keys 'postal_code' and 'sale_price' "
              "which do not exist (parser emits 'postcode'/'consid'). Two of four "
              "terms can never fire. Ties break on filename order."),
    dict(id="D-DEDUP2", what="which duplicate survives at compile (second, different scoring)",
         choice="ARN present +5, parcel_link resolved +5.",
         where="engines/rt/compile.py:57-95, :310-314",
         losers_kept=False,
         note="Reads the parcel_link to pick the winner, then throws it away (:319)."),
    dict(id="D-GWPIN", what="which GW capture survives per PIN",
         choice="Newest capture timestamp wins; older captures discarded.",
         where="engines/gw/parse.py:265-267", losers_kept=False,
         note="gw_id is positional and renumbers on re-parse - it is the PK of "
              "gw_assessments and gw_sales_history."),

    # ---- conflict resolution between renderings ----
    dict(id="D-OWNER", what="owners.parties / owner.name / properties.current_owner_name",
         choice="Registry rendering is canonical over MPAC and summary.",
         where="engines/gw/compile.py:190-193",
         losers_kept=True,
         note="All three renderings survive in owners.renderings[] and as separate "
              "party_gw_owner* roles. BUT the DB's properties.current_owner_name is "
              "written from the LEGACY owner.name, which is the MPAC rendering - so "
              "clean-data says registry is canonical and the DB disagrees."),
    dict(id="D-AGREE", what="owners.registry_mpac_agree",
         choice="Exact uppercase string equality, no punctuation normalisation.",
         where="engines/gw/compile.py:195-206", losers_kept=True,
         note="False on 807 of 1,035 records but only 80 are real disagreements. "
              "452 differ by punctuation alone. ~85% false-positive."),
    dict(id="D-ADDR1", what="GW primary address",
         choice="First assessment with a street wins.",
         where="engines/gw/normalize.py:341-349", losers_kept=True),
    dict(id="D-ADDRDEDUP", what="GW addresses[] dedup",
         choice="Fingerprint (display_street, display_city); FIRST writer wins, and "
                "collection order is mpac, summary, registry.",
         where="engines/gw/normalize.py:306-336", losers_kept=False,
         note="gw_registry survives on 2 of 1,035 records because it usually "
              "duplicates gw_summary text."),
    dict(id="D-PARTYADDR", what="RT party mailing address",
         choice="First geocodable line wins; the rest become 'supplementary' and "
                "contribute only a suite or a PO-box fragment.",
         where="engines/rt/address_normalizer/run.py:137-169", losers_kept=True,
         note="original_lines[] retains everything."),
    dict(id="D-LATEST", what="properties.display_address / city / most_recent_*",
         choice="Latest sale date wins.",
         where="cleo/compiler/writer.py", losers_kept=True),
    dict(id="D-SRC", what="properties.most_recent_sale_source",
         choice="RT vs GW conflict resolution.",
         where="cleo/compiler/writer.py", losers_kept=True),
    dict(id="D-GWFILL", what="properties.* GW gap-fill",
         choice="Gap-fill vs clobber policy per column.",
         where="cleo/compiler/writer.py:1177,:1220", losers_kept=True,
         note="land_size_sqft gap-fills from MPAC site_area only, so the 828 records "
              "that have site.land_area_sqft but no MPAC value get nothing."),

    # ---- parsing choices ----
    dict(id="D-SPLIT", what="entity_appearances party splitting",
         choice="Split applied to owner_side and GW owner buckets ONLY; a comma "
                "split is rejected unless every piece stands alone as a party.",
         where="cleo/parties/split.py:143-194, cleo/compiler/entities.py:126-135",
         losers_kept=True,
         note="Gap: 'INCORPORATED' is not in the suffix list, so 'MIKE HUTCHINSON "
              "PROPERTIES INCORPORATED, THE TDL GROUP LTD' stays fused as one ENT_."),
    dict(id="D-LEGALSTAT", what="site.legal_parse_status",
         choice="Overridden to 'parsed' if the site-level parse failed but an "
                "address-line parse produced keys.",
         where="engines/rt/compile.py:129-146", losers_kept=True),
    dict(id="D-GEOSTR", what="property.addresses[].geocode_string",
         choice="For a multi-number address, the FIRST individual number is sent to "
                "the geocoder, not the combined range.",
         where="engines/rt/address_normalizer/run.py:65-76", losers_kept=True,
         note="This mismatch is what breaks field_match downstream."),
    dict(id="D-GROUPROLE", what="property.addresses[].group_role",
         choice="name vs label decided solely by whether a non-street_name_only line "
                "follows.",
         where="engines/rt/address_normalizer/group.py:48-73", losers_kept=True),
    dict(id="D-TRAVERSE", what="traverse.related_sources()",
         choice="Hardcodes LOCATION_ROLES; every other role is unwalkable.",
         where="cleo/spine/traverse.py:67", losers_kept=True,
         note="A determination living in the QUERY layer. Correct for parcels, wrong "
              "as a global rule - it is why a shared mailing address cannot be "
              "traversed even though the link exists."),
    dict(id="D-POIADDR", what="pois.address / address_source",
         choice="Synthesised score on reverse geocode.", where="", losers_kept=False),
    dict(id="D-ASSET", what="properties.asset_class", choice="Classification rules.",
         where="cleo/compiler/writer.py", losers_kept=False,
         note="asset_subclass is 0/86,132 - indexed, selected and filtered, never written."),
]

# ------------------------------------------------- known fact-layer defects
#
# Not determinations - straight losses or mislabels found during the trace.

DEFECTS = [
    dict(id="F-SITEAREA", severity="high",
         what="GW MPAC site_area silently dropped for 840 of 1,035 records",
         where="engines/gw/normalize.py:233-238",
         detail="The regex accepts only 'F' (sqft) and 'M' (sqm). GW writes acres as "
                "'0.45A' and hectares as '#H'. 807 A + 7 H + 26 N/A are dropped AND "
                "the raw string is not preserved anywhere. Violates the CLAUDE.md "
                "rule that a stated field is never silently dropped."),
    dict(id="F-GWCITY", severity="high",
         what="GW summary/registry addresses fuse the city into the street",
         where="engines/gw/normalize.py:306-336",
         detail="_collect passes municipality='' for gw_summary and gw_registry, and "
                "parse_mpac_address uses municipality as the only split anchor. "
                "'19081 HIGHWAY 48, MOUNT ALBERT' becomes street='Highway 48, Mount "
                "Albert', city=''. Its search_keys can never match an RT key."),
    dict(id="F-GWWATCHER", severity="high",
         what="engines/gw/watcher.py is broken against the current compile_record",
         where="engines/gw/watcher.py:194-196, :217",
         detail="compile_record returns a (record, determination) tuple since "
                "compile.py:388; the watcher json.dumps the TUPLE into clean-data/gw/. "
                "It also reads record['parcel'], which no longer exists, so its whole "
                "incremental DB block is dead."),
    dict(id="F-FIELDMATCH", severity="high",
         what="parcel field_match city arm never runs",
         where="engines/rt/parcel_resolver/adapter.py:78-81",
         detail="components.get('city') and .get('postal') are always '' because RT "
                "components has exactly six keys. Demotes verified -> probable. "
                "2,777 of 6,000 sampled links read field_match=0."),
    dict(id="F-DEDUPKEYS", severity="medium",
         what="RT dedup scoring references export keys that do not exist",
         where="engines/rt/dedup.py:64, :87",
         detail="'postal_code' and 'sale_price' vs the parser's 'postcode'/'consid'. "
                "Postal richness is not actually a tiebreaker and price collisions "
                "are never detected."),
    dict(id="F-UNITLINE", severity="medium",
         what="A bare 'UNIT 15' line is mangled into street_name='5', suite='1'",
         where="cleo/address/decompose.py:263-271",
         detail="The classifier attached unit lines to the address above "
                "(header.py:103-107); normalize discards that grouping and processes "
                "per line (run.py:41-46)."),
    dict(id="F-GWTYPE", severity="medium",
         what="GW property.addresses[].type is hardcoded 'street_address'",
         where="engines/gw/compile.py:255",
         detail="classify_address_type() exists and would return po_box / "
                "rural_route / street_name_only. A record can read "
                "type='street_address' with geocodable=false."),
    dict(id="F-PARCELRESOLVED", severity="medium",
         what="gw_assessments.parcel_resolved is always 0",
         where="cleo/compiler/writer.py:1287",
         detail="Reads quality.parcel_resolved; compile.py:358-363 never emits it."),
    dict(id="F-FTS", severity="medium",
         what="Four FTS5 tables rebuilt on every compile and never queried",
         where="cleo/compiler/writer.py:1446-1452 vs cleo/web/routes/search.py:25-60",
         detail="search.py uses LIKE %q%. Only group_facts_fts is actually queried."),
    dict(id="F-GWADAPTER", severity="medium",
         what="GW does not use the unified resolver despite CLAUDE.md saying it does",
         where="engines/gw/adapter.py, CLAUDE.md:215",
         detail="adapter.py is imported only by a test. Production GW resolution is "
                "engines/gw/resolve_parcels.py, which implements 2 of the 5 steps its "
                "own docstring advertises."),
    dict(id="F-LEGALNAME", severity="low",
         what="GW legal description names are inverted",
         where="engines/gw/compile.py:270-273, :294-296",
         detail="site.legal_description holds the ASSESSMENT-roll text; the "
                "authoritative REGISTRY text carries the _registry suffix."),
    dict(id="F-ARNDISPLAY", severity="low",
         what="GW site.arn.original/display hold the 20-digit api form",
         where="engines/gw/compile.py:280",
         detail="_identifier called without raw_display, so GW's actual 15-digit "
                "rendering survives only at assessments[].arn."),
    dict(id="F-LEGACYDUP", severity="low",
         what="site.pin_api_format / site.arn_api_format duplicate the objects",
         where="engines/gw/compile.py:282-283", detail="Pre-2026-08-06 consumers."),
    dict(id="F-LOTDUP", severity="low",
         what="lot.area_sqft duplicates site.land_area_sqft",
         where="engines/gw/compile.py:287, :315", detail="Same variable, two names."),
    dict(id="F-PARTYGEO", severity="low",
         what="RT party mailing geocode_string is computed and never used",
         where="engines/rt/parcel_resolver/adapter.py:63-65",
         detail="Only property.addresses are ever sent to the resolver."),
    dict(id="F-CONTRACT", severity="low",
         what="docs/clean-record-contract.md is stale on three points",
         where="docs/clean-record-contract.md:38,51,156",
         detail="Says GW has one address (now up to 7), that GW arn is a string (now "
                "an object), and that site.arn is not yet unified (it is)."),
]

# --------------------------------------------- fields the fact layer loses
# Consolidated from the RT and GW traces. stage -> list of (where, what).

DROPS = {
    "rt": [
        ("run_pipeline.py:146-153", "Detail files with no RT ID produce no record at all."),
        ("assembler.py:90-120", "A failed export join drops postcode, municipality, region, pin, rollno."),
        ("assembler.py:29-30", "Join verification passes when either side is empty."),
        ("dedup.py:222-225", "Losing duplicates are never copied forward."),
        ("classify.py:52-60", "A phone present on both party and contact lines is discarded."),
        ("contacts.py:476-500", "Second postal/city/province/country/care_of in a block is overwritten."),
        ("run.py:41-46", "The classifier's address grouping is discarded; each line becomes its own address."),
        ("expand.py:112-117", "A dash range yields only its endpoints - 69-71 never generates 70."),
        ("expand.py:191-194", "Anything not street_address gets geocode_string=None and is invisible to the resolver."),
        ("run.py:229-236", "Property addresses with duplicate raw text are collapsed."),
        ("compile.py:243", "A record missing from classified/ or addresses/ never reaches clean-data."),
        ("compile.py:148-229", "classified.results, all of classified.export except bldg, and seller/buyer.other_lines are not emitted."),
        ("determine.py:122-125", "Backfilled records get signals=[], indistinguishable from a real empty set."),
    ],
    "gw": [
        ("parse.py (never read)", "~30 HTML ids never parsed: previous assessed value, appeal date, MPAC property type, unit number, site variance, driveway/garage/water/sanitation, abut/proximity/onsite/waterfront details, phased-in assessment by year, tax estimate."),
        ("parse.py (never read)", "reg-ls-* : the PRECISE lot area, perimeter, side-length measurements, and Lot Measurement Accuracy flag. The pipeline uses the rounded sum-lotsize-* instead."),
        ("parse.py (never read)", "ps-* : registered plan table, easements count, property history (splits/consolidations)."),
        ("parse.py:265-267", "Older captures for the same PIN are discarded."),
        ("normalize.py:233-238", "MPAC site_area: 840 of 1,035 dropped, raw string not preserved."),
        ("normalize.py:406-407", "frontage/depth raw strings and units replaced by floats. 12 records carry miles as _ft."),
        ("compile.py (no key)", "normalized.assessments[].property_address is absent from clean assessments[]."),
        ("compile.py:156-161", "Registry legal part_count is computed then discarded."),
        ("writer.py:1128-1333", "owners, last_sale, owner_mailing, all of site.*, lot.*, property.region/components/search_keys/addresses[], assessments[].legal_*, sales_history[].pins_transferred_together, quality.issues never reach the DB."),
    ],
}
