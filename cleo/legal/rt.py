"""
Realtrack legal-description dialect.

Adapter over `engines/rt/legal_parser.py`, which is battle-tested against the
RT corpus (97.6% parsed, 31 tests). This module does not re-implement it — it
converts its output into the shared contract so RT and GW look identical
downstream.

RT structure: one fragment per line. A plan named on one line owns the parts
listed on the next.

    Plan 43R-23352
    Parts 1-3, 18-24, 30, 31 & 40
    Plan 43R-29505, Part 4

That line-carry is exactly what makes it wrong for GW, where a new designator
appears mid-string and must reset the binding.
"""

from .types import (
    CONCESSION,
    CONDO,
    LegalIdentifier,
    PLAN,
    UNKNOWN,
)


def _designator_class(entry):
    if entry.get("is_condo"):
        return CONDO
    if entry.get("plan"):
        return PLAN
    if entry.get("concession"):
        return CONCESSION
    return UNKNOWN


def parse(text):
    """Parse RT legal text, returning (identifiers, instruments, status)."""
    from engines.rt.legal_parser import parse_legal_description

    raw = parse_legal_description(text)
    identifiers = []

    for e in raw["identifiers"]:
        kind = _designator_class(e)
        ident = LegalIdentifier(
            designator_class=kind,
            plan=e.get("plan"),
            plan_type=e.get("plan_type"),
            concession=e.get("concession"),
            level=e.get("level"),
            parts=list(e.get("parts") or []),
            lots=list(e.get("lots") or []),
            blocks=list(e.get("blocks") or []),
            units=list(e.get("units") or []),
            part_lot=bool(e.get("part_lot")),
            is_exception=bool(e.get("is_exception")),
            instruments=list(e.get("instruments") or []),
            raw=" ".join(e.get("raw_lines") or []),
        )
        ident.designator = (
            ident.plan or (f"CON {ident.concession}" if ident.concession else "")
        )
        identifiers.append(ident)

    return identifiers, list(raw.get("instruments") or []), raw.get("status", "unparsed")
