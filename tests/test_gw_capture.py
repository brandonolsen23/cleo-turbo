"""GW capture completeness — addresses, owner mailing, sales-history parties.

Each test pins a gap that was found in the corpus, so a regression shows up as
a failure rather than as a quietly smaller number.
"""

import pytest

from engines.gw.normalize import parse_owner_mailing_address


# --------------------------------------------------- owner mailing address

def test_mailing_splits_unit_from_city():
    r = parse_owner_mailing_address("4 ABACUS RD UNIT 3 BRAMPTON ON L6T 5J6")
    assert r["display_city"] == "Brampton"
    assert r["postal_code"] == "L6T 5J6"
    assert "unit 3" not in r["display_city"].lower()


def test_mailing_keeps_two_word_city():
    """Scanning back from the end turned 'NORTH YORK' into 'York'."""
    r = parse_owner_mailing_address("700 LAWRENCE AVE W NORTH YORK ON M6A 3B4")
    assert r["display_city"] == "North York"
    assert r["display_street"] == "700 Lawrence Avenue West"


def test_mailing_keeps_two_word_city_richmond_hill():
    r = parse_owner_mailing_address("95 WELLINGTON ST W RICHMOND HILL ON L4B 1K5")
    assert r["display_city"] == "Richmond Hill"


def test_mailing_direction_stays_with_street():
    r = parse_owner_mailing_address("1 QUEEN ST E SUITE 2700 TORONTO ON M5C 2W5")
    assert r["display_city"] == "Toronto"
    assert r["display_street"].startswith("1 Queen St E")


def test_mailing_without_postal():
    r = parse_owner_mailing_address("123 MAIN ST TILLSONBURG ON")
    assert r["display_city"] == "Tillsonburg"
    assert r["postal_code"] == ""


def test_mailing_produces_search_keys():
    """Without these it cannot join to anything."""
    r = parse_owner_mailing_address("4 ABACUS RD UNIT 3 BRAMPTON ON L6T 5J6")
    assert "4 abacus road" in r["search_keys"]


def test_mailing_preserves_the_original():
    raw = "4 ABACUS RD UNIT 3 BRAMPTON ON L6T 5J6"
    assert parse_owner_mailing_address(raw)["original"] == raw


def test_mailing_empty():
    assert parse_owner_mailing_address("") is None
    assert parse_owner_mailing_address(None) is None


# ------------------------------------------------------------- role safety

def test_owner_mailing_role_is_a_mailing_role():
    """It must never become a path to a parcel."""
    from cleo.spine.roles import (LOCATION_ROLES, MAILING_ADDRESS_OWNER,
                                  MAILING_ROLES)
    assert MAILING_ADDRESS_OWNER in MAILING_ROLES
    assert MAILING_ADDRESS_OWNER not in LOCATION_ROLES


# ------------------------------------------------- corpus-level guarantees

@pytest.fixture(scope="module")
def gw_records():
    import glob
    import json
    out = []
    for f in glob.glob("clean-data/gw/*.json"):
        try:
            d = json.load(open(f))
        except Exception:
            continue
        if d.get("source_id"):
            out.append(d)
    if not out:
        pytest.skip("no GW clean records")
    return out


def test_multiple_addresses_are_captured(gw_records):
    """296 records disagree between the top address and the MPAC line.

    Keeping only one loses a real address — sometimes a different street.
    """
    multi = sum(1 for d in gw_records
                if len((d.get("property") or {}).get("addresses") or []) > 1)
    assert multi > 800, f"only {multi} records carry more than one address"


def test_address_entries_are_labelled_by_source(gw_records):
    fields = set()
    for d in gw_records:
        for a in (d.get("property") or {}).get("addresses") or []:
            fields.add(a.get("source_field"))
    assert "gw_mpac" in fields
    assert "gw_summary" in fields


def test_every_address_entry_has_search_keys(gw_records):
    missing = sum(
        1 for d in gw_records
        for a in (d.get("property") or {}).get("addresses") or []
        if not a.get("search_keys")
    )
    assert missing == 0, f"{missing} address entries have no search_keys"


def test_owner_mailing_is_present_and_keyed(gw_records):
    keyed = sum(1 for d in gw_records
                if (d.get("owner_mailing") or {}).get("search_keys"))
    assert keyed > 900, f"only {keyed} records have a keyed owner mailing address"


def test_sales_history_parties_are_clean(gw_records):
    """Raw GW writes 'NAME;' — the trailing semicolon must be gone."""
    for d in gw_records:
        for s in d.get("sales_history") or []:
            p = s.get("party_to") or ""
            assert not p.endswith(";"), f"unnormalized party name: {p!r}"


def test_sales_history_keeps_date_and_amount(gw_records):
    """These two fields are the sale-match join key for Phase C."""
    rows = [s for d in gw_records for s in (d.get("sales_history") or [])]
    assert rows
    with_both = sum(1 for s in rows if s.get("date") and s.get("amount"))
    assert with_both > len(rows) * 0.7
