"""
The legal-description contract.

One output shape for every source. RT and GW write legal descriptions in
different dialects; downstream code should never have to know which it is
looking at.

    parse(text, dialect="rt")  ->  ParseResult
    parse(text, dialect="gw")  ->  ParseResult

A `LegalIdentifier` is one plan-or-concession together with the units claimed
on it. A description names several, and units bind to the designator that
introduced them — getting that binding wrong is the failure mode that matters,
because it silently attributes one plan's land to another.
"""

from dataclasses import dataclass, field


# Unit kinds. Kept as strings rather than an enum so the JSON round-trip in
# clean records stays boring.
PART = "PT"
LOT = "LOT"
BLOCK = "BLK"
UNIT = "U"

# Designator classes.
PLAN = "plan"
CONCESSION = "concession"
CONDO = "condominium"
RANGE = "range"
TOWNSHIP_LOT = "township_lot"
UNKNOWN = "unknown"


@dataclass
class LegalIdentifier:
    """One designator plus the units claimed on it."""

    designator: str = ""            # "43R-23352", "CON 3", "RANGE 1 NLR"
    designator_class: str = UNKNOWN  # plan | concession | condominium | range | township_lot
    plan: str = None                 # normalized plan number when applicable
    plan_type: str = None            # reference | subdivision | registered | condominium
    concession: str = None           # "3", "1 NDR", "NTR"
    township: str = None             # "YARMOUTH", "BENTINCK" — scopes a concession
    level: str = None                # condo level
    parts: list = field(default_factory=list)
    lots: list = field(default_factory=list)
    blocks: list = field(default_factory=list)
    units: list = field(default_factory=list)
    part_lot: bool = False           # "PT LOT 7" — a portion, not the whole lot
    is_exception: bool = False       # after "Except:" — did NOT transfer
    qualifiers: list = field(default_factory=list)   # N/S, S FRONT ST, UNREG
    instruments: list = field(default_factory=list)
    raw: str = ""

    def has_content(self):
        if self.instruments and self.qualifiers:
            return True
        return bool(self.parts or self.lots or self.blocks or self.units
                    or self.designator)

    def to_dict(self):
        return {
            "designator": self.designator,
            "designator_class": self.designator_class,
            "plan": self.plan,
            "plan_type": self.plan_type,
            "concession": self.concession,
            "township": self.township,
            "level": self.level,
            "parts": list(self.parts),
            "lots": list(self.lots),
            "blocks": list(self.blocks),
            "units": list(self.units),
            "part_lot": self.part_lot,
            "is_exception": self.is_exception,
            "qualifiers": list(self.qualifiers),
            "instruments": list(self.instruments),
            "raw": self.raw,
        }


@dataclass
class ParseResult:
    identifiers: list = field(default_factory=list)
    keys: list = field(default_factory=list)
    instruments: list = field(default_factory=list)
    status: str = "unparsed"      # parsed | partial | unparsed
    part_count: int = 0
    dialect: str = ""

    def to_dict(self):
        return {
            "identifiers": [i.to_dict() for i in self.identifiers],
            "keys": list(self.keys),
            "instruments": list(self.instruments),
            "status": self.status,
            "part_count": self.part_count,
            "dialect": self.dialect,
        }
