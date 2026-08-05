"""Tests for engines/rt/legal_parser.py

Fixtures are real legal descriptions taken from the RT corpus, not invented.
RT79077 is the reference case: no ARN, one PIN, nine plans, 43 parts.
"""

import pytest

from engines.rt.legal_parser import (
    parse_legal_description,
    expand_numbers,
    plan_type,
    build_keys,
)


RT79077 = (
    "Plan 43R-23352\n"
    "Parts 1-3, 18-24, 30, 31 & 40\n"
    "Plan 43R-29505, Part 4\n"
    "Plan 43M-674\n"
    "Blocks 1, 2, 6, 28, 32, 36,\n"
    "Plan 43R-20569, Parts 1, 2, 6-8, 10-12\n"
    "Plan 43R-9700, Parts 1 & 2\n"
    "Plan 43R-14935, Part 1\n"
    "Plan 43R-25449, Part 1\n"
    "Plan 43R-20653, Parts 6 & 10\n"
    "Plan 43R-31518, Parts 5-11, 13 & 14"
)


# ------------------------------------------------------------------ helpers

def test_expand_numbers_ranges_and_singles():
    assert expand_numbers("1-3, 18-24, 30, 31 & 40") == [
        1, 2, 3, 18, 19, 20, 21, 22, 23, 24, 30, 31, 40
    ]


def test_expand_numbers_dedupes_and_preserves_order():
    assert expand_numbers("5, 5, 3, 3-4") == [5, 3, 4]


def test_expand_numbers_rejects_absurd_range():
    # Typo guard: "Lots 1-99999" must not allocate 100k entries.
    assert expand_numbers("1-99999") == []


def test_expand_numbers_handles_empty():
    assert expand_numbers("") == []
    assert expand_numbers(None) == []


def test_plan_type_classification():
    assert plan_type("43R-23352") == "reference"
    assert plan_type("43M-674") == "subdivision"
    assert plan_type("M-67") == "subdivision"
    assert plan_type("805") == "registered"


# ------------------------------------------------------------ the main case

def test_rt79077_yields_43_parts():
    r = parse_legal_description(RT79077)
    assert r["status"] == "parsed"
    assert r["part_count"] == 43
    assert len(r["keys"]) == 43


def test_rt79077_finds_all_nine_plans():
    r = parse_legal_description(RT79077)
    plans = {e["plan"] for e in r["identifiers"]}
    assert plans == {
        "43R-23352", "43R-29505", "43M-674", "43R-20569", "43R-9700",
        "43R-14935", "43R-25449", "43R-20653", "43R-31518",
    }


def test_rt79077_parts_attach_to_plan_on_previous_line():
    """'Plan 43R-23352' then 'Parts 1-3, ...' on the next line."""
    r = parse_legal_description(RT79077)
    e = next(x for x in r["identifiers"] if x["plan"] == "43R-23352")
    assert e["parts"] == [1, 2, 3, 18, 19, 20, 21, 22, 23, 24, 30, 31, 40]


def test_rt79077_blocks_captured():
    r = parse_legal_description(RT79077)
    e = next(x for x in r["identifiers"] if x["plan"] == "43M-674")
    assert e["blocks"] == [1, 2, 6, 28, 32, 36]
    assert "43M-674:BLK28" in r["keys"]


# --------------------------------------------------------------- exceptions

def test_except_block_is_excluded_from_keys():
    """Land after 'Except:' did not transfer and must not produce match keys."""
    r = parse_legal_description(
        "Plan 51R-31240,\nParts 4, 6, 9 & 10\nExcept:\nPlan 51R-32148, Part 2"
    )
    assert "51R-31240:PT4" in r["keys"]
    assert "51R-32148:PT2" not in r["keys"]


def test_except_block_is_still_recorded():
    """Excluded, never silently dropped — the evidence is preserved."""
    r = parse_legal_description(
        "Plan 51R-31240,\nParts 4, 6\nExcept:\nPlan 51R-32148, Part 2"
    )
    exc = [e for e in r["identifiers"] if e["is_exception"]]
    assert len(exc) == 1
    assert exc[0]["plan"] == "51R-32148"
    assert exc[0]["parts"] == [2]


def test_save_and_except_variant():
    r = parse_legal_description(
        "Plan 20R-100, Part 1\nSave and except:\nPlan 20R-200, Part 5"
    )
    assert "20R-100:PT1" in r["keys"]
    assert "20R-200:PT5" not in r["keys"]


def test_together_with_clears_exception_mode():
    r = parse_legal_description(
        "Plan 20R-100, Part 1\n"
        "Except:\nPlan 20R-200, Part 5\n"
        "Together with:\nPlan 20R-300, Part 9"
    )
    assert "20R-300:PT9" in r["keys"]
    assert "20R-200:PT5" not in r["keys"]


# ------------------------------------------------------------------- condos

def test_condo_multiple_levels():
    r = parse_legal_description(
        "Condo Plan 667\nLevel 11, Units 3 & 13\nLevel B, Units 76 & 77"
    )
    assert r["status"] == "parsed"
    assert set(r["keys"]) == {"667:L11U3", "667:L11U13", "667:LBU76", "667:LBU77"}


def test_condo_flagged_as_condo():
    r = parse_legal_description("Condo Plan 541\nLevel 1, Unit 17")
    assert all(e["is_condo"] for e in r["identifiers"])
    assert r["identifiers"][0]["plan_type"] == "condominium"


# ------------------------------------------------------- concession / rural

def test_concession_with_part_lot():
    r = parse_legal_description("Conc 1, Part Lot 101")
    assert "CONC1:LOT101" in r["keys"]
    assert r["identifiers"][0]["part_lot"] is True


def test_concession_directional_suffix_preserved():
    """'Conc 7 - EHS' (East of Hurontario St) is not the same as 'Conc 7'."""
    r = parse_legal_description("Conc 7 - EHS, Part Lot 8")
    assert "CONC7-EHS:LOT8" in r["keys"]


def test_plan_takes_precedence_over_concession_for_key():
    r = parse_legal_description("Conc 7 - EHS, Part Lot 8\nPlan 43R-33181\nParts 5-12")
    assert "CONC7-EHS:LOT8" in r["keys"]
    assert "43R-33181:PT5" in r["keys"]


# ------------------------------------------------------------- plan variants

def test_plural_plans_share_lots():
    """'Plans D-10 & D-33, Part Lots 24 & 25' — lots belong to both plans."""
    r = parse_legal_description("Plans D-10 & D-33, Part Lots 24 & 25")
    assert set(r["keys"]) == {
        "D-10:LOT24", "D-10:LOT25", "D-33:LOT24", "D-33:LOT25"
    }


def test_plan_with_trailing_letter():
    r = parse_legal_description("Plan M-48A\nLot 17")
    assert "M-48A:LOT17" in r["keys"]


def test_bare_plan_still_yields_a_key():
    """A plan with no parts must not vanish."""
    r = parse_legal_description("Plan 43M-674")
    assert r["keys"] == ["43M-674"]


# --------------------------------------------------------------- instruments

def test_instrument_numbers_captured():
    r = parse_legal_description(
        "Plan 850\nLots 22 & 23\nPart Lot 21\nAs in Inst No RO-492820"
    )
    assert r["instruments"] == ["RO-492820"]
    assert "850:LOT22" in r["keys"]


def test_instrument_only_line_does_not_create_entry():
    r = parse_legal_description("Plan 850\nLot 1\nAs in Inst No RO-1")
    assert len(r["identifiers"]) == 1


# ------------------------------------------------------------- degenerate in

def test_empty_input():
    r = parse_legal_description("")
    assert r["status"] == "unparsed"
    assert r["keys"] == []
    assert r["part_count"] == 0


def test_none_input():
    assert parse_legal_description(None)["status"] == "unparsed"


def test_list_input_accepted():
    """site_lines arrives as a list before it is joined."""
    r = parse_legal_description(["Plan 43R-23352", "Parts 1-3"])
    assert r["keys"] == ["43R-23352:PT1", "43R-23352:PT2", "43R-23352:PT3"]


def test_unparseable_text_reports_unparsed_not_crash():
    r = parse_legal_description("German Co Tract")
    assert r["status"] in ("unparsed", "partial")
    assert r["keys"] == []


def test_keys_are_deduped():
    r = parse_legal_description("Plan 20R-1, Part 1\nPlan 20R-1, Part 1")
    assert r["keys"] == ["20R-1:PT1"]


def test_build_keys_skips_exceptions():
    entries = [
        {"plan": "A-1", "concession": None, "parts": [1], "lots": [], "blocks": [],
         "units": [], "level": None, "is_exception": False},
        {"plan": "A-2", "concession": None, "parts": [9], "lots": [], "blocks": [],
         "units": [], "level": None, "is_exception": True},
    ]
    assert build_keys(entries) == ["A-1:PT1"]


def test_bare_concession_emits_no_key():
    """'Conc 1' alone exists in every Ontario township — joining on it would
    link hundreds of unrelated records. Only emit when qualified by a lot."""
    r = parse_legal_description("Conc 1")
    assert r["keys"] == []


def test_concession_with_lot_still_emits():
    r = parse_legal_description("Conc 1, Part Lot 101")
    assert r["keys"] == ["CONC1:LOT101"]
