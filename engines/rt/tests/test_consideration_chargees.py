"""Golden fixtures for chargee list + wrapped-name rules (approved 2026-08-04).

All inputs are REAL assembled consideration_lines (source id in test name).
Finding history: the old "\n-join" behavior was source-faithful (joint chargees
are real); this change structures them as a `chargees` list and rejoins wrapped
long names using the ratified party continuation rules.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from classifier.consideration import classify_consideration


def test_rt79077_joint_chargees_both_charges():
    lines = [
        "cash: $109,190,090     assumed/vtb debt: $61,809,910",
        "",
        "chargee: The Great-West Life Assurance Co",
        "London Life Insurance Co",
        "principal: $13,500,000   rate: 5.12% per annum",
        "registered: 03/03/2006   due: 04/01/2016",
        "",
        "chargee: London Life Insurance Co",
        "The Great-West Life Assurance Co",
        "principal: $9,000,000   rate: 5.87% per annum",
        "registered: 12/07/2004   due: 01/01/2015",
    ]
    r = classify_consideration(lines)
    assert r['cash'] == 109190090
    assert r['debt'] == 61809910
    assert len(r['charges']) == 2
    c1, c2 = r['charges']
    assert c1['chargees'] == ["The Great-West Life Assurance Co",
                              "London Life Insurance Co"]
    assert c1['principal'] == 13500000
    assert c1['rate'] == "5.12% per annum"
    assert c2['chargees'] == ["London Life Insurance Co",
                              "The Great-West Life Assurance Co"]
    assert c2['principal'] == 9000000
    # legacy string preserved
    assert c1['chargee'] == "The Great-West Life Assurance Co\nLondon Life Insurance Co"


def test_rt116277_crown_wrapped_name_joins_to_one_chargee():
    lines = [
        "cash: $8,100,000     assumed/vtb debt: $18,972,913",
        "",
        "chargee: Her Majesty the Queen in right of Ontario",
        "as represented by the Minister of",
        "Municipal Affairs and Housing",
        "principal: $18,972,913   rate: X",
        "registered: 05/04/2016   due: 05/04/2036",
        "",
        "chargee: Computershare Trust Company of Canada",
        "principal: $5,615,800   rate: 3.41% per annum.",
        "registered: 05/04/2016   due: 06/01/2036",
    ]
    r = classify_consideration(lines)
    assert len(r['charges']) == 2
    assert r['charges'][0]['chargees'] == [
        "Her Majesty the Queen in right of Ontario as represented by "
        "the Minister of Municipal Affairs and Housing"
    ]
    assert r['charges'][1]['chargees'] == ["Computershare Trust Company of Canada"]


def test_rt14204_wrap_plus_joint_plus_named_individuals():
    lines = [
        "cash: $1,000,000     assumed/vtb debt: $0",
        "",
        "chargee: Bank of Montreal",
        "principal: $3,000,000   rate: Prime plus 5.0% per annum.",
        "registered: 04/03/2019   due: on demand",
        "",
        "Named Individual(s)",
        "principal: $200,000",
        "registered: 04/03/2019   due: 04/01/2021",
        "",
        "chargee: ASM Mortgages Inc in its capacity as",
        "General Partner of ASM Limited Partnership",
        "MJC Investment Corp",
        "principal: $1,400,000   rate: 7.75% per annum.",
        "registered: 04/04/2019   due: 10/02/2019",
    ]
    r = classify_consideration(lines)
    assert len(r['charges']) == 3
    assert r['charges'][0]['chargees'] == ["Bank of Montreal"]
    assert r['charges'][1]['chargees'] == ["Named Individual(s)"]
    assert r['charges'][1]['principal'] == 200000
    # "…in its capacity as" ends with a continuation word → wrapped join;
    # "MJC Investment Corp" has no continuation marker → joint chargee.
    assert r['charges'][2]['chargees'] == [
        "ASM Mortgages Inc in its capacity as General Partner of ASM Limited Partnership",
        "MJC Investment Corp",
    ]


def test_rt85113_two_joint_lenders_stay_separate_entries():
    lines = [
        "cash: $2,000,000     assumed/vtb debt: $6,250,000",
        "",
        "chargee: MCAP Financial Corp",
        "Terra Firma Capital Corp",
        "principal: $14,000,000   rate: 8.90% per annum",
        "registered: 05/11/2012   due: on demand",
        "",
        "chargee: Wendelyn Financial Ltd",
        "principal: $6,250,000   rate: 6.0% per annum until 4/30/2013, then 10.0% per annum",
        "registered: 05/11/2012   due: on demand",
    ]
    r = classify_consideration(lines)
    assert r['charges'][0]['chargees'] == ["MCAP Financial Corp",
                                           "Terra Firma Capital Corp"]
    assert r['charges'][1]['chargees'] == ["Wendelyn Financial Ltd"]
    assert r['charges'][1]['due'] == "on demand"


def test_simple_single_charge_regression():
    lines = [
        "cash: $949,895 assumed/vtb debt: $0",
        "",
        "chargee: Bank of Montreal",
        "principal: $2,490,000   rate: Prime plus 5.0% per annum.",
        "registered: 05/06/2014   due: on demand",
    ]
    r = classify_consideration(lines)
    assert len(r['charges']) == 1
    c = r['charges'][0]
    assert c['chargees'] == ["Bank of Montreal"]
    assert c['chargee'] == "Bank of Montreal"
    assert c['principal'] == 2490000
    assert c['registered'] == "05/06/2014"
