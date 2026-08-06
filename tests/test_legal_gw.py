"""Tests for the GeoWarehouse legal-description dialect.

Every fixture is real text from the GW corpus. The comments name the specific
mis-parse each test prevents.
"""

import pytest

from cleo.legal import parse
from cleo.legal.gw import expand_values, plan_type_for


def gw(text, municipality="Tillsonburg"):
    return parse(text, dialect="gw", municipality=municipality)


# ------------------------------------------------- the bug that started this

def test_units_bind_to_the_designator_that_introduced_them():
    """RT's line-based parser gave four of these five keys to the wrong plan.

    CON 2 owns lot 19. Plan 363 owns lot 17. RP 13R7727 owns parts 1 and 2.
    A parser that carries the current plan forward attributes RP 13R7727's
    parts to plan 363, silently joining unrelated land.
    """
    r = gw("CON 2 PT LOT 19 PLAN 363 LOT 17 RP 13R7727 PARTS 1,2 BLOCK 467")
    assert "TILLSONBURG|CONC2:LOT19" in r.keys
    assert "363:LOT17" in r.keys
    assert "13R7727:PT1" in r.keys
    assert "13R7727:PT2" in r.keys
    # the poison keys from the old behaviour
    assert "363:PT1" not in r.keys
    assert "363:PT2" not in r.keys
    assert "363:LOT19" not in r.keys


def test_a_new_designator_resets_the_binding():
    r = gw("PLAN 174 PT LOT 38 CON 3 PT LOT 22 30R-5666 PARTS 1 & 2")
    assert "174:LOT38" in r.keys
    assert "TILLSONBURG|CONC3:LOT22" in r.keys
    assert "30R-5666:PT1" in r.keys
    assert "174:LOT22" not in r.keys


def test_repeated_rp_designators_stay_separate():
    r = gw("CON 7 S PT LOT 2 RP 5R-2337 PART 1 RP 5R-13634 PART 1")
    assert "5R-2337:PT1" in r.keys
    assert "5R-13634:PT1" in r.keys


# ------------------------------------------------------------ unit keywords

def test_block_is_not_also_read_as_a_part():
    """'PARTS 1,2 BLOCK 467' — 467 is a block, never part 467."""
    r = gw("RP 13R7727 PARTS 1,2 BLOCK 467")
    assert "13R7727:BLK467" in r.keys
    assert "13R7727:PT467" not in r.keys


def test_pt_blk_is_a_partial_block_not_a_part():
    """'PT BLK X' is a portion of block X, not part X."""
    r = gw("PLAN M25 BLK Y PT BLK X RP 40WR266 PARTS 1 2 4 5")
    assert "M25:BLKY" in r.keys
    assert "M25:BLKX" in r.keys
    assert "M25:PTX" not in r.keys


def test_letter_blocks_survive():
    r = gw("PLAN 7994 PT BLK B RP 64R12586 PARTS 1 & 2")
    assert "7994:BLKB" in r.keys


def test_pt_lot_marks_partial():
    r = gw("CON 10 PT LOT 7")
    ident = r.identifiers[0]
    assert ident.part_lot is True
    assert ident.lots == [7]


# ---------------------------------------------------------------- separators

def test_to_ranges_expand():
    """GW writes '9 TO 11' where RT writes '9-11'."""
    r = gw("CON 10 PT LOT 7 RP 41R7145 PARTS 1 3 6 7 9 TO 11")
    for n in (1, 3, 6, 7, 9, 10, 11):
        assert f"41R7145:PT{n}" in r.keys


def test_space_separated_values():
    r = gw("RP 40WR266 PARTS 1 2 4 5")
    assert {"40WR266:PT1", "40WR266:PT2", "40WR266:PT4",
            "40WR266:PT5"} <= set(r.keys)


def test_and_and_ampersand_both_separate():
    r = gw("RCP 713 LOTS 53 TO 56 PT LOTS 57 AND 62")
    for n in (53, 54, 55, 56, 57, 62):
        assert f"713:LOT{n}" in r.keys


def test_expand_values_handles_to_and_dash():
    assert expand_values("1 TO 3") == [1, 2, 3]
    assert expand_values("1-3") == [1, 2, 3]
    assert expand_values("1,2, & 3") == [1, 2, 3]


def test_expand_values_rejects_absurd_range():
    assert expand_values("1 TO 99999") == []


# -------------------------------------------------------------- concessions

def test_township_prefix_scopes_the_concession():
    """'YARMOUTH CON 4' — the township beats the municipality as scope."""
    r = gw("YARMOUTH CON 4 PT LOTS 22 AND 23", municipality="St Thomas")
    assert "YARMOUTH|CONC4:LOT22" in r.keys
    assert "ST THOMAS|CONC4:LOT22" not in r.keys


def test_concession_without_township_uses_municipality():
    r = gw("CON 4 PT LOT 22", municipality="St Thomas")
    assert "ST THOMAS|CONC4:LOT22" in r.keys


def test_concession_directional_is_part_of_the_designator():
    """'CON 7 S' is not the same concession as 'CON 7'."""
    a = gw("CON 7 S PT LOT 2")
    b = gw("CON 7 PT LOT 2")
    assert a.keys != b.keys


def test_concession_without_any_scope_yields_nothing():
    r = gw("CON 4 PT LOT 22", municipality=None)
    assert r.keys == []


def test_plan_keys_are_never_scoped():
    a = gw("PLAN 363 LOT 17", municipality="Tillsonburg")
    b = gw("PLAN 363 LOT 17", municipality="Kingston")
    assert a.keys == b.keys == ["363:LOT17"]


# ------------------------------------------------------------------- shapes

def test_range_designator():
    r = gw("RANGE 1 NLR PT LOT 11 RP 11R6540 PARTS 1 TO 3")
    assert "11R6540:PT1" in r.keys
    assert any("RANGE1" in k or "CONCRANGE1" in k for k in r.keys)


def test_subdivision_plan_with_letter():
    r = gw("PLAN 65M2901 BLK 17")
    assert r.keys == ["65M2901:BLK17"]


def test_bare_plan_without_prefix():
    r = gw("PT LOT 133 59R10308 PTS 1,2, & 3")
    assert "59R10308:PT1" in r.keys


def test_plan_type_classification():
    assert plan_type_for("41R7145") == "reference"
    assert plan_type_for("65M2901") == "subdivision"
    assert plan_type_for("363") == "registered"


# ----------------------------------------------------------------- contract

def test_dialect_must_be_explicit():
    with pytest.raises(ValueError):
        parse("CON 2 PT LOT 19", dialect="mystery")


def test_result_shape_matches_rt():
    g = parse("CON 10 PT LOT 7", dialect="gw", municipality="Tillsonburg")
    r = parse("Plan 43R-23352\nParts 1-3", dialect="rt")
    assert set(g.to_dict()) == set(r.to_dict())
    assert g.dialect == "gw" and r.dialect == "rt"


def test_rt_dialect_still_works_through_the_shared_contract():
    r = parse("Plan 43R-23352\nParts 1-3, 18-24, 30, 31 & 40", dialect="rt")
    assert r.status == "parsed"
    assert "43R-23352:PT18" in r.keys


def test_empty_and_none():
    assert parse("", dialect="gw").status == "unparsed"
    assert parse(None, dialect="gw").keys == []
