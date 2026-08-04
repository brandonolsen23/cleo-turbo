"""Golden fixtures for description figures + address grouping (approved 2026-08-04).

Real records throughout (source id in test names). Scope rulings by Brandon:
prose figures stay unparsed; trailing name-lines label the preceding group.
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from classifier.description import classify_description
from engines.rt.address_normalizer.group import group_addresses


# ── Description figures ────────────────────────────────────────────────────

def test_rt79077_headline_and_two_named_blocks():
    lines = [
        "2 Retail Power Centres - 1 storey; 46 tenants 553,583 sf @ $309",
        "",
        "WINSTON CHURCHILL POWER CENTRE",
        "32 tenants, 233,581 sf on 25.33 acres",
        "99.5% leased",
        "",
        "ERIN MILLS POWER CENTRE",
        "14 tenants, 320,002 sf on 29.49 acres",
        "100% leased",
        "",
        "Major tenants include: RONA, Sears Home, Cineplex Famous Players",
    ]
    r = classify_description(lines)
    figs = r['figures']
    assert len(figs) == 3
    h = figs[0]
    assert h['scope'] == 'headline'
    assert h['label'] == "2 Retail Power Centres"
    assert h['storeys'] == 1.0
    assert h['unit_count'] == 46 and h['unit_type'] == 'tenant'
    assert h['size_sf'] == 553583
    assert h['price_at'] == 309
    wc, em = figs[1], figs[2]
    assert wc['name'] == "WINSTON CHURCHILL POWER CENTRE"
    assert (wc['unit_count'], wc['size_sf'], wc['acres'], wc['leased_pct']) == (32, 233581, 25.33, 99.5)
    assert em['name'] == "ERIN MILLS POWER CENTRE"
    assert (em['unit_count'], em['size_sf'], em['acres'], em['leased_pct']) == (14, 320002, 29.49, 100.0)


def test_rt169845_headline_only_prose_ignored():
    lines = [
        "Office Bldg: 2.5 storey; 4,326 sf @ $971",
        "",
        "4,326 sf incudes walkout basement space",
        "",
        "Purchased as an investment.",
    ]
    figs = classify_description(lines)['figures']
    assert len(figs) == 1
    h = figs[0]
    assert h['label'] == "Office Bldg"
    assert h['storeys'] == 2.5
    assert h['size_sf'] == 4326
    assert h['price_at'] == 971


def test_rt73856_headline_with_acreage():
    figs = classify_description(
        ["Former Used Car Dealership/Land - 12,500 sf on about 3.8 Ac",
         "", "2 buildings - 5,000 sf and 7,500 sf", "Vacant"])['figures']
    assert len(figs) == 1
    assert figs[0]['size_sf'] == 12500
    assert figs[0]['acres'] == 3.8


def test_rt38107_beds_unit_type():
    figs = classify_description(
        ["Lodging Home - 3 storey; 22 beds 5,500 sf",
         "Coach House - 2 storey; about 1,500 sf"])['figures']
    assert figs[0]['unit_count'] == 22 and figs[0]['unit_type'] == 'bed'
    assert figs[0]['size_sf'] == 5500


def test_no_figures_returns_empty():
    r = classify_description(["Purchased for future development."])
    assert r['figures'] == []
    assert r['description'] == "Purchased for future development."


# ── Address grouping ───────────────────────────────────────────────────────

def _addr(t, display):
    return {'type': t, 'display': display}


def test_rt79077_two_named_groups():
    addrs = [
        _addr('street_name_only', 'Winston Churchill Power Centre'),
        _addr('street_address', '2825-2975 Eglinton Avenue West'),
        _addr('street_address', '2955-2965 Hazelton Place'),
        _addr('street_address', '5045-5055 Plantation Place'),
        _addr('street_name_only', 'Erin Mills Power Centre'),
        _addr('street_address', '3047-3055 Vega Boulevard'),
    ]
    groups = group_addresses(addrs)
    assert [g['name'] for g in groups] == [
        'Winston Churchill Power Centre', 'Erin Mills Power Centre']
    assert [g['address_count'] for g in groups] == [3, 1]
    assert [a['group_index'] for a in addrs] == [0, 0, 0, 0, 1, 1]
    assert addrs[0]['group_role'] == 'name'
    assert addrs[1]['group_role'] == 'address'


def test_rt39281_trailing_labels_attach_to_preceding_address():
    addrs = [
        _addr('street_address', '185 The West Mall'),
        _addr('street_name_only', 'Westmetro Corp Centre'),
        _addr('street_name_only', 'Phase 3'),
    ]
    groups = group_addresses(addrs)
    assert len(groups) == 1
    assert groups[0]['name'] == 'Westmetro Corp Centre Phase 3'
    assert groups[0]['address_count'] == 1
    assert addrs[1]['group_role'] == 'label'
    assert addrs[2]['group_role'] == 'label'


def test_name_plus_legals_single_group():
    addrs = [
        _addr('street_name_only', 'Springridge Farms'),
        _addr('legal_description', 'Conc 4, Part Lots 18 & 19'),
        _addr('legal_description', 'Plan 41R-8881, Parts 1-3'),
    ]
    groups = group_addresses(addrs)
    assert len(groups) == 1
    assert groups[0]['name'] == 'Springridge Farms'
    assert groups[0]['legal_count'] == 2
    assert addrs[1]['group_role'] == 'legal'


def test_single_address_trivial_group():
    addrs = [_addr('street_address', '611 Hespeler Road')]
    groups = group_addresses(addrs)
    assert len(groups) == 1
    assert groups[0]['name'] is None
    assert groups[0]['address_count'] == 1
    assert addrs[0]['group_index'] == 0
