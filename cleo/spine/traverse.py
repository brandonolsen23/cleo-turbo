"""
Traversal over the link graph.

Every walk of the spine goes through here. The reason is a single rule that
must not be left to each caller to remember:

    mailing_address_* is never a path to a parcel.

161 Bay Street appears as a mailing address on 489 transactions. If a traversal
were allowed to hop through it, those 489 unrelated deals would appear
connected, and anything reachable from one would look reachable from all. The
address string cannot prevent this — 20,733 addresses are both a mailing
address and a property address — so the exclusion lives in the traversal, once.

`related_sources()` is the function that answers the question the whole spine
exists for: given one transaction, which other records touch the same land, and
on what evidence.
"""

import json

from .roles import LOCATION_ROLES, MAILING_ROLES, WEAK_METHODS


def _placeholders(n):
    return ",".join("?" * n)


def links_for_source(conn, source_id, roles=None):
    """Every assertion a source record made."""
    sql = "SELECT * FROM links WHERE source_id = ?"
    args = [source_id]
    if roles:
        sql += f" AND role IN ({_placeholders(len(roles))})"
        args += list(roles)
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def sources_for_identity(conn, identity_type, identity_key, roles=None):
    """Every source record that asserted this identity."""
    sql = "SELECT * FROM links WHERE identity_type = ? AND identity_key = ?"
    args = [identity_type, identity_key]
    if roles:
        sql += f" AND role IN ({_placeholders(len(roles))})"
        args += list(roles)
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def related_sources(conn, source_id, include_weak=True, identity_types=None):
    """Records that touch the same land as `source_id`.

    Walks source -> identity -> other sources, using LOCATION roles only on
    both hops. Mailing addresses are excluded on both sides: a mailing link
    cannot be a way out of this record, and cannot be a way into another.

    Args:
        include_weak: when False, drops concession-key and resolver-candidate
            evidence. Those are leads, not facts — a concession key never
            establishes membership on its own.
        identity_types: restrict the shared identity to e.g. {'legal'}.

    Returns:
        {other_source_id: {'shared': n, 'via': [(identity_type, identity_key,
                                                 method, confidence), ...]}}
        ordered by shared count descending.
    """
    roles = tuple(sorted(LOCATION_ROLES))
    mine = links_for_source(conn, source_id, roles=roles)
    if not mine:
        return {}

    out = {}
    for link in mine:
        if not include_weak and link["method"] in WEAK_METHODS:
            continue
        if identity_types and link["identity_type"] not in identity_types:
            continue
        for other in sources_for_identity(
            conn, link["identity_type"], link["identity_key"], roles=roles
        ):
            if other["source_id"] == source_id:
                continue
            if not include_weak and other["method"] in WEAK_METHODS:
                continue
            e = out.setdefault(other["source_id"], {"shared": 0, "via": []})
            e["shared"] += 1
            e["via"].append((
                link["identity_type"], link["identity_key"],
                other["method"], other["confidence"],
            ))
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["shared"]))


def parcels_for_source(conn, source_id, include_weak=False):
    """ARNs this record is linked to, strongest evidence first.

    Defaults to include_weak=False: candidate parcels the resolver rejected are
    stored, but are not asserted as this record's parcels without asking.
    """
    rows = [
        r for r in links_for_source(conn, source_id, roles=tuple(sorted(LOCATION_ROLES)))
        if r["identity_type"] == "parcel"
    ]
    if not include_weak:
        rows = [r for r in rows if r["method"] not in WEAK_METHODS]
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: -(r["confidence"] or 0)):
        if r["identity_key"] in seen:
            continue
        seen.add(r["identity_key"])
        out.append(r)
    return out


def mailing_addresses_for_source(conn, source_id):
    """The HQ side. Queryable on purpose — just never a path to a parcel."""
    return links_for_source(conn, source_id, roles=tuple(sorted(MAILING_ROLES)))


def assert_no_mailing_path(conn, source_id):
    """Guard used by the verification gates.

    Confirms no record reachable from `source_id` was reached through a mailing
    address. Returns a list of violations; empty means clean.
    """
    bad = []
    for other, info in related_sources(conn, source_id).items():
        for identity_type, identity_key, method, _conf in info["via"]:
            rows = conn.execute(
                "SELECT role FROM links WHERE identity_type=? AND identity_key=? "
                "AND source_id=?",
                (identity_type, identity_key, other),
            ).fetchall()
            for row in rows:
                if row["role"] if hasattr(row, "keys") else row[0] in MAILING_ROLES:
                    role = row["role"] if hasattr(row, "keys") else row[0]
                    if role in MAILING_ROLES:
                        bad.append((source_id, other, identity_key, role))
    return bad
