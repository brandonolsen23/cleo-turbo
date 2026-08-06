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
        for piece in _split_commas(segment):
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
