"""
Split an owner/party string into the individual parties on title.

Getting this wrong fuses real companies into one that does not exist. GW's
60 Elm St record lists

    THE TDL GROUP CORP.; MIKE HUTCHINSON PROPERTIES INCORPORATED

as a single string. Fingerprinted whole, Tim Hortons' parent and a local
operator become one entity that owns nothing. 25% of GW records carry two or
more parties like this.

The hard part is the comma, which means two different things:

    DO, TAM MINH                                   one person  (LAST, FIRST)
    THE TDL GROUP LTD, MIKE HUTCHINSON ... INC     two companies
    SHARMA, VISHVA NATH, SHARMA, KAMLESH KUMARI    two people  (LAST, FIRST ×2)

Measured on the GW corpus:

    registry field   `;` always separates; `,` is always LAST, FIRST
    MPAC field       no semicolons; `,` separates only when a corporate
                     suffix precedes it, otherwise it is a personal name
                     and may repeat in LAST, FIRST pairs

So semicolons are split unconditionally and commas are decided by evidence.
When the evidence is ambiguous the string is left whole — a missed split
leaves one real name, a wrong split invents two fake ones.
"""

import re

# Suffixes that mark the end of a company name. If one of these sits
# immediately before a comma, the comma is separating two parties.
_CORP_SUFFIX = (
    r"(?:INC|LTD|LIMITED|LIMITEE|CORP|CORPORATION|CO|COMPANY|HOLDINGS?|"
    r"ENTERPRISES?|PROPERTIES|GROUP|LP|LLP|LLC|ULC|TRUST|ASSOCIATION|"
    r"CHURCH|SOCIETY|FOUNDATION|PARTNERSHIP|NOMINEE|REALTY|DEVELOPMENTS?|"
    r"INVESTMENTS?|MANAGEMENT|VENTURES?|CAPITAL|FARMS?|CONSTRUCTION)"
)

_RE_SUFFIX_COMMA = re.compile(rf"\b{_CORP_SUFFIX}\.?\s*,", re.I)
_RE_HAS_CORP = re.compile(rf"\b{_CORP_SUFFIX}\b\.?", re.I)
_RE_NUMBERED_CO = re.compile(r"\b\d{6,9}\s+(?:ONTARIO|CANADA|B\.?C\.?)\b", re.I)

# Trailing noise GW leaves on names.
_TRAILING = re.compile(r"[\s;,]+$")


def _clean(name):
    n = _TRAILING.sub("", (name or "").strip())
    return re.sub(r"\s+", " ", n).strip()


def classify(name):
    """'org' or 'person'. Used to keep company and human names apart."""
    n = (name or "").upper()
    if not n:
        return None
    if _RE_NUMBERED_CO.search(n) or _RE_HAS_CORP.search(n):
        return "org"
    # "LAST, FIRST" with no corporate marker reads as a person.
    if re.fullmatch(r"[A-Z][A-Z'\-\. ]+,\s*[A-Z][A-Z'\-\. ]+", n):
        return "person"
    if "," in n:
        return "person"
    return "org"


# Trailers that describe a party's CAPACITY or profession rather than naming
# another party. RT's care_of / law_firm / owner_side fields are full of them;
# GW's owner field is not. Splitting on these invents entities like
# "Barristers & Solicitors", "in Trust" and "Receiver".
_DESCRIPTORS = {
    "IN TRUST", "TRUST", "TRUSTEE", "TRUSTEES", "RECEIVER", "RECEIVER MANAGER",
    "BARRISTERS", "SOLICITORS", "BARRISTERS SOLICITORS",
    "BARRISTERS & SOLICITORS", "BARRISTERS AND SOLICITORS",
    "ESTATE", "ESTATE TRUSTEE", "EXECUTOR", "EXECUTRIX", "ADMINISTRATOR",
    "LLC", "LLP", "LP", "INC", "LTD", "LIMITED", "CORP", "CORPORATION",
    "GP", "ULC", "NA", "N/A", "ATTN", "C/O", "IN RECEIVERSHIP",
    "AS TRUSTEE", "AS RECEIVER", "GENERAL PARTNER", "NOMINEE",
}
_RE_UNIT_ONLY = re.compile(
    r"^(?:STE|SUITE|UNIT|APT|FLOOR|FL|PO BOX|BOX|RR)\b", re.I)


# A piece that OPENS with one of these is describing the party before it —
# a capacity, a trade name, a place — not naming a new one.
#   "Price Waterhouse Ltd, as Receiver of Bramalea Inc"
#   "CIBC Mortgages Inc, Trading as Firstline Mortgages"
#   "Laurentian Trust of Canada Inc, in Trust for RRSP B-0387"
_RE_CONTINUATION = re.compile(
    r"^(?:AS|IN|OF|FOR|TRADING|CARRYING|OPERATING|DBA|D/B/A|C\.?O\.?B\.?|BY|AND|&|"
    r"ITS|THEIR|AN?\b|TRUSTEE|RECEIVER|EXECUTOR|ADMINISTRATOR|"
    r"THE\s+(?:SUCCESSOR|ASSIGNEE|TRUSTEE|RECEIVER))\b",
    re.I)
# A piece that is only a corporate suffix, optionally with a parenthetical
# gloss: "ULC (An Alberta ULC)". That is the tail of one name, not a party.
_RE_SUFFIX_ONLY = re.compile(
    rf"^{_CORP_SUFFIX}\.?(?:\s*\(.*\))?$", re.I)


def _looks_like_a_party(text):
    """Could this stand alone as a registered name?

    Deliberately strict. Requires an explicit corporate marker — a suffix or a
    numbered company — or an unambiguous "LAST, FIRST" personal form. Anything
    softer than that produced roughly 45% wrong splits on RT's owner_side
    field, where names carry capacity clauses, trade names and place names
    that read like second parties but are not.
    """
    t = _clean(text)
    if not t or len(t) < 3:
        return False
    up = re.sub(r"[.,]", "", t.upper()).strip()
    if up in _DESCRIPTORS:
        return False
    if _RE_UNIT_ONLY.match(t) or _RE_CONTINUATION.match(t):
        return False
    if _RE_SUFFIX_ONLY.match(t):
        return False
    if _RE_NUMBERED_CO.search(up):
        return True
    if _RE_HAS_CORP.search(up):
        # "ING Realty Management" + "LLC" — the suffix alone is not a party.
        stripped = re.sub(rf"\b{_CORP_SUFFIX}\b\.?", "", up).strip()
        # "Canada, Ltd" — a country plus a suffix is the tail of one name.
        if stripped in ("CANADA", "ONTARIO", "AMERICA", "USA", "US"):
            return False
        return bool(stripped)
    # "LAST, FIRST" personal form, and nothing looser. Tested against the
    # original text — `up` has had its commas stripped.
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z'\-\. ]+,\s*[A-Za-z][A-Za-z'\-\. ]+",
                             t.strip()))


def _split_commas(segment):
    """Decide what the commas in one segment mean."""
    if "," not in segment:
        return [segment]

    # A corporate suffix immediately before a comma is a real separator.
    if _RE_SUFFIX_COMMA.search(segment):
        parts, last = [], 0
        for m in _RE_SUFFIX_COMMA.finditer(segment):
            cut = m.end() - 1          # keep the suffix, drop the comma
            parts.append(segment[last:cut])
            last = m.end()
        parts.append(segment[last:])
        return [p for p in parts if p.strip()]

    tokens = [t.strip() for t in segment.split(",") if t.strip()]

    # "LAST, FIRST, LAST, FIRST" — an even run of short, non-corporate
    # tokens pairs up into people.
    if len(tokens) >= 4 and len(tokens) % 2 == 0 and not _RE_HAS_CORP.search(segment):
        return [f"{tokens[i]}, {tokens[i + 1]}" for i in range(0, len(tokens), 2)]

    # Anything else stays whole: "DO, TAM MINH" is one person, and an
    # ambiguous string is safer intact than wrongly halved.
    return [segment]


def split_parties(raw):
    """Split an owner string into individual parties.

    Returns a list of {name, kind, raw} preserving source order. Duplicates
    are collapsed. An empty or placeholder value returns [].
    """
    s = _clean(raw)
    if not s or s.upper() in ("N/A", "NA", "NONE", "UNKNOWN", "-"):
        return []

    out, seen = [], set()
    # Semicolons always separate.
    for segment in s.split(";"):
        segment = _clean(segment)
        if not segment:
            continue
        pieces = _split_commas(segment)
        # A comma split is only accepted when EVERY piece could stand alone as
        # a party. Otherwise the comma was punctuation inside one name and the
        # segment is kept whole. This is what stops
        # "Aird & Berlis LLP, Barristers & Solicitors" becoming two entities.
        if len(pieces) > 1 and not all(_looks_like_a_party(p) for p in pieces):
            pieces = [segment]
        for piece in pieces:
            name = _clean(piece)
            if not name or name.upper() in ("N/A", "NA"):
                continue
            key = name.upper()
            if key in seen:
                continue
            seen.add(key)
            out.append({"name": name, "kind": classify(name), "raw": s})
    return out


def is_truncated(raw):
    """GW's summary card clips long owner lists with an ellipsis."""
    return bool(raw) and _clean(raw).endswith(("...", "…"))
