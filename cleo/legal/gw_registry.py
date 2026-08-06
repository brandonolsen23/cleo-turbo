"""
GeoWarehouse *land registry* legal-description dialect.

GW carries two legal descriptions and they are not the same text:

    registry    PART OF LOT 7, CONCESSION 10; DESIGNATED AS PARTS 1, 3, 6, 7,
                9, 10 & 11, 41R7145 SUBJECT TO EASEMENT...
    assessment  CON 10 PT LOT 7 RP 41R7145 PARTS 1 3 6 7 9 TO 11

The registry version is the authoritative one — it carries easements,
"subject to" clauses and instrument references the assessment version drops.
It is also a harder grammar, which is why it gets its own dialect rather than
being fed to `gw.py`.

What makes it different from the assessment dialect
---------------------------------------------------
* **`;` separates independent parcels.** Each is its own identifier.
* **`FIRSTLY:` / `SECONDLY:` / `THIRDLY:`** enumerate parcels the same way.
* **Parts can precede the plan**: `PARTS 40, 41 & 42, 20R21623`. The assessment
  dialect always leads with the designator. Binding by "most recent designator"
  is therefore wrong here — units bind to the nearest plan *in the same
  segment*, whichever side it falls on.
* **Instruments carry meaning**: `AS IN RO42722` (source), `EXCEPT OS75744`
  (excluded by instrument, not by part number), `S/T LT295430` (subject to an
  easement), `T/W R231442` (together with).
* **Half lots**: `PT N1/2 LT 5-6 CON 10`.
* **Old registry parcels**: `PCL 1-1, SEC 62M769`.
* Township names appear inline (`CON 4 YARMOUTH`) and scope the concession
  better than the municipality does.

Safety
------
`EXCEPT` here usually removes land identified by an *instrument number*, not by
part. We cannot subtract that geometrically, so an except clause is recorded on
the identifier and its instruments are captured, but it never silently changes
the emitted keys. Where the segment shape is not confidently understood we emit
no key rather than a guessed one — a wrong key joins unrelated land, which is
worse than a missing one.
"""

import re

from .types import (
    CONCESSION,
    LegalIdentifier,
    PLAN,
    UNKNOWN,
)

_MAX_RANGE = 400

# Segment splitters: semicolons, and FIRSTLY:/SECONDLY:/... enumerators.
_ENUM = re.compile(
    r"\b(?:FIRSTLY|SECONDLY|THIRDLY|FOURTHLY|FIFTHLY|SIXTHLY|SEVENTHLY|"
    r"EIGHTHLY|NINTHLY|TENTHLY)\s*:", re.I)

# Plan designators, in priority order.
_RE_PLAN_LABELLED = re.compile(
    r"\bPL(?:AN)?\s*\.?\s*((?:\d{1,3}[A-Z]{1,3}-?\s?\d{1,6})|(?:[A-Z]{1,3}-?\s?\d{1,6})|(?:\d{1,6}))\b",
    re.I)
_RE_PLAN_BARE = re.compile(r"\b(\d{1,3}[A-Z]{1,3}-?\d{1,6})\b")
_RE_SEC = re.compile(r"\bSEC(?:TION)?\s*\.?\s*([A-Z0-9\-]{2,12})\b", re.I)
_RE_CON = re.compile(r"\bCON(?:CESSION)?\s+([0-9]{1,3}|[A-Z][A-Z ]{0,24}?)(?=\s|,|;|$)", re.I)

# Units.
_RE_PT_LOT = re.compile(r"\bP(?:AR)?T\s+(?:[NSEW]\d/\d\s+)?L(?:OT|T)S?\b", re.I)
_RE_LOT = re.compile(r"\bL(?:OT|T)S?\b", re.I)
_RE_PART = re.compile(r"\bP(?:AR)?TS?\b", re.I)
_RE_BLOCK = re.compile(r"\bBL(?:OC)?KS?\b", re.I)

# Instrument clauses. Order matters — longest phrase first.
_RE_EXCEPT = re.compile(r"\b(?:SAVE\s*&?\s*EX(?:CEPT)?|EXCEPT(?:ING)?)\b", re.I)
_RE_ST = re.compile(r"\bS\s*/\s*T\b|\bSUBJECT\s+TO\b", re.I)
_RE_TW = re.compile(r"\bT\s*/\s*W\b|\bTOGETHER\s+WITH\b", re.I)
_RE_ASIN = re.compile(r"\bAS\s+IN\b", re.I)
# Ontario instrument numbers: letters then digits, e.g. RO42722, LT295430, E155359
_RE_INSTRUMENT = re.compile(r"\b([A-Z]{1,4}\d{4,9}[A-Z]?)\b")

_NOT_INSTRUMENTS = {"PT", "LT", "PL", "CON", "BLK", "SEC", "PCL", "RP"}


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
    """'1-24,26-30, 36 & 37' -> [1..24,26..30,36,37]"""
    if not text:
        return []
    s = re.sub(r"\s*&\s*|\s+AND\s+|\s*,\s*", " , ", str(text).upper())
    s = re.sub(r"\s+TO\s+", "-", s)
    out, seen = [], set()

    def add(v):
        if v not in seen:
            seen.add(v)
            out.append(v)

    for tok in re.split(r"[\s,]+", s):
        tok = tok.strip().rstrip(".")
        if not tok:
            continue
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", tok)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a <= b and (b - a) < _MAX_RANGE:
                for n in range(a, b + 1):
                    add(n)
            continue
        if tok.isdigit():
            add(int(tok))
        elif re.fullmatch(r"[A-Z]", tok):
            add(tok)
        else:
            # Anything else ends the value list (a township name, a keyword).
            break
    return out


def _instruments(text):
    out = []
    for m in _RE_INSTRUMENT.finditer(text or ""):
        v = m.group(1).upper()
        if v in _NOT_INSTRUMENTS:
            continue
        if v not in out:
            out.append(v)
    return out


def _segments(text):
    """Split into independent parcels: semicolons and FIRSTLY:/SECONDLY:."""
    s = _ENUM.sub(";", text)
    return [seg.strip() for seg in s.split(";") if seg.strip()]


def _township(segment, con_end):
    """A capitalised word right after CON N scopes it: 'CON 4 YARMOUTH'."""
    tail = segment[con_end:].lstrip(" ,")
    m = re.match(r"([A-Z][A-Z\s]{3,24}?)(?=\s+(?:AS|PT|PART|EXCEPT|S/T|T/W|PL|PLAN)\b|,|$)",
                 tail)
    if not m:
        return None
    cand = m.group(1).strip()
    if cand in ("AS IN", "PART", "PARTS", "EXCEPT"):
        return None
    return cand or None


def _units_in(segment):
    """Every unit marker with its value list, positioned."""
    markers = []
    for kind, rx in (("pt_lot", _RE_PT_LOT), ("block", _RE_BLOCK),
                     ("part", _RE_PART), ("lot", _RE_LOT)):
        for m in rx.finditer(segment):
            markers.append((m.start(), m.end(), kind))
    markers.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    kept = []
    for mk in markers:
        if kept and mk[0] < kept[-1][1]:
            continue
        kept.append(mk)

    out = []
    for i, (start, end, kind) in enumerate(kept):
        stop = kept[i + 1][0] if i + 1 < len(kept) else len(segment)
        out.append((start, kind, expand_values(segment[end:stop])))
    return out


def parse(text):
    """Parse a GW land-registry legal description."""
    raw = (text or "").strip()
    if not raw:
        return [], [], "unparsed"

    full = re.sub(r"\s+", " ", raw.upper())
    all_instruments = _instruments(full)
    identifiers = []

    raw_segments = []
    for segment in _segments(full):
        # EXCEPT applies to what FOLLOWS it, not to the whole parcel.
        # "PT LT 28 CON 4 YARMOUTH AS IN E155359 EXCEPT PT 1, 11R9807" conveys
        # lot 28 and withholds part 1 — marking the whole segment as an
        # exception would drop the lot too.
        m = _RE_EXCEPT.search(segment)
        if m:
            raw_segments.append((segment[:m.start()].strip(), False))
            raw_segments.append((segment[m.end():].strip(), True))
        else:
            raw_segments.append((segment, False))

    for segment, is_exception in raw_segments:
        if not segment:
            continue
        seg_instruments = _instruments(segment)

        # Plans in this segment, with position. Units bind to the nearest one
        # in the SAME segment, on either side — registry text writes
        # "PARTS 40, 41 & 42, 20R21623" as often as the reverse.
        plans = []
        for m in _RE_PLAN_LABELLED.finditer(segment):
            plans.append((m.start(), _norm_plan(m.group(1))))
        for m in _RE_PLAN_BARE.finditer(segment):
            p = _norm_plan(m.group(1))
            if not any(p == e[1] for e in plans):
                plans.append((m.start(), p))
        for m in _RE_SEC.finditer(segment):
            p = _norm_plan(m.group(1))
            if not any(p == e[1] for e in plans):
                plans.append((m.start(), p))
        plans.sort()

        con_m = _RE_CON.search(segment)
        concession = township = None
        if con_m:
            concession = con_m.group(1).strip()
            township = _township(segment, con_m.end())

        units = _units_in(segment)
        if not units and not plans and not concession:
            # An instrument-only clause: "T/W R231442", "S/T LT295430".
            # No parcel units, but it is real information — this parcel
            # benefits from or is burdened by that instrument. Emit an
            # identifier that carries the instruments and the qualifier but
            # produces no match keys.
            if seg_instruments and (_RE_TW.search(segment)
                                    or _RE_ST.search(segment)
                                    or _RE_ASIN.search(segment)):
                ident = LegalIdentifier(
                    designator_class=UNKNOWN, raw=segment,
                    is_exception=is_exception, instruments=seg_instruments)
                if _RE_ST.search(segment):
                    ident.qualifiers.append("SUBJECT_TO")
                if _RE_TW.search(segment):
                    ident.qualifiers.append("TOGETHER_WITH")
                if _RE_ASIN.search(segment):
                    ident.qualifiers.append("AS_IN")
                identifiers.append(ident)
            continue

        by_owner = {}
        for pos, kind, values in units:
            if not values:
                continue
            owner = None
            if plans:
                # Registry convention names the units first and the plan they
                # sit on immediately after: "PARTS 40, 41 & 42, 20R21623",
                # "PT BLK B, PL 7994". So bind FORWARD to the next plan, and
                # only fall back to a preceding one when nothing follows.
                after = [p for p in plans if p[0] > pos]
                if after:
                    owner = after[0][1]
                else:
                    owner = max((p for p in plans if p[0] <= pos),
                                key=lambda pl: pl[0])[1]
            elif concession:
                owner = ("CON", concession)
            if owner is None:
                continue
            by_owner.setdefault(owner, []).append((kind, values))

        # A plan named with no units still deserves an identifier.
        for _pos, p in plans:
            by_owner.setdefault(p, [])
        if concession and not any(isinstance(k, tuple) for k in by_owner):
            by_owner.setdefault(("CON", concession), [])

        for owner, unit_list in by_owner.items():
            ident = LegalIdentifier(raw=segment, is_exception=is_exception,
                                    instruments=seg_instruments)
            if isinstance(owner, tuple):
                ident.designator_class = CONCESSION
                ident.concession = owner[1]
                ident.township = township
                ident.designator = f"CON {owner[1]}"
            else:
                ident.designator_class = PLAN
                ident.plan = owner
                ident.plan_type = plan_type_for(owner)
                ident.designator = owner
            for kind, values in unit_list:
                target = {"pt_lot": ident.lots, "lot": ident.lots,
                          "block": ident.blocks, "part": ident.parts}[kind]
                if kind == "pt_lot":
                    ident.part_lot = True
                for v in values:
                    if v not in target:
                        target.append(v)
            if _RE_ST.search(segment):
                ident.qualifiers.append("SUBJECT_TO")
            if _RE_TW.search(segment):
                ident.qualifiers.append("TOGETHER_WITH")
            if _RE_ASIN.search(segment):
                ident.qualifiers.append("AS_IN")
            if ident.has_content():
                identifiers.append(ident)

    status = "parsed" if any(
        (i.parts or i.lots or i.blocks) for i in identifiers) else (
        "partial" if identifiers else "unparsed")
    return identifiers, all_instruments, status
