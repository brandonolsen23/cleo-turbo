"""
Link roles and evidence tiers.

`role` answers "what did the source assert about this identity". It is the
column that keeps "sold this" and "mails from here" from collapsing into each
other, which is the single most important correctness rule in the spine.

Why it matters, measured on the RT corpus:

    20,733 addresses are BOTH a mailing address on one transaction
    AND the property that sold on another.

The address string cannot tell you which is which. Only role can. And the
consequence of getting it wrong is not subtle — mailing addresses cluster on
office towers:

    330 University Avenue   525 transactions
    161 Bay Street          489
    1700 Langstaff Road     474
    40 King Street West     429

278 addresses are shared by 50+ transactions. If mailing links were traversable
as property links, 161 Bay Street would become a hub joining 489 unrelated
deals, and everything reachable from one would look connected to all of them.
"""

# ------------------------------------------------------------------ roles

# The land the transaction is about.
PROPERTY_ADDRESS = "property_address"
ADDRESS_VARIANT = "address_variant"

# Identifiers stated on the source record.
SITE_PIN = "site_pin"
SITE_ARN = "site_arn"
LEGAL_PART = "legal_part"

# Parcel resolution outcomes.
RESOLVED_PARCEL = "resolved_parcel"
CANDIDATE_PARCEL = "candidate_parcel"

# Where a party's mail goes. NOT the land.
MAILING_ADDRESS_BUYER = "mailing_address_buyer"
MAILING_ADDRESS_SELLER = "mailing_address_seller"
# GW's current-owner mailing address — the corporate/HQ address. Same rule:
# useful for finding companies that share a head office, never a way to a
# parcel.
MAILING_ADDRESS_OWNER = "mailing_address_owner"

# OSM point of interest position.
POI_LOCATED_AT = "poi_located_at"

# GW assertions.
GW_PIN = "gw_pin"
GW_PARCEL = "gw_parcel"
GW_ADDRESS = "gw_address"

# ------------------------------------------------------------ party roles
#
# Every bucket in entity_appearances becomes a party_* role on the spine, so
# the party half and the location half share one table and one vocabulary.
# They say WHO, never WHERE — two properties with the same owner are related,
# but not by being the same land — so none of them is a path between parcels.
PARTY_PREFIX = "party_"
PARTY_BUCKETS = (
    "owner_side",           # RT: the registered parties on each side
    "trade_name",           # RT: the brand a side trades as
    "care_of",              # RT: routing
    "company",              # RT: management companies named in contact blocks
    "law_firm",             # RT: NOT an identity, tagged and kept apart
    "gw_owner",             # GW: MPAC rendering of who is on title
    "gw_owner_registry",    # GW: land-titles rendering, authoritative
    "gw_owner_summary",     # GW: header card rendering, sometimes truncated
    "gw_sale_party",        # GW: buyer on each historical transfer
    "gw_last_sale_party",   # GW: buyer of the last recorded sale
)
PARTY_ROLES = {PARTY_PREFIX + b for b in PARTY_BUCKETS}


ALL_ROLES = {
    PROPERTY_ADDRESS, ADDRESS_VARIANT,
    SITE_PIN, SITE_ARN, LEGAL_PART,
    RESOLVED_PARCEL, CANDIDATE_PARCEL,
    MAILING_ADDRESS_BUYER, MAILING_ADDRESS_SELLER, MAILING_ADDRESS_OWNER,
    POI_LOCATED_AT,
    GW_PIN, GW_PARCEL, GW_ADDRESS,
} | PARTY_ROLES

# Roles that assert something about the LAND in the transaction.
# Everything not in here is excluded from parcel traversal.
LOCATION_ROLES = {
    PROPERTY_ADDRESS, ADDRESS_VARIANT,
    SITE_PIN, SITE_ARN, LEGAL_PART,
    RESOLVED_PARCEL, CANDIDATE_PARCEL,
    POI_LOCATED_AT,
    GW_PIN, GW_PARCEL, GW_ADDRESS,
}

# Roles that assert where a PARTY receives mail. Never a path to a parcel.
MAILING_ROLES = {MAILING_ADDRESS_BUYER, MAILING_ADDRESS_SELLER,
                 MAILING_ADDRESS_OWNER}

assert not (LOCATION_ROLES & MAILING_ROLES), "a role cannot be both"
assert not (LOCATION_ROLES & PARTY_ROLES), "a role cannot be both"
assert LOCATION_ROLES | MAILING_ROLES | PARTY_ROLES == ALL_ROLES, \
    "every role must be classified"


# ---------------------------------------------------------------- methods

M_RT_RAW = "rt_raw"                  # stated verbatim on the RT record
M_GW_RAW = "gw_raw"                  # stated verbatim on the GW record
M_OSM = "osm"                        # from OpenStreetMap
M_VARIANT = "variant"                # range expansion of a stated address
M_LEGAL_PLAN = "legal_plan"          # plan + part, survey-precise
M_LEGAL_CONC = "legal_conc"          # concession + lot, rough historical grid
M_GEOCODE_CACHED = "geocode_cached"  # from clean-data/geocodes/
M_RESOLVER = "resolver"              # resolver's chosen parcel
M_RESOLVER_CANDIDATE = "resolver_candidate"  # resolver saw it, did not choose it
M_PARTY = "party_appearance"           # a source named this entity in a role

# Confidence per method. Legal tiering is the point here: a plan key is
# survey-precise, a concession key is a rough historical grid that even when
# city-scoped still averages 1.70 records per key against 1.34 for plan keys.
CONFIDENCE = {
    M_RT_RAW: 1.0,
    M_GW_RAW: 1.0,
    M_OSM: 0.9,
    M_VARIANT: 0.8,
    M_LEGAL_PLAN: 0.9,
    M_LEGAL_CONC: 0.4,
    M_GEOCODE_CACHED: 0.7,
    M_RESOLVER: 0.95,
    M_RESOLVER_CANDIDATE: 0.5,
    M_PARTY: 1.0,
}

# Methods too weak to establish parcel membership on their own. A concession
# key is a lead; it needs corroboration from a plan key, PIN, ARN or geometry.
WEAK_METHODS = {M_LEGAL_CONC, M_RESOLVER_CANDIDATE}


def confidence_for(method):
    return CONFIDENCE.get(method, 0.5)


def is_weak(method):
    return method in WEAK_METHODS


def method_for_legal(key_class):
    return M_LEGAL_CONC if key_class == "concession" else M_LEGAL_PLAN
