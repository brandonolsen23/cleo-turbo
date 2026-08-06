"""GW land-registry legal-description dialect.

GW states the legal description twice and they are different texts. The
registry version is authoritative — it carries easements, S/T clauses and
instrument references the assessment version drops — and it has its own
grammar, which is why it is a separate dialect rather than a reuse.

Every fixture is real text from the GW corpus.
"""

import pytest

from cleo.legal import parse
from cleo.legal.gw_registry import expand_values, plan_type_for


def reg(text, municipality="Tillsonburg"):
    return parse(text, dialect="gw_registry", municipality=municipality)


# --------------------------------------------------- the binding direction

def test_units_bind_forward_to_the_plan_that_follows():
    """Registry writes the units first: 'PARTS 40, 41 & 42, 20R21623'.

    Binding to the nearest plan gives 20M1219, which is the block's plan, not
    the parts'. Parts belong to the reference plan named after them.
    """
    r = reg("PART BLOCK 227, PLAN 20M1219, PARTS 40, 41 & 42, 20R21623")
    assert "20M1219:BLK227" in r.keys
    assert "20R21623:PT40" in r.keys
    assert "20R21623:PT41" in r.keys
    assert "20R21623:PT42" in r.keys
    assert "20M1219:PT40" not in r.keys


def test_two_designators_keep_their_own_units():
    r = reg("PT BLK B, PL 7994 , PART 1 & 2 , 64R12586")
    assert "7994:BLKB" in r.keys
    assert "64R12586:PT1" in r.keys
    assert "64R12586:PT2" in r.keys
    assert "7994:PT1" not in r.keys


def test_lot_binds_to_the_plan_after_it():
    r = reg("PT LT 8-9 PL 429 GRANTHAM AS IN RO42722")
    assert "429:LOT8" in r.keys
    assert "429:LOT9" in r.keys


# ------------------------------------------------------------- exceptions

def test_except_only_withholds_what_follows_it():
    """'PT LT 28 CON 4 YARMOUTH ... EXCEPT PT 1, 11R9807' conveys lot 28.

    Marking the whole segment as an exception would drop the lot as well.
    """
    r = reg("PT LT 28 CON 4 YARMOUTH AS IN E155359 EXCEPT PT 1, 11R9807",
            municipality="St Thomas")
    assert "YARMOUTH|CONC4:LOT28" in r.keys
    assert "11R9807:PT1" not in r.keys


def test_excepted_land_is_still_recorded():
    r = reg("PT LT 28 CON 4 YARMOUTH AS IN E155359 EXCEPT PT 1, 11R9807",
            municipality="St Thomas")
    exc = [i for i in r.identifiers if i.is_exception]
    assert exc and exc[0].parts == [1]


def test_save_and_except_variant():
    r = reg("BLK 5, PL 62M769, SAVE & EX PTS 1 & 2 ON 62R13556")
    assert "62M769:BLK5" in r.keys
    assert "62R13556:PT1" not in r.keys


# ------------------------------------------------------- segments and enum

def test_semicolon_separates_independent_parcels():
    r = reg("PT LT 26 CON 2 YARMOUTH; PT LT 27 CON 2 YARMOUTH",
            municipality="St Thomas")
    assert "YARMOUTH|CONC2:LOT26" in r.keys
    assert "YARMOUTH|CONC2:LOT27" in r.keys


def test_firstly_secondly_enumeration_splits_parcels():
    r = reg("FIRSTLY: PART BLOCK B PLAN 717 PART 1 & 2 59R11187; "
            "SECONDLY: PART BLOCK B PLAN 717 PART 3 59R11187")
    assert "59R11187:PT1" in r.keys
    assert "59R11187:PT3" in r.keys


# ------------------------------------------------------------- instruments

def test_instruments_are_captured():
    r = reg("PT LT 8-9 PL 429 GRANTHAM AS IN RO42722")
    assert "RO42722" in r.instruments


def test_subject_to_is_flagged():
    r = reg("PART BLOCK 227, PLAN 20M1219, PARTS 40, 41 & 42, 20R21623 "
            "SUBJECT TO AN EASEMENT")
    assert any("SUBJECT_TO" in i.qualifiers for i in r.identifiers)


def test_together_with_is_flagged():
    r = reg("PT LT 7 PL 838 OWEN SOUND AS IN R494589; T/W R231442")
    assert any("TOGETHER_WITH" in i.qualifiers for i in r.identifiers)


# -------------------------------------------------------------- concession

def test_township_scopes_the_concession():
    r = reg("PT LT 28 CON 4 YARMOUTH", municipality="St Thomas")
    assert any(k.startswith("YARMOUTH|CONC4") for k in r.keys)


def test_concession_with_no_township_uses_municipality():
    r = reg("PART OF LOT 7, CONCESSION 10", municipality="Tillsonburg")
    assert "TILLSONBURG|CONC10:LOT7" in r.keys


# ------------------------------------------------------------------ values

def test_expand_values_handles_registry_ranges():
    assert expand_values("1-24,26-30, 36 & 37")[:5] == [1, 2, 3, 4, 5]
    assert 37 in expand_values("1-24,26-30, 36 & 37")
    assert 25 not in expand_values("1-24,26-30, 36 & 37")


def test_expand_values_rejects_absurd_range():
    assert expand_values("1-99999") == []


def test_plan_type_classification():
    assert plan_type_for("41R7145") == "reference"
    assert plan_type_for("20M1219") == "subdivision"
    assert plan_type_for("429") == "registered"


# ---------------------------------------------------------------- contract

def test_dialect_is_registered():
    from cleo.legal import DIALECTS
    assert "gw_registry" in DIALECTS


def test_result_shape_matches_the_other_dialects():
    a = parse("PT LT 8-9 PL 429", dialect="gw_registry", municipality="X")
    b = parse("CON 10 PT LOT 7", dialect="gw", municipality="X")
    c = parse("Plan 43R-23352\nParts 1-3", dialect="rt")
    assert set(a.to_dict()) == set(b.to_dict()) == set(c.to_dict())


def test_empty():
    assert parse("", dialect="gw_registry").status == "unparsed"
    assert parse(None, dialect="gw_registry").keys == []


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


def test_both_legal_descriptions_are_kept(gw_records):
    both = sum(1 for d in gw_records
               if (d.get("site") or {}).get("legal_description")
               and (d.get("site") or {}).get("legal_description_registry"))
    assert both > 900, f"only {both} records keep both legal descriptions"


def test_registry_adds_keys_the_assessment_missed(gw_records):
    extra = 0
    for d in gw_records:
        s = d.get("site") or {}
        extra += len(set(s.get("legal_keys_registry") or [])
                     - set(s.get("legal_keys_assessment") or []))
    assert extra > 1000, f"registry only added {extra} new keys"


def test_lot_area_is_captured(gw_records):
    """Land size — parsed then dropped at compile until 2026-08-06."""
    n = sum(1 for d in gw_records if (d.get("lot") or {}).get("area_sqft"))
    assert n > 900, f"only {n} records carry a lot area"


def test_last_sale_is_captured(gw_records):
    n = sum(1 for d in gw_records if (d.get("last_sale") or {}).get("amount"))
    assert n > 800, f"only {n} records carry a last sale amount"
