"""
Legal descriptions — one contract, two dialects.

    from cleo.legal import parse
    parse(text, dialect="rt", municipality="Mississauga")
    parse(text, dialect="gw", municipality="Tillsonburg")

Both return a ParseResult with the same shape, so nothing downstream needs to
know which source it came from. That is the point: RT and GW must produce
identical keys for identical land.

Dialects differ in structure, not vocabulary:

  RT  one fragment per line; a plan on one line owns the parts on the next.
  GW  one flat string; a new designator token opens a new segment and units
      bind only to the segment currently open.

Using the wrong dialect does not merely under-parse, it mis-attributes — the
RT parser reading GW text assigns one plan's parts to another. Always pass the
dialect explicitly.
"""

from .keys import build_keys, key_class, keys_for, split_scope, SCOPE_SEP
from .types import (
    BLOCK,
    CONCESSION,
    CONDO,
    LOT,
    LegalIdentifier,
    PART,
    PLAN,
    ParseResult,
    RANGE,
    TOWNSHIP_LOT,
    UNIT,
    UNKNOWN,
)

DIALECTS = ("rt", "gw", "gw_registry")


def parse(text, dialect="rt", municipality=None):
    """Parse a legal description into the shared contract.

    Args:
        text: raw legal description. RT accepts a list of lines.
        dialect: "rt" or "gw" — required, never guessed.
        municipality: scopes concession keys when the text names no township.
    """
    if dialect not in DIALECTS:
        raise ValueError(f"unknown dialect {dialect!r}, expected one of {DIALECTS}")

    if dialect == "gw":
        from . import gw as _impl
        identifiers, instruments, status = _impl.parse(text)
    elif dialect == "gw_registry":
        from . import gw_registry as _impl
        identifiers, instruments, status = _impl.parse(text)
    else:
        from . import rt as _impl
        identifiers, instruments, status = _impl.parse(text)

    keys = build_keys(identifiers, municipality)
    if status != "unparsed" and not keys:
        status = "partial"
    part_count = sum(
        len(i.parts) + len(i.lots) + len(i.blocks) + len(i.units)
        for i in identifiers if not i.is_exception
    )
    return ParseResult(
        identifiers=identifiers,
        keys=keys,
        instruments=sorted(set(instruments)),
        status=status,
        part_count=part_count,
        dialect=dialect,
    )


__all__ = [
    "parse", "DIALECTS",
    "ParseResult", "LegalIdentifier",
    "build_keys", "keys_for", "key_class", "split_scope", "SCOPE_SEP",
    "PART", "LOT", "BLOCK", "UNIT",
    "PLAN", "CONCESSION", "CONDO", "RANGE", "TOWNSHIP_LOT", "UNKNOWN",
]
