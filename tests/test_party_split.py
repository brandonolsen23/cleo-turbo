"""Party splitting.

Fusing two companies into one entity is worse than most parsing errors: the
result is a name nobody registered, owning property nobody owns, matching
nothing. Splitting a personal name in half is equally bad in the other
direction.

Every fixture is a real owner string from the GW corpus.
"""

import pytest

from cleo.parties import classify, is_truncated, split_parties


def names(raw):
    return [p["name"] for p in split_parties(raw)]


# ------------------------------------------------------------- semicolons

def test_semicolon_always_separates():
    """60 Elm St: Tim Hortons' parent and a local operator, one string."""
    assert names("THE TDL GROUP CORP.; MIKE HUTCHINSON PROPERTIES INCORPORATED") == [
        "THE TDL GROUP CORP.", "MIKE HUTCHINSON PROPERTIES INCORPORATED"]


def test_semicolon_mixed_org_and_person():
    r = split_parties("RE-PETE SALES LTD.; BECKER, PETER RALPH")
    assert [p["name"] for p in r] == ["RE-PETE SALES LTD.", "BECKER, PETER RALPH"]
    assert [p["kind"] for p in r] == ["org", "person"]


def test_semicolon_two_people():
    assert names("BOSHNICK, PAUL; BOSHNICK, HELEN") == [
        "BOSHNICK, PAUL", "BOSHNICK, HELEN"]


# ------------------------------------------------------ the ambiguous comma

def test_comma_in_a_personal_name_does_not_split():
    """'DO, TAM MINH' is one person. Splitting invents two."""
    assert names("DO, TAM MINH") == ["DO, TAM MINH"]


def test_comma_after_corporate_suffix_does_split():
    assert names("THE TDL GROUP LTD, MIKE HUTCHINSON ENTERPRISES (1999) INC") == [
        "THE TDL GROUP LTD", "MIKE HUTCHINSON ENTERPRISES (1999) INC"]


def test_comma_between_two_limiteds():
    assert names("AVONDALE STORES LIMITED, ALLIED BUSINESS HOLDINGS LTD") == [
        "AVONDALE STORES LIMITED", "ALLIED BUSINESS HOLDINGS LTD"]


def test_last_first_pairs_split_into_people():
    """'SHARMA, VISHVA NATH, SHARMA, KAMLESH KUMARI' is two people."""
    assert names("SHARMA, VISHVA NATH, SHARMA, KAMLESH KUMARI") == [
        "SHARMA, VISHVA NATH", "SHARMA, KAMLESH KUMARI"]


def test_last_first_pairs_different_surnames():
    assert names("VOISIN, CYNTHIA, HAACK, BRIAN") == [
        "VOISIN, CYNTHIA", "HAACK, BRIAN"]


def test_three_token_personal_name_stays_whole():
    """Odd token count with no corporate marker — ambiguous, so leave it."""
    assert names("WAITE, ANITA TARA ISABELLA") == ["WAITE, ANITA TARA ISABELLA"]


def test_corporate_name_containing_of_does_not_split():
    assert names("THE CORPORATION OF THE CITY OF KINGSTON") == [
        "THE CORPORATION OF THE CITY OF KINGSTON"]


# ------------------------------------------------------------ classification

def test_numbered_company_is_an_org():
    assert classify("1000925148 ONTARIO INC.") == "org"


def test_bare_numbered_company_is_an_org():
    assert classify("2760384 ONTARIO INC") == "org"


def test_last_first_is_a_person():
    assert classify("BECKER, PETER RALPH") == "person"


def test_suffixed_name_is_an_org():
    assert classify("SKYDEV HANOVER GP INC") == "org"


# ------------------------------------------------------------- degenerate

def test_placeholder_values_yield_nothing():
    for v in ("N/A", "NA", "", "  ", None, "-"):
        assert split_parties(v) == []


def test_duplicates_are_collapsed():
    assert names("ACME INC.; ACME INC.") == ["ACME INC."]


def test_trailing_semicolon_is_stripped():
    assert names("MIKE HUTCHINSON ENTERPRISES INC.;") == [
        "MIKE HUTCHINSON ENTERPRISES INC."]


def test_truncation_detected():
    assert is_truncated("THE TDL GROUP CORP.; MIKE HUTCHINSON PROPERTIES IN...")
    assert not is_truncated("THE TDL GROUP CORP.")


def test_raw_is_preserved_on_every_party():
    raw = "THE TDL GROUP CORP.; MIKE HUTCHINSON PROPERTIES INCORPORATED"
    for p in split_parties(raw):
        assert p["raw"] == raw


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


def test_owners_block_present(gw_records):
    n = sum(1 for d in gw_records if (d.get("owners") or {}).get("parties"))
    assert n > 900, f"only {n} records have split owner parties"


def test_multi_party_records_are_split(gw_records):
    n = sum(1 for d in gw_records if (d.get("owners") or {}).get("party_count", 0) > 1)
    assert n > 100, f"only {n} records show more than one party on title"


def test_registry_is_canonical_where_present(gw_records):
    reg = sum(1 for d in gw_records
              if (d.get("owners") or {}).get("source") == "gw_registry")
    assert reg > 900, f"registry canonical on only {reg} records"


def test_every_rendering_is_labelled(gw_records):
    for d in gw_records:
        for r in (d.get("owners") or {}).get("renderings", []):
            assert r.get("source_field") in ("gw_registry", "gw_mpac", "gw_summary")


def test_no_party_name_still_contains_a_separator(gw_records):
    """A surviving ';' means two companies fused into one entity."""
    for d in gw_records:
        for p in (d.get("owners") or {}).get("parties", []):
            assert ";" not in p["name"], f"unsplit party: {p['name']!r}"
