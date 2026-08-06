"""
Match keys from legal identifiers — one format for every dialect.

A key is what lets two records be recognised as touching the same land, so RT
and GW must produce identical keys for identical land. That is the entire point
of putting both dialects behind one contract.

    plan keys        43R-23352:PT18        province-unique, never scoped
    concession keys  MISSISSAUGA|CONC1:LOT101   scoped, see below

A plan number is unique across Ontario. A concession number is not — numbering
restarts in every township, so unscoped CONC1:LOT3 joined 214 unrelated records
across 85 municipalities. Scope is baked into the key string rather than stored
beside it, because a key that is only safe when the caller remembers a WHERE
clause will eventually be joined without one.

Where GW gives a township name explicitly ("YARMOUTH CON 4") that is a better
scope than the municipality, and is preferred.
"""

import re

from .types import CONCESSION, CONDO, PLAN, RANGE, TOWNSHIP_LOT

SCOPE_SEP = "|"


def _scope(value):
    if not value:
        return ""
    v = re.sub(r"^[\s:;,\-]+|[\s:;,\-]+$", "", str(value).upper())
    return re.sub(r"\s+", " ", v).strip()


def _norm_concession(c):
    return re.sub(r"\s+", "", (c or "").upper())


def keys_for(ident, municipality=None):
    """Match keys for one identifier. Exceptions yield nothing."""
    if ident.is_exception:
        return []

    out, seen = [], set()

    def add(k):
        if k and k not in seen:
            seen.add(k)
            out.append(k)

    if ident.designator_class in (PLAN, CONDO) and ident.plan:
        base = ident.plan
        scoped = False
    elif ident.designator_class in (CONCESSION, RANGE) and ident.concession:
        # Township beats municipality when the source names one.
        scope = _scope(ident.township) or _scope(municipality)
        if not scope:
            # An unscoped concession key is worse than no key at all.
            return []
        base = f"{scope}{SCOPE_SEP}CONC{_norm_concession(ident.concession)}"
        scoped = True
    elif ident.designator_class == TOWNSHIP_LOT:
        scope = _scope(ident.township) or _scope(municipality)
        if not scope:
            return []
        base = f"{scope}{SCOPE_SEP}TWP"
        scoped = True
    else:
        return []

    for v in ident.parts:
        add(f"{base}:PT{v}")
    for v in ident.lots:
        add(f"{base}:LOT{v}")
    for v in ident.blocks:
        add(f"{base}:BLK{v}")
    for v in ident.units:
        add(f"{base}:L{ident.level}U{v}" if ident.level else f"{base}:U{v}")

    if not (ident.parts or ident.lots or ident.blocks or ident.units):
        # A bare plan number stands alone; a bare concession does not, since
        # "CON 1" exists in every township in the province.
        if not scoped:
            add(base)

    return out


def build_keys(identifiers, municipality=None):
    out, seen = [], set()
    for ident in identifiers:
        for k in keys_for(ident, municipality):
            if k not in seen:
                seen.add(k)
                out.append(k)
    return out


def key_class(key):
    """'plan' or 'concession' — drives link confidence."""
    return "concession" if SCOPE_SEP in (key or "") else "plan"


def split_scope(key):
    if key and SCOPE_SEP in key:
        scope, rest = key.split(SCOPE_SEP, 1)
        return scope, rest
    return None, key
