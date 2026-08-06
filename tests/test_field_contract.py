"""The clean-record field contract, enforced across sources.

Same concept, same name, same shape — whether the record came from RT or GW.
These tests are the executable version of docs/clean-record-contract.md; if
one fails, the two sources have drifted and a consumer somewhere has to
start branching on the source again.
"""

import glob
import json

import pytest


def _load(pattern, limit=None):
    out = []
    for f in sorted(glob.glob(pattern))[:limit] if limit else sorted(glob.glob(pattern)):
        try:
            d = json.load(open(f))
        except Exception:
            continue
        if d.get("source_id"):
            out.append(d)
    return out


@pytest.fixture(scope="module")
def rt():
    r = _load("clean-data/rt/*.json", 3000)
    if not r:
        pytest.skip("no RT clean records")
    return r


@pytest.fixture(scope="module")
def gw():
    r = _load("clean-data/gw/*.json")
    if not r:
        pytest.skip("no GW clean records")
    return r


# ------------------------------------------------------- identifier shape

_ID_KEYS = {"original", "display", "api_format", "multiple", "has_more"}


def test_pin_is_the_same_shape_in_both(rt, gw):
    """RT had an object, GW a bare string. Any consumer reading
    site.pin.api_format broke on GW and vice versa."""
    assert isinstance(rt[0]["site"]["pin"], dict)
    assert isinstance(gw[0]["site"]["pin"], dict)
    assert set(rt[0]["site"]["pin"]) == set(gw[0]["site"]["pin"]) == _ID_KEYS


def test_arn_is_the_same_shape_in_both(rt, gw):
    assert set(rt[0]["site"]["arn"]) == set(gw[0]["site"]["arn"]) == _ID_KEYS


def test_every_rt_pin_is_an_object(rt):
    for d in rt:
        assert isinstance(d["site"]["pin"], dict), d["source_id"]


def test_every_gw_pin_is_an_object(gw):
    for d in gw:
        assert isinstance(d["site"]["pin"], dict), d["source_id"]


# -------------------------------------------------------------- land area

def test_land_area_field_exists_in_both(rt, gw):
    for d in (rt[0], gw[0]):
        assert "land_area_sqft" in d["site"]
        assert "land_area_acres" in d["site"]
        assert "land_area_source" in d["site"]


def test_rt_populates_land_area(rt):
    n = sum(1 for d in rt if d["site"].get("land_area_sqft"))
    assert n > len(rt) * 0.5, f"only {n}/{len(rt)} RT records carry land area"


def test_gw_populates_land_area(gw):
    n = sum(1 for d in gw if d["site"].get("land_area_sqft"))
    assert n > len(gw) * 0.8, f"only {n}/{len(gw)} GW records carry land area"


def test_land_area_source_is_labelled(rt, gw):
    for d in rt + gw:
        if d["site"].get("land_area_sqft"):
            assert d["site"].get("land_area_source") in (
                "rt_export_acreage", "gw_lot_size")


def test_acres_and_sqft_agree(rt, gw):
    for d in rt + gw:
        s, a = d["site"].get("land_area_sqft"), d["site"].get("land_area_acres")
        if s and a:
            assert abs(s / 43560.0 - a) < 0.05, d["source_id"]


def test_building_size_stays_separate(rt, gw):
    """Land area and building size are different facts."""
    for d in (rt[0], gw[0]):
        assert "building_size_raw" in d["site"]
        assert "land_area_sqft" in d["site"]


# ------------------------------------------------------------------ region

def test_both_sources_carry_region(rt, gw):
    assert "region" in rt[0]["property"]
    assert "region" in gw[0]["property"]


def test_gw_region_is_labelled_with_its_source(gw):
    """GW's LRO vocabulary is not RT's region vocabulary — 'Elgin' vs
    'Elgin County'. The provenance says so rather than pretending."""
    n = sum(1 for d in gw if d["property"].get("region"))
    assert n > len(gw) * 0.8
    for d in gw:
        if d["property"].get("region"):
            assert d["property"].get("region_source") == "gw_lro"


def test_gw_region_has_no_office_number(gw):
    for d in gw:
        r = d["property"].get("region") or ""
        assert "(" not in r, f"unstripped LRO number: {r!r}"


# --------------------------------------------------------- the join spine

def test_legal_keys_present_in_both(rt, gw):
    for d in (rt[0], gw[0]):
        assert "legal_keys" in d["site"]
        assert "legal_parse_status" in d["site"]


def test_address_entries_share_the_same_shape(rt, gw):
    ra = (rt[0]["property"].get("addresses") or [{}])[0]
    ga = (gw[0]["property"].get("addresses") or [{}])[0]
    shared = {"components", "display", "geocodable", "geocode_string",
              "original", "search_keys", "type", "variations"}
    assert shared <= set(ra)
    assert shared <= set(ga)
