"""Tests for cleo/spine/keys.py

Every case here is drawn from a real failure measured in the RT corpus, not
invented. The comments name the damage each rule prevents.
"""

import pytest

from cleo.spine.keys import (
    address_key,
    address_key_for,
    is_mintable_address,
    legal_key,
    normalize_city,
    parcel_key,
    pin_key,
    split_scope,
)


def addr(street_name="Eglinton", type_="street_address", keys=None):
    return {
        "type": type_,
        "components": {"street_name": street_name},
        "search_keys": keys if keys is not None else ["2825 eglinton avenue west"],
    }


# ------------------------------------------------------------------- city

def test_normalize_city_uppercases_and_trims():
    assert normalize_city("  Mississauga ") == "MISSISSAUGA"


def test_normalize_city_strips_rt_colon_artefact():
    """RT emits values like ': Dundas County'."""
    assert normalize_city(": Dundas County") == "DUNDAS COUNTY"


def test_normalize_city_collapses_whitespace():
    assert normalize_city("St.  Catharines") == "ST. CATHARINES"


def test_normalize_city_empty():
    assert normalize_city("") == ""
    assert normalize_city(None) == ""


# ---------------------------------------------------------------- address

def test_address_key_bakes_in_city():
    assert address_key("Mississauga", "2825 eglinton avenue west") == \
        "MISSISSAUGA|2825 eglinton avenue west"


def test_same_street_different_towns_do_not_collide():
    """The whole point: 123 Main St exists in dozens of Ontario towns."""
    a = address_key("Barrie", "123 main street")
    b = address_key("Kingston", "123 main street")
    assert a != b


def test_same_address_same_town_does_collide():
    a = address_key("Mississauga", "2825 eglinton avenue west")
    b = address_key(" MISSISSAUGA ", "2825 Eglinton Avenue West")
    assert a == b


def test_address_key_requires_a_city():
    """Without a city the key silently merges every town in Ontario."""
    assert address_key("", "123 main street") is None
    assert address_key(None, "123 main street") is None


def test_address_key_requires_a_normalized_value():
    assert address_key("Mississauga", "") is None


# --------------------------------------------------------- junk rejection

def test_legal_description_line_is_not_an_address():
    """'part lot 12' held 144 records across Adjala, Ajax, Ashfield, Barrie."""
    assert is_mintable_address(
        addr(street_name="", type_="legal_description", keys=["part lot 12"])
    ) is False


def test_lot_continuation_line_is_not_an_address():
    assert is_mintable_address(
        addr(street_name="", type_="lot_continuation", keys=["lots 1 & 2"])
    ) is False


def test_numeric_only_line_is_not_an_address():
    """The folder called '1' held 194 different parcels across 38 cities."""
    assert is_mintable_address(addr(street_name="1", keys=["1"])) is False


def test_street_name_with_no_letters_is_rejected():
    assert is_mintable_address(addr(street_name="123", keys=["123"])) is False


def test_missing_street_name_is_rejected():
    assert is_mintable_address(addr(street_name="", keys=["various suites"])) is False


def test_missing_search_keys_is_rejected():
    assert is_mintable_address(addr(keys=[])) is False


def test_real_street_address_is_mintable():
    assert is_mintable_address(addr()) is True


def test_address_key_for_returns_none_on_junk():
    assert address_key_for(addr(street_name="1", keys=["1"]), "Barrie") is None


def test_address_key_for_builds_scoped_key():
    assert address_key_for(addr(), "Mississauga") == \
        "MISSISSAUGA|2825 eglinton avenue west"


# -------------------------------------------------------------- pin / arn

def test_pin_key_strips_dash():
    assert pin_key("13513-0019") == "135130019"


def test_pin_key_is_not_city_scoped():
    """PINs are province-unique; scoping would fragment them."""
    assert "|" not in pin_key("13513-0019")


def test_pin_key_empty():
    assert pin_key("") is None
    assert pin_key(None) is None


def test_parcel_key_strips_spaces():
    assert parcel_key("21 05 040 098107 0000") == "21050400981070000"


def test_parcel_key_empty():
    assert parcel_key("") is None


# ------------------------------------------------------------------ legal

def test_plan_key_passes_through_unscoped():
    """43R-23352 is unique province-wide."""
    key, cls = legal_key("43R-23352:PT18", "Mississauga")
    assert key == "43R-23352:PT18"
    assert cls == "plan"


def test_plan_key_ignores_city_entirely():
    a, _ = legal_key("43R-23352:PT18", "Mississauga")
    b, _ = legal_key("43R-23352:PT18", "Kingston")
    assert a == b


def test_concession_key_is_city_scoped():
    """Unscoped CONC1:LOT3 joined 214 unrelated records across 85 cities."""
    key, cls = legal_key("CONC1:LOT101", "Mississauga")
    assert key == "MISSISSAUGA|CONC1:LOT101"
    assert cls == "concession"


def test_concession_in_different_towns_does_not_collide():
    a, _ = legal_key("CONC1:LOT3", "Amherstburg")
    b, _ = legal_key("CONC1:LOT3", "Grimsby")
    assert a != b


def test_concession_without_city_yields_nothing():
    """An unscoped concession key is worse than no key at all."""
    key, cls = legal_key("CONC1:LOT101", None)
    assert key is None and cls is None


def test_legal_key_empty():
    assert legal_key("", "Mississauga") == (None, None)
    assert legal_key(None, None) == (None, None)


def test_concession_directional_suffix_survives():
    key, _ = legal_key("CONC7-EHS:LOT8", "Mississauga")
    assert key == "MISSISSAUGA|CONC7-EHS:LOT8"


# ------------------------------------------------------------ inspection

def test_split_scope_on_scoped_key():
    assert split_scope("MISSISSAUGA|CONC1:LOT101") == ("MISSISSAUGA", "CONC1:LOT101")


def test_split_scope_on_unscoped_key():
    assert split_scope("43R-23352:PT18") == (None, "43R-23352:PT18")


def test_split_scope_roundtrips_address_key():
    k = address_key("Mississauga", "2825 eglinton avenue west")
    scope, rest = split_scope(k)
    assert scope == "MISSISSAUGA"
    assert rest == "2825 eglinton avenue west"
