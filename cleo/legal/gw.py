"""
GeoWarehouse legal-description dialect.

GW writes one flat, space-separated string. RT writes one fragment per line.
That difference is the whole reason this is a separate module: RT's line-based
parser keeps the current plan alive across lines, so pointed at GW text it
attributes one plan's parts to another.

    CON 2 PT LOT 19 PLAN 363 LOT 17 RP 13R7727 PARTS 1,2 BLOCK 467

    RT parser  -> 363:PT1  363:PT2  363:LOT19  363:LOT17  363:BLK467
                  (four of five wrong)

    correct    -> CON 2        part lot 19
                  PLAN 363     lot 17
                  RP 13R7727   parts 1, 2
                  BLOCK 467    on plan 363

Rule that fixes it: a designator token opens a NEW segment. Units bind only to
the segment currently open. Never carry a designator across a new one.

Vocabulary observed in the corpus (1,035 descriptions):

    designators   PLAN, PL, RP, RCP, CON, RANGE, TWP LOT, bare 30R-5666
    units         LOT/LOTS, PT LOT, PART/PARTS/PTS, BLK/BLKS, PT BLK
    ranges        "1 TO 3", "53 TO 56", "LOT 31 TO LOT 33"
    separators    AND, &, comma, bare space
    qualifiers    N S E W NS NDR NTR NLR SLT SC, "S FRONT ST", UNREG, NOW
    townships     GRANTHAM, BENTINCK, YARMOUTH, TRAFALAGAR prefixing CON
    letter units  BLK Y, BLK X, LOTS K AND J, PT LOTS 7,B
"""

import re

from .types import (
    CONCESSION,
    CONDO,
    LegalIdentifier,
    PLAN,
    RANGE,
    TOWNSHIP_LOT,
    UNKNOWN,
)

_MAX_RANGE = 400

# Plan designators. Order matters — longest/most specific first.
_RE_CONDO = re.compile(r"\b(?:CONDO(?:MINIUM)?\s+PLAN|CCP|LCP|MTCP|PSCP|TSCP|YCP|YRCP|WSCP|DSCP|HSCP|OCP|PCP|SCP|BCP|NCP|ECP|FSCP|GSCP)\s*(\d{1,6})\b")
_RE_RP = re.compile(r"\bR(?:P|CP)\s*((?:\d{1,3}[A-Z]{1,3}-?\s?\d{1,6})|(?:CTA\s*\d{1,6})|(?:\d{1,6}))\b")
_RE_PLAN = re.compile(r"\bPL(?:AN)?\s*((?:\d{1,3}[A-Z]{1,3}-?\s?\d{1,6})|(?:[A-Z]{1,3}-?\s?\d{1,6})|(?:\d{1,6}))\b")
# A plan can appear with no PLAN/RP prefix at all: "PT LOT 133 59R10308 PTS 1,2".
# digits-letters-digits is distinctive enough not to collide with a lot number.
_RE_BARE_PLAN = re.compile(r"\b(\d{1,3}[A-Z]{1,3}-?\d{1,6})\b")
_RE_CON = re.compile(r"\bCON(?:CESSION)?\s+([0-9]{1,3}|[A-Z]{1,4})\b")
_RE_RANGE = re.compile(r"\bRANGE\s+([0-9]{1,3}|[A-Z]{1,4})\b")
_RE_TWP_LOT = re.compile(r"\b(?:PT\s+)?TWP\s+LOTS?\b")

# Units.
_RE_PT_LOT = re.compile(r"\bP(?:AR)?TS?\s+LOTS?\b|\bPT\s+LTS?\b")
_RE_LOT = re.compile(r"\bLOTS?\b|\bLTS?\b")
_RE_PART = re.compile(r"\bP(?:AR)?TS?\b")
_RE_BLOCK = re.compile(r"\bBLK?S?\b|\bBLOCKS?\b")

_RE_INST = re.compile(r"\bINST(?:RUMENT)?\s*(?:NO\.?)?\s*([A-Z0-9\-]+)\b")

# Directional / street qualifiers that must never be read as unit values.
_QUALIFIERS = {
    "N", "S", "E", "W", "NS", "EW", "NE", "NW", "SE", "SW",
    "NDR", "NTR", "SDR", "STR", "NLR", "SLR", "SLT", "SC", "EHS", "WHS",
    "UNREG", "NOW", "AND", "ALLOW", "RD", "ROW", "PT", "PART", "PARTS",
    "PTS", "TO", "OF", "THE", "IN", "ON", "AS",
}

_TOKEN = re.compile(r"[A-Z0-9][A-Z0-9\-/&,\.]*")


def _norm_plan(raw):
    return re.sub(r"\s+", "", (raw or "")).upper()


def plan_type_for(plan):
    if not plan:
        return None
    if re.fullmatch(r"\d{1,3}[A-Z]?R-?\d{1,6}", plan):
        return "reference"
    if re.fullmatch(r"(?:\d{1,3})?M-?\d{1,6}", plan):
        return "subdivision"
    if re.fullmatch(r"\d{1,6}", plan):
        return "registered"
    return "other"


def expand_values(text):
    """'1 TO 3, 5 & 7' -> [1,2,3,5,7];  'K AND J' -> ['K','J']

    GW writes ranges as "TO" and separates with spaces, commas, & or AND.
    Letter units (BLK Y, LOTS K AND J) are real and must survive as strings.
    """
    if not text:
        return []
    s = re.sub(r"\s*&\s*|\s+AND\s+|\s*,\s*", " , ", str(text).upper())
    s = re.sub(r"\s+TO\s+", " TO ", s)
    out, seen = [], set()

    def add(v):
        if v not in seen:
            seen.add(v)
            out.append(v)

    tokens = [t for t in re.split(r"[\s,]+", s) if t]
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t == "TO":
            i += 1
            continue
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        nxt2 = tokens[i + 2] if i + 2 < len(tokens) else None
        # "1 TO 3"
        if nxt == "TO" and nxt2 and t.isdigit() and nxt2.isdigit():
            a, b = int(t), int(nxt2)
            if a <= b and (b - a) < _MAX_RANGE:
                for n in range(a, b + 1):
                    add(n)
            i += 3
            continue
        # "1-3"
        m = re.fullmatch(r"(\d+)-(\d+)", t)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a <= b and (b - a) < _MAX_RANGE:
                for n in range(a, b + 1):
                    add(n)
            i += 1
            continue
        if t.isdigit():
            add(int(t))
        elif re.fullmatch(r"[A-Z]", t) and t not in {"A"} | _QUALIFIERS - {"A"}:
            add(t)
        elif re.fullmatch(r"[A-Z]", t) and t not in _QUALIFIERS:
            add(t)
        i += 1
    return out


def _find_designators(text):
    """Every designator with its span, in order of appearance."""
    found = []
    for rx, kind in (
        (_RE_CONDO, CONDO),
        (_RE_RP, PLAN),
        (_RE_PLAN, PLAN),
        (_RE_CON, CONCESSION),
        (_RE_RANGE, RANGE),
        (_RE_BARE_PLAN, PLAN),
    ):
        for m in rx.finditer(text):
            found.append((m.start(), m.end(), kind, m.group(1)))
    for m in _RE_TWP_LOT.finditer(text):
        found.append((m.start(), m.end(), TOWNSHIP_LOT, "TWP"))

    # Drop designators that sit inside an earlier, longer match
    # (e.g. PLAN inside "RP 40R22242" should not fire twice).
    found.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    kept = []
    for d in found:
        if kept and d[0] < kept[-1][1]:
            continue
        kept.append(d)
    return kept


def _leading_township(text, start):
    """A bare capitalised word immediately before CON scopes it to a township."""
    head = text[:start].strip()
    if not head:
        return None
    last = head.split()[-1]
    if re.fullmatch(r"[A-Z]{4,}", last) and last not in _QUALIFIERS:
        return last
    return None


# "PT BLK X" is a portion of block X, not part X. Must be tested before both
# the bare BLOCK and the bare PART patterns.
_RE_PT_BLOCK = re.compile(r"\bP(?:AR)?TS?\s+BLK?S?\b|\bP(?:AR)?TS?\s+BLOCKS?\b")

# Ordered most specific first. A single left-to-right scan finds every unit
# marker in the segment; each marker owns the text up to the NEXT marker.
# Blanking text as we go (the previous approach) destroyed the boundaries and
# let "PARTS 1,2 BLOCK 467" read 467 as a part as well as a block.
_UNIT_PATTERNS = (
    ("pt_lot", _RE_PT_LOT),
    ("pt_block", _RE_PT_BLOCK),
    ("block", _RE_BLOCK),
    ("part", _RE_PART),
    ("lot", _RE_LOT),
)


def _unit_markers(segment):
    """Every unit marker in the segment, non-overlapping, in order."""
    found = []
    for kind, rx in _UNIT_PATTERNS:
        for m in rx.finditer(segment):
            found.append((m.start(), m.end(), kind))
    # Longest match wins where two patterns start at the same place, and drop
    # anything nested inside a match already kept.
    found.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    kept = []
    for f in found:
        if kept and f[0] < kept[-1][1]:
            continue
        kept.append(f)
    return kept


def _units_from(segment, ident):
    """Attach every unit mentioned in this segment to `ident`."""
    markers = _unit_markers(segment)

    for i, (start, end, kind) in enumerate(markers):
        stop = markers[i + 1][0] if i + 1 < len(markers) else len(segment)
        values = expand_values(segment[end:stop])
        if not values:
            continue
        if kind == "pt_lot":
            ident.part_lot = True
            target = ident.lots
        elif kind == "lot":
            target = ident.lots
        elif kind in ("block", "pt_block"):
            if kind == "pt_block":
                ident.part_lot = True
            target = ident.blocks
        else:
            target = ident.parts
        for v in values:
            if v not in target:
                target.append(v)

    for q in _QUALIFIERS:
        if q in ("AND", "TO", "PT", "PART", "PARTS", "PTS", "OF", "THE",
                 "IN", "ON", "AS"):
            continue
        if re.search(rf"\b{q}\b", segment) and q not in ident.qualifiers:
            ident.qualifiers.append(q)


def parse(text):
    """Parse a GeoWarehouse legal description into identifiers."""
    from .keys import build_keys

    raw = (text or "").strip()
    if not raw:
        return [], [], "unparsed"

    s = re.sub(r"\s+", " ", raw.upper())
    instruments = [i for i in _RE_INST.findall(s)]

    designators = _find_designators(s)
    idents = []

    if not designators:
        # No designator at all — units with nothing to hang on.
        ident = LegalIdentifier(designator_class=UNKNOWN, raw=raw)
        _units_from(s, ident)
        if ident.has_content():
            idents.append(ident)
        return idents, instruments, ("partial" if ident.has_content() else "unparsed")

    for i, (start, end, kind, value) in enumerate(designators):
        seg_end = designators[i + 1][0] if i + 1 < len(designators) else len(s)
        segment = s[end:seg_end]

        ident = LegalIdentifier(designator_class=kind, raw=s[start:seg_end].strip())
        if kind in (PLAN, CONDO):
            ident.plan = _norm_plan(value)
            ident.plan_type = CONDO if kind == CONDO else plan_type_for(ident.plan)
            ident.designator = ident.plan
        elif kind == CONCESSION:
            ident.concession = value.strip()
            ident.township = _leading_township(s, start)
            # Trailing directional belongs to the concession, not a unit.
            mq = re.match(r"\s*((?:N|S|E|W|NS|NDR|NTR|NLR|SLR|SDR|STR)\b\s*)+", segment)
            if mq:
                ident.concession = f"{ident.concession} {mq.group(0).strip()}".strip()
                segment = segment[mq.end():]
            ident.designator = f"CON {ident.concession}"
        elif kind == RANGE:
            ident.concession = f"RANGE {value.strip()}"
            mq = re.match(r"\s*((?:N|S|E|W|NLR|SLR)\b\s*)+", segment)
            if mq:
                ident.concession = f"{ident.concession} {mq.group(0).strip()}".strip()
                segment = segment[mq.end():]
            ident.designator = ident.concession
        elif kind == TOWNSHIP_LOT:
            ident.designator = "TWP LOT"

        _units_from(segment, ident)
        if instruments:
            ident.instruments = list(instruments)
        if ident.has_content():
            idents.append(ident)

    status = "parsed" if any(
        (x.parts or x.lots or x.blocks or x.units) for x in idents) else (
        "partial" if idents else "unparsed")
    return idents, instruments, status
