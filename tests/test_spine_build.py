"""Verification gates for the built spine.

Integration tests — they read the real database. Skipped when the spine has not
been built, so a fresh checkout does not fail.

RT79077 is the acceptance case: Winston Churchill + Erin Mills Power Centres,
2011-06-15, $171,000,000, no ARN on the record, one PIN, nine plans, 43 parts.
"""

import pytest

from cleo.database.connection import get_connection
from cleo.spine.roles import MAILING_ROLES, LOCATION_ROLES
from cleo.spine.traverse import (
    links_for_source,
    mailing_addresses_for_source,
    parcels_for_source,
    related_sources,
)


@pytest.fixture(scope="module")
def conn():
    c = get_connection()
    try:
        n = c.execute("SELECT COUNT(*) FROM links").fetchone()[0]
    except Exception:
        pytest.skip("spine not built")
    if not n:
        pytest.skip("spine is empty")
    return c


def _roles(conn, source_id):
    out = {}
    for r in conn.execute(
        "SELECT role, COUNT(*) FROM links WHERE source_id=? GROUP BY role",
        (source_id,),
    ):
        out[r[0]] = r[1]
    return out


# ------------------------------------------------------ RT79077 acceptance

def test_rt79077_has_43_legal_links(conn):
    assert _roles(conn, "RT79077").get("legal_part") == 43


def test_rt79077_legal_links_span_nine_plans(conn):
    n = conn.execute(
        "SELECT COUNT(DISTINCT il.plan) FROM identity_legal il "
        "JOIN links l ON l.identity_key = il.legal_key "
        "WHERE l.source_id = 'RT79077' AND il.plan IS NOT NULL"
    ).fetchone()[0]
    assert n == 9


def test_rt79077_property_addresses_present(conn):
    r = _roles(conn, "RT79077")
    assert r.get("property_address") == 6
    assert r.get("address_variant") == 8


def test_rt79077_pin_carries_has_more(conn):
    row = conn.execute(
        "SELECT has_more FROM identity_pin WHERE pin = '135130019'"
    ).fetchone()
    assert row is not None
    assert row[0] == 1


def test_rt79077_recovers_discarded_candidates(conn):
    """The resolver kept 1 ARN of 5. The other 4 must survive as candidates."""
    r = _roles(conn, "RT79077")
    assert r.get("resolved_parcel") == 1
    assert r.get("candidate_parcel") >= 3
    assert len(parcels_for_source(conn, "RT79077", include_weak=True)) >= 4


def test_rt79077_strong_parcels_exclude_candidates(conn):
    """A candidate the resolver rejected is not asserted as this record's parcel."""
    strong = parcels_for_source(conn, "RT79077")
    assert len(strong) == 1
    assert strong[0]["method"] == "resolver"


def test_rt79077_traversal_finds_prior_transactions(conn):
    """The whole point: same land, different decades, found without geocoding."""
    rel = related_sources(conn, "RT79077", identity_types={"legal"})
    assert "RT24486" in rel      # 2002, $13,225,000, 2933 Eglinton Ave W
    assert "RT13896" in rel      # 1999, $5,060,506,  Winston Churchill Blvd
    assert "RT186374" in rel     # 2024, $8,150,000,  2955 Hazelton Place


def test_rt79077_mailing_addresses_are_stored(conn):
    """Stored and queryable — just never a path to a parcel."""
    m = {x["identity_key"] for x in mailing_addresses_for_source(conn, "RT79077")}
    assert "TORONTO|175 bloor street east" in m
    assert "VAUGHAN|7501 keele street" in m


# -------------------------------------------------- the load-bearing rule

def test_mailing_roles_never_reach_a_parcel(conn):
    """161 Bay Street is a mailing address on hundreds of transactions.

    If mailing links were traversable, it would join them all together.
    """
    rel = related_sources(conn, "RT79077")
    for sid, info in rel.items():
        for identity_type, identity_key, _m, _c in info["via"]:
            rows = conn.execute(
                "SELECT role FROM links WHERE identity_type=? AND identity_key=? "
                "AND source_id=?", (identity_type, identity_key, sid)).fetchall()
            for row in rows:
                assert row[0] not in MAILING_ROLES, (
                    f"{sid} reached via mailing role {row[0]} on {identity_key}")


def test_shared_hq_does_not_join_unrelated_deals(conn):
    """Pick the most-shared mailing address and confirm it links nobody."""
    row = conn.execute(
        "SELECT identity_key, COUNT(DISTINCT source_id) n FROM links "
        "WHERE role IN ('mailing_address_buyer','mailing_address_seller') "
        "GROUP BY identity_key ORDER BY n DESC LIMIT 1").fetchone()
    if row is None:
        pytest.skip("no mailing links")
    hq_key, n_sharing = row[0], row[1]
    assert n_sharing > 10, "expected a shared HQ to test against"
    sids = [r[0] for r in conn.execute(
        "SELECT DISTINCT source_id FROM links WHERE identity_key=? "
        "AND role IN ('mailing_address_buyer','mailing_address_seller') LIMIT 3",
        (hq_key,))]
    for sid in sids:
        rel = related_sources(conn, sid)
        for other, info in rel.items():
            for _t, key, _m, _c in info["via"]:
                assert key != hq_key, f"{sid} reached {other} through HQ {hq_key}"


# ------------------------------------------------------------- integrity

def test_no_link_references_a_missing_identity(conn):
    for itype, table, col in (
        ("address", "identity_address", "address_key"),
        ("pin", "identity_pin", "pin"),
        ("parcel", "identity_parcel", "arn"),
        ("legal", "identity_legal", "legal_key"),
    ):
        n = conn.execute(
            f"SELECT COUNT(*) FROM links l LEFT JOIN {table} t "
            f"ON l.identity_key = t.{col} "
            f"WHERE l.identity_type = ? AND t.{col} IS NULL", (itype,)).fetchone()[0]
        assert n == 0, f"{n} orphan {itype} links"


def test_every_concession_key_is_city_scoped(conn):
    """Unscoped CONC1:LOT3 joined 214 unrelated records across 85 cities."""
    n = conn.execute(
        "SELECT COUNT(*) FROM identity_legal WHERE key_class='concession' "
        "AND (municipality IS NULL OR municipality='' OR legal_key NOT LIKE '%|%')"
    ).fetchone()[0]
    assert n == 0


def test_plan_keys_are_not_scoped(conn):
    """Plan numbers are province-unique; scoping would fragment them."""
    n = conn.execute(
        "SELECT COUNT(*) FROM identity_legal WHERE key_class='plan' "
        "AND legal_key LIKE '%|%'").fetchone()[0]
    assert n == 0


def test_every_address_key_is_city_scoped(conn):
    n = conn.execute(
        "SELECT COUNT(*) FROM identity_address WHERE address_key NOT LIKE '%|%'"
    ).fetchone()[0]
    assert n == 0


def test_no_junk_address_identities(conn):
    """The folder called '1' held 194 parcels across 38 cities."""
    n = conn.execute(
        "SELECT COUNT(*) FROM identity_address "
        "WHERE normalized GLOB '[0-9]*' AND normalized NOT GLOB '*[a-z]*'"
    ).fetchone()[0]
    assert n == 0


def test_rejects_are_recorded_not_dropped(conn):
    """A missing identity must mean 'we never looked', never 'we dropped it'."""
    assert conn.execute("SELECT COUNT(*) FROM link_rejects").fetchone()[0] > 0


def test_all_roles_are_known(conn):
    from cleo.spine.roles import PARTY_ROLES
    known = LOCATION_ROLES | MAILING_ROLES | PARTY_ROLES
    seen = {r[0] for r in conn.execute("SELECT DISTINCT role FROM links")}
    assert seen <= known, f"unknown roles: {seen - known}"


def test_owner_links_join_to_the_party_graph(conn):
    """gw_owner is keyed on the entity fingerprint, so the location spine and
    the party graph meet. A link that joins nothing is a link that lies."""
    total = conn.execute(
        "SELECT COUNT(*) FROM links WHERE role='gw_owner'").fetchone()[0]
    if not total:
        pytest.skip("no owner links")
    joined = conn.execute(
        "SELECT COUNT(*) FROM links l JOIN entities e ON e.fingerprint = l.identity_key "
        "WHERE l.role='gw_owner'").fetchone()[0]
    assert joined / total > 0.9, f"only {joined}/{total} owner links reach an entity"


def test_owner_role_is_never_a_path_to_a_parcel(conn):
    """Two properties sharing an owner are related — but not by being the same
    land. Same discipline as mailing addresses."""
    from cleo.spine.roles import LOCATION_ROLES as LOC
    from cleo.spine.roles import GW_OWNER
    assert GW_OWNER not in LOC


def test_geometry_only_comes_from_the_parcel_cache(conn):
    """A geocode gives coordinates, never a parcel. Only PIP-confirmed
    geometry mints identity_parcel with has_geometry."""
    n = conn.execute(
        "SELECT COUNT(*) FROM identity_parcel WHERE has_geometry=1 "
        "AND source != 'parcel_cache'").fetchone()[0]
    assert n == 0


# ------------------------------------------------------------ regression

# Baselines from 2026-08-05. The daily RT and GW scrapers add records, so
# these assert "not shrunk" rather than exact equality — an exact count makes
# the suite fail every morning for a healthy reason, which is how a suite
# stops being trusted.
_BASELINE = {
    "entities": 156899,
    "entity_appearances": 319459,
    "transaction_mailing_addresses": 207121,
    "properties": 86102,
}


def test_party_tables_not_shrunk(conn):
    """Phase A adds the location half. It must not disturb the party half."""
    for table in ("entities", "entity_appearances"):
        n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        assert n >= _BASELINE[table], f"{table} shrank: {n} < {_BASELINE[table]}"


def test_mailing_address_table_not_shrunk(conn):
    """The UI's HQ pin and Google Maps link depend on this table."""
    n = conn.execute(
        "SELECT COUNT(*) FROM transaction_mailing_addresses").fetchone()[0]
    assert n >= _BASELINE["transaction_mailing_addresses"]


def test_properties_table_not_shrunk(conn):
    n = conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0]
    assert n >= _BASELINE["properties"]


def test_owner_links_record_every_rendering_not_a_winner(conn):
    """Sources assert; the spine does not adjudicate.

    GW names the owners three times and they disagree — registry says
    "THE CORPORATION OF THE CITY OF KINGSTON", MPAC says "KINGSTON CITY".
    Linking only the canonical list buried 600 named parties and baked
    "which rendering do I believe" into the link layer. Every rendering
    gets a link; deciding they are one company happens downstream.
    """
    fields = {
        r[0] for r in conn.execute(
            "SELECT DISTINCT json_extract(evidence_json,'$.source_field') "
            "FROM links WHERE role='gw_owner'")
    }
    assert {"gw_registry", "gw_mpac"} <= fields, f"only {fields} assert ownership"


def test_owner_links_mark_which_rendering_is_canonical(conn):
    """The canonical choice is recorded as evidence, not enforced by omission."""
    n = conn.execute(
        "SELECT COUNT(*) FROM links WHERE role='gw_owner' "
        "AND json_extract(evidence_json,'$.is_canonical') = 1").fetchone()[0]
    total = conn.execute(
        "SELECT COUNT(*) FROM links WHERE role='gw_owner'").fetchone()[0]
    assert 0 < n < total, "canonical flag should mark some links, not all or none"
