"""Golden fixtures for party continuation rules R1/R2/R3 (ratified 2026-08-04).

Every case is a REAL record's party_lines (source id in the test name) except
the synthetic chain regression. Rules doc: docs/gate-a-rt-clean-plan.md Part 2;
protocol: evidence -> rule sign-off -> fixtures -> corpus diff -> approval.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from classifier.parties import classify_parties


def names(result):
    return [p['name'] for p in result['parties']]


# ── R1: paren continuations ────────────────────────────────────────────────

def test_r1_rt79077_buyer_three_spvs_and_phone():
    lines = [
        "Canadian Property Holdings",
        "(Winston Churchill One) Inc",
        "Canadian Property Holdings",
        "(Winston Churchill Two) Inc",
        "Canadian Property Holdings (Ontario) Inc     416-628-7798",
    ]
    r = classify_parties(lines, trade_name="CREIT")
    assert names(r) == [
        "Canadian Property Holdings (Winston Churchill One) Inc",
        "Canadian Property Holdings (Winston Churchill Two) Inc",
        "Canadian Property Holdings (Ontario) Inc",
    ]
    assert r['phone'] == "416-628-7798"
    assert r['trade_name'] == "CREIT"


def test_r1_rt184520_bare_paren_tail():
    r = classify_parties(["Lighthouse Tabernacle Church", "(Apostolic)"])
    assert names(r) == ["Lighthouse Tabernacle Church (Apostolic)"]


def test_r1_rt173058_paren_led_first_party_untouched():
    r = classify_parties(["(Clare) Weber's Fabricating Ltd"])
    assert names(r) == ["(Clare) Weber's Fabricating Ltd"]


# ── R2: "&"-led lines — join vs separate by completeness ───────────────────

def test_r2_rt181578_truncated_name_joins():
    r = classify_parties(["Pyramid Properties Management", "& Construction Inc"])
    assert names(r) == ["Pyramid Properties Management & Construction Inc"]


def test_r2_rt12488_complete_name_separate_co_party():
    r = classify_parties(["Regional Shopping Centres Ltd", "& OMERS Realty Corp"])
    assert names(r) == ["Regional Shopping Centres Ltd", "OMERS Realty Corp"]


def test_r2_rt12581_receiver_stays_separate():
    r = classify_parties([
        "Price Waterhouse Ltd, as Receiver of Bramalea Inc",
        "& The Manufacturers Life Insurance Co",
    ])
    assert names(r) == [
        "Price Waterhouse Ltd, as Receiver of Bramalea Inc",
        "The Manufacturers Life Insurance Co",
    ]


def test_r2_rt12644_person_list_joins():
    r = classify_parties(["Trudy, Mathew & Robert Weigand", "& Anita Halverson"])
    assert names(r) == ["Trudy, Mathew & Robert Weigand & Anita Halverson"]


# ── R3: lowercase-led wrapped continuations ────────────────────────────────

def test_r3_rt55088_humber_college_joins():
    r = classify_parties([
        "The Humber College Institute",
        "of Technology and Advanced Learning",
    ])
    assert names(r) == [
        "The Humber College Institute of Technology and Advanced Learning"
    ]


def test_r3_rt121539_french_school_board_joins():
    r = classify_parties(["Conseil des Ecoles Publiques", "de l'Est de l'Ontario"])
    assert names(r) == ["Conseil des Ecoles Publiques de l'Est de l'Ontario"]


def test_r3_rt15205_lowercase_person_names_stay_separate():
    # "gaetano" is not a whitelisted token — two couples, two parties.
    r = classify_parties(["Paolo & Concetta Portante", "gaetano & Lorenzina Gatti"])
    assert names(r) == ["Paolo & Concetta Portante", "gaetano & Lorenzina Gatti"]


def test_r3_chain_of_three_lines_joins_iteratively():
    r = classify_parties([
        "The Corporation of the Town",
        "of Richmond Hill",
        "in the Region of York",
    ])
    assert names(r) == [
        "The Corporation of the Town of Richmond Hill in the Region of York"
    ]


# ── Regression: pre-existing behavior unchanged ────────────────────────────

def test_existing_crown_endings_join_still_works():
    lines = [
        "Her Majesty the Queen in right of",
        "Ontario as represented by the",
        "Minister of Economic Development,",
        "Employment and Infrastructure     416-327-3937",
    ]
    r = classify_parties(lines)
    assert len(r['parties']) == 1
    assert r['phone'] == "416-327-3937"
    assert r['parties'][0]['name'].startswith("Her Majesty the Queen in right of Ontario")


def test_plain_multi_party_unaffected():
    r = classify_parties([
        "The Erin Mills Development Corp",
        "898122 Ontario Inc",
        "Roundhead Holdings Inc     416-736-1808",
    ])
    assert names(r) == [
        "The Erin Mills Development Corp",
        "898122 Ontario Inc",
        "Roundhead Holdings Inc",
    ]
    assert r['phone'] == "416-736-1808"
