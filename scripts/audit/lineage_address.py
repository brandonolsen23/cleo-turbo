"""The address lineage: every hop an address takes, from raw HTML to the app.

One entry per transform. `out` is the exact field path produced. `decisions`
are the places that hop CHOOSES something. Every citation is file:line.

This is the trace to read when you want to know why an address looks the way
it does, or which gate a fix belongs in.
"""

# stage keys match provenance_rules.STAGES

RT = [
    dict(stage="raw", tier="source", module="raw-data/rt/pages/{Region}/{type}/p{NNN}/",
         title="Scraped HTML + export row",
         inp="—",
         out=["detail_NNN.html  <strong id='address'>",
              "export.json[i].address", "export.json[i].postcode",
              "results.html row"],
         decisions=[],
         note="Three independent statements of the same address per record."),

    dict(stage="clean", tier="source", module="engines/rt/parsers/detail.py:125",
         title="Parse the detail page",
         inp="detail_NNN.html",
         out=["detail.header.address_lines[]", "detail.header.city_region",
              "detail.transferor/transferee.contact_lines[]"],
         decisions=[],
         note="Property address split on <br />. Party mailing block split on the <em> trade-name tag."),

    dict(stage="clean", tier="determined", module="engines/rt/assembler.py:22-120",
         title="Join detail to the export row",
         inp="detail.header.address_lines[0] + export.address",
         out=["assembled.export.postcode", "assembled.join_verified"],
         decisions=[
             ("Positional join first; if the export address is blank the row is treated as missing",
              "run_pipeline.py:110-116"),
             ("Fallback re-join: address+price+date, then address+price only",
              "assembler.py:90-120"),
             ("Match test is prefix/substring on the FIRST address line only",
              "assembler.py:22-36"),
             ("Missing data returns True — an absent export counts as verified",
              "assembler.py:29-30"),
         ],
         note="THE POSTAL CODE ONLY EXISTS HERE. The detail page never carries one. "
              "A failed join silently drops postcode, municipality, region, pin, rollno."),

    dict(stage="clean", tier="determined", module="engines/rt/dedup.py:35-68",
         title="Pick which duplicate RT record survives",
         inp="all assembled copies of one RT id",
         out=["pipeline/deduped/{winner}"],
         decisions=[
             ("Weighted score: join_verified +10, detail +5, export +3, city agree +2",
              "dedup.py:35-68"),
             ("Ties break on filename sort order", "dedup.py:207"),
         ],
         note="BUG F-DEDUPKEYS: two of the four export bonus terms reference keys "
              "('postal_code','sale_price') the parser never emits ('postcode','consid'), "
              "so postal richness is not actually a tiebreaker. Losers are never copied forward."),

    dict(stage="clean", tier="derived", module="engines/rt/classifier/header.py:69-170",
         title="Classify each address line",
         inp="detail.header.address_lines[]",
         out=["header.address_entries[].lines[]", "header.address_entries[].type",
              "header.city", "header.region"],
         decisions=[
             ("First-match ladder: range > numbered > unit/suite > legal > highway > "
              "qualifier > street_name > name_only", "header.py:139-170"),
             ("A unit/suite line is attached to the address ABOVE it", "header.py:103-113"),
         ],
         note="The unit-attaches-to-address grouping is DISCARDED at the next hop."),

    dict(stage="clean", tier="derived", module="engines/rt/classifier/contacts.py:107-520",
         title="Classify the party mailing block (4 layers, 40+ rules)",
         inp="detail.transferor/transferee.contact_lines[]",
         out=["seller.address.lines[]", "seller.address.city", "seller.address.province",
              "seller.address.postal", "seller.address.country",
              "seller.care_of", "seller.law_firms[]", "seller.companies[]", "seller.contacts[]"],
         decisions=[
             ("city/province checked BEFORE corporate suffix — a comma plus a known "
              "province beats a coincidental 'CO' match", "contacts.py:262-296"),
             ("c/o sub-classified to address / law_firm / company / person; defaults to company",
              "contacts.py:194-219"),
             ("postal/city/province/country/care_of are ASSIGNMENTS — last one wins",
              "contacts.py:476-500"),
         ],
         note="seller.contacts[] is where {'name':'Michael Hutchinson','title':'attn'} lives. "
              "This is the person↔company edge, and it never reaches the spine."),

    dict(stage="clean", tier="derived", module="cleo/address/decompose.py (11 steps)",
         title="Decompose into components",
         inp="one address line",
         out=["components.street_number", "components.street_name",
              "components.street_suffix", "components.street_direction",
              "components.suite_type", "components.suite_number", "components.special_type"],
         decisions=[
             ("PO Box / RR / CONC / LOT / PLAN short-circuit everything as special_type",
              "decompose.py:87-91, 226-243"),
             ("Dash: letter or fewer left digits => unit; equal/more => range",
              "decompose.py:293-305"),
             ("'The West Mall' keeps West in the name", "decompose.py:114-119"),
             ("Embedded-suffix last resort DISCARDS all trailing text",
              "decompose.py:420-445"),
         ],
         note="F-UNITLINE: a bare 'UNIT 15' line becomes street_name='5', suite_number='1'."),

    dict(stage="clean", tier="derived", module="engines/rt/address_normalizer/expand.py",
         title="Build search keys, variations, geocode string",
         inp="components",
         out=["search_keys[]", "variations[].display", "variations[].search_key",
              "variations[].geocode_string", "geocode_string", "geocodable"],
         decisions=[
             ("Only street_address is geocodable; number-without-name and "
              "name-without-number are not", "expand.py:172-194"),
             ("A dash range yields only its two ENDPOINTS — 69-71 never generates 70",
              "expand.py:112-123"),
             ("The suite is deliberately excluded from the geocode string",
              "expand.py:148-163"),
             ("special_type lines get exactly ONE search key and no component keys",
              "expand.py:21-26"),
         ],
         note="search_keys[0] is what becomes the spine address identity key."),

    dict(stage="clean", tier="determined", module="engines/rt/address_normalizer/run.py:58-76",
         title="Stamp the export postal onto every line, pick the geocode string",
         inp="components + export.postcode",
         out=["property.addresses[].geocode_string", "property.postal_from_export"],
         decisions=[
             ("ONE export postal is applied to EVERY property address line, even when "
              "they are different streets", "run.py:220, 58-76"),
             ("Province is hardcoded 'Ontario' for property addresses", "run.py:61,74"),
             ("For a multi-number address the FIRST INDIVIDUAL number is sent to the "
              "geocoder, not the combined range", "run.py:65-76"),
         ],
         note="D-GEOSTR. RT100139: '515,517,525 Princess Ave' and '161 Ridout St' both "
              "get N6B 2B7. The display/geocode mismatch is what breaks field_match later."),

    dict(stage="clean", tier="determined", module="engines/rt/address_normalizer/run.py:137-169",
         title="Collapse the party mailing block to ONE address",
         inp="all mailing lines",
         out=["seller.address.display", "seller.address.original_lines[]"],
         decisions=[
             ("First geocodable line wins; the rest become 'supplementary'", "run.py:137-158"),
             ("Supplementary lines contribute only a suite or a PO-box display fragment",
              "run.py:160-169"),
         ],
         note="A second street address in a mailing block is lost except in original_lines[]."),

    dict(stage="enrich", tier="derived", module="engines/rt/parcel_resolver/ontario_geocoder.py",
         title="Geocode via the Ontario Address Locator",
         inp="property.addresses[].geocode_string  (+ every variation)",
         out=["clean-data/geocodes/{sha1}.json → lat, lng, score, addr_type, "
              "loc_name, match_addr, Comp_score (44 attributes)"],
         decisions=[("Postal-level geocodes are discarded", "cleo/resolver/chain.py:179-181")],
         note="116,145 cached. Keyed on a sha1 of the canonical query string, so the "
              "EXACT geocode_string is the cache key — rebuilding it from city+normalized "
              "misses 96% of the time. PARTY addresses are never geocoded "
              "(adapter.py:63 reads property.addresses only)."),

    dict(stage="enrich", tier="derived", module="engines/rt/parcel_resolver/agmaps.py",
         title="Fetch the parcel polygon",
         inp="ARN (stated or from a geocode point query)",
         out=["clean-data/parcels/{ARN20}.json → geometry, centroid, attributes"],
         decisions=[],
         note="125,674 cached. The ONLY source of geometry in the system."),

    dict(stage="enrich", tier="derived", module="cleo/resolver/pip.py",
         title="Point-in-polygon verification",
         inp="geocode lat/lng + parcel geometry",
         out=["containment", "pip_verified"],
         decisions=[("PIP failure is a FLAG, not a veto", "chain.py:452-454")],
         note="Local, zero API calls."),

    dict(stage="determine", tier="determined", module="cleo/resolver/chain.py:334-427",
         title="CHOOSE the parcel  ← the biggest determination in the system",
         inp="stated ARN + stated PIN + all geocode results + OSM coords",
         out=["engines/rt/pipeline/parcel_links/*.json → resolved_arn, method, "
              "confidence, signals[]", "determination/rt/*.json"],
         decisions=[
             ("Six-priority ladder: OSM coords > ARN==geocode > consensus(>=2) > "
              "PointAddress(score>=90) > StreetAddress > ARN", "chain.py:334-427"),
             ("Consensus needs >= 2 identical ARNs", "chain.py:353, 494-511"),
             ("A stated ARN more than 500m from the geocode is DISCARDED",
              "chain.py:406-419"),
             ("Confidence is a hardcoded table per method, -0.15 street, +0.05 PIP",
              "cleo/resolver/types.py:209-224"),
             ("Tier verified/probable/review from loc_name + field_match + containment",
              "cleo/resolver/verify.py:92-105"),
         ],
         note="D-PARCEL. Losers ARE kept in signals[]. F-FIELDMATCH: the adapter passes "
              "city='' because RT components has no city key, so the city arm of "
              "field_match never runs and 2,777 of 6,000 sampled links read 0, demoting "
              "verified to probable."),

    dict(stage="clean", tier="source", module="engines/rt/compile.py:163-229",
         title="Write the clean record",
         inp="classified + addresses",
         out=["clean-data/rt/{RT_ID}.json",
              "property.addresses[].group_role", "property.addresses[].group_index",
              "property.addresses[].legal_keys[]", "property.address_groups[]"],
         decisions=[
             ("A second, DIFFERENT dedup scoring runs here as a safety net",
              "compile.py:57-95, 310-314"),
             ("group_role name vs label decided only by whether a non-street_name_only "
              "line follows", "address_normalizer/group.py:48-73"),
         ],
         note="Parcel resolution was deliberately REMOVED from the clean record (D9) and "
              "moved to determination/rt/. Also dropped here: classified.results (all of it), "
              "classified.export except bldg, seller/buyer.other_lines[]."),

    dict(stage="link", tier="derived", module="cleo/spine/keys.py:75-117",
         title="Mint the address identity",
         inp="property.addresses[].search_keys[0] + city",
         out=["identity_address.address_key  ('MISSISSAUGA|2825 eglinton avenue west')"],
         decisions=[
             ("Only search_keys[0] is used — the full key with suffix", "keys.py"),
             ("City is baked into the key string on purpose", "keys.py"),
         ],
         note="An empty search_keys means no identity is minted; the line is recorded "
              "in link_rejects instead so a missing identity always means 'we never "
              "looked', never 'we dropped it'."),

    dict(stage="link", tier="source", module="cleo/spine/build.py:277-340",
         title="Link the record to the identity",
         inp="clean-data/rt + identity keys",
         out=["links(source_id, identity_type, identity_key, role, method, evidence_json)"],
         decisions=[],
         note="role separates property_address from mailing_address_buyer/seller. "
              "20,733 addresses are BOTH on different records — only role can tell them apart."),

    dict(stage="link", tier="determined", module="cleo/spine/traverse.py:67",
         title="Traverse",
         inp="links",
         out=["related_sources()", "parcels_for_source()"],
         decisions=[("Hardcodes LOCATION_ROLES; every other role is unwalkable",
                     "traverse.py:67")],
         note="D-TRAVERSE. A determination living in the QUERY layer. Correct for "
              "parcels, wrong as a global rule — it is why a shared mailing address "
              "cannot be traversed even though the link is recorded."),
]

GW = [
    dict(stage="raw", tier="source", module="~/Downloads/GeoWarehouse/gw-ingest-data/",
         title="Captured HTML",
         inp="—",
         out=["geowarehouse-{ISO}.html"],
         decisions=[("Filename prefix filter only", "engines/gw/ingest.py:37-39")],
         note="GW states the address in THREE places."),

    dict(stage="clean", tier="source", module="engines/gw/parse.py:59-105",
         title="Parse by Angular element id",
         inp="the HTML",
         out=["summary.address            (id sum-h1-address)",
              "registry.gw_address        (id reg-gw-address)",
              "assessments[].property_address (id ss-msap-pa-{arn})",
              "assessments[].municipality (id ss-msap-muni-{arn})",
              "assessments[].owner_mailing_address (id ss-msap-oma-{arn})"],
         decisions=[("Newest capture per PIN wins; older captures discarded",
                     "parse.py:265-267")],
         note="~30 further ids are NEVER read, including reg-ls-measurements (side "
              "lengths) and reg-ls-lma (Lot Measurement Accuracy). gw_id is positional "
              "and RENUMBERS on re-parse — and it is the PK of gw_assessments."),

    dict(stage="clean", tier="determined", module="engines/gw/normalize.py:306-336",
         title="Collect the three addresses into addresses[]",
         inp="all three address statements",
         out=["addresses[].source_field  (gw_mpac | gw_summary | gw_registry)",
              "addresses[].display_street", "addresses[].display_city",
              "addresses[].search_keys[]", "addresses[].geocode_string"],
         decisions=[
             ("Collection order is mpac, summary, registry — FIRST writer wins the dedup",
              "normalize.py:332-336"),
             ("Dedup fingerprint is (display_street, display_city)", "normalize.py:314-317"),
             ("'ADDRESS NOT AVAILABLE' / 'N/A' filtered", "normalize.py:309-310"),
         ],
         note="F-GWCITY: _collect passes municipality='' for summary and registry, and "
              "parse_mpac_address uses municipality as the ONLY split anchor. "
              "'19081 HIGHWAY 48, MOUNT ALBERT' becomes street='Highway 48, Mount Albert', "
              "city='' — its search keys can never match an RT key. Measured: gw_mpac 1,030, "
              "gw_summary 960, gw_registry 2 of 1,035."),

    dict(stage="clean", tier="derived", module="engines/gw/normalize.py:109-194",
         title="Parse the owner mailing address",
         inp="assessments[0].owner_mailing_address  (one flat run)",
         out=["owner_mailing.street", "owner_mailing.city", "owner_mailing.province",
              "owner_mailing.postal_code", "owner_mailing.search_keys[]"],
         decisions=[
             ("Postal off the end, then province, then split on the LAST street-type token",
              "normalize.py:122-167"),
             ("Only the FIRST assessment with a mailing address is used",
              "normalize.py:443-446"),
             ("No street type => last token is the city", "normalize.py:168-171"),
         ],
         note="Anchoring forward on the street-type token rather than scanning backwards "
              "is deliberate: backward scanning turned '700 LAWRENCE AVE W NORTH YORK' "
              "into city='York'. 1,000 of 1,035 filled. This is the SPV signal — "
              "101 Spruce St Aylmer links GW00324 to RT186998."),

    dict(stage="clean", tier="determined", module="engines/gw/normalize.py:341-349",
         title="Pick the primary address",
         inp="assessments[]",
         out=["address.display_street → property.display_address"],
         decisions=[("First assessment with a street wins", "normalize.py:341-349")],
         note="23 of 1,035 records have multiple ARNs."),

    dict(stage="enrich", tier="derived", module="engines/gw/resolve_parcels.py:40-53",
         title="Fetch the parcel by stated ARN",
         inp="assessments[].arn_api",
         out=["engines/gw/pipeline/parcel_links/{GW_ID}.json → resolutions[]"],
         decisions=[
             ("All-zero ARN rejected before any lookup", "resolve_parcels.py:40-41"),
             ("Cache, then API, then nothing", "resolve_parcels.py:46-53"),
             ("A parcel returned WITHOUT geometry is discarded with no record",
              "resolve_parcels.py:46-53"),
             ("Any existing output file is never revisited, even a previous miss",
              "resolve_parcels.py:68"),
         ],
         note="F-GWADAPTER: the docstring advertises a 5-step chain; 2 are implemented. "
              "engines/gw/adapter.py — documented in CLAUDE.md as THE bridge to the "
              "unified resolver — is imported only by a test. GW does not use the "
              "unified resolver."),

    dict(stage="clean", tier="source", module="engines/gw/compile.py:216-259",
         title="Write the clean record + determination sidecar",
         inp="parsed + normalized + parcel_links",
         out=["clean-data/gw/{GW_ID}.json",
              "clean-data/gw-parcel-links/{GW_ID}.json"],
         decisions=[
             ("Registry rendering is canonical for owners", "compile.py:190-193"),
             ("addresses[].type hardcoded 'street_address'", "compile.py:255"),
         ],
         note="Determination correctly split out (D9). But F-GWTYPE: type is hardcoded "
              "while geocodable is computed, so a record can read type='street_address', "
              "geocodable=false. And F-GWWATCHER: watcher.py writes the (record, "
              "determination) TUPLE into clean-data/gw/."),

    dict(stage="link", tier="derived", module="cleo/spine/build.py:381-470",
         title="Mint identities and link",
         inp="property.addresses[].search_keys + city",
         out=["identity_address", "links(role=gw_address | mailing_address_owner | "
              "gw_parcel | gw_pin | legal_part)"],
         decisions=[("Entries with no keys or no city are silently skipped",
                     "build.py:406-407")],
         note="GW and RT now key identically for the same building — that unification "
              "is what makes cross-source recall work at all."),
]

# What NEVER makes it out of clean-data into the DB, per source.
NOT_IN_DB = {
    "gw": ["owners (all three renderings)", "last_sale.{date,amount,party_to}",
           "owner_mailing (the whole block)", "site.* (every field)", "lot.*",
           "property.{region,components,search_keys,variations,addresses[]}",
           "assessments[].legal_*", "sales_history[].pins_transferred_together",
           "quality.issues[]"],
    "rt": ["the parcel_link (moved to determination/ by design)",
           "seller/buyer.other_lines[]", "classified.results", "classified.export except bldg"],
}
