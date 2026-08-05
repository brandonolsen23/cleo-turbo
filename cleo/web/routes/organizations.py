"""Organizations (Gate B substrate) — browse, detail, verdicts, reload.

The compiler only looks up: memberships are CRM rulings keyed on entity
fingerprint; everything shown here is a JOIN from those rulings through the
derived entity registry to transactions. Nothing is computed or clustered
at read time.

Verdict lifecycle per membership: NULL (proposed) → confirmed | struck.
Strike KEEPS the row (negative ruling — blocks the drip from re-suggesting).
"""

import json

from fastapi import APIRouter, HTTPException

from ...web.deps import get_db, get_current_user, require_admin
from fastapi import Depends

router = APIRouter()


def _rollup(db, org_id, include_struck=False):
    """Member/txn/gross rollup for an org via the fingerprint join."""
    verdict_clause = "" if include_struck else "AND (m.verdict IS NULL OR m.verdict != 'struck')"
    row = db.execute(
        f"""
        SELECT COUNT(DISTINCT m.ent_fingerprint) AS members,
               SUM(CASE WHEN m.verdict = 'confirmed' THEN 1 ELSE 0 END) AS confirmed,
               SUM(CASE WHEN m.verdict = 'struck' THEN 1 ELSE 0 END) AS struck,
               SUM(CASE WHEN m.membership_kind = 'jv' THEN 1 ELSE 0 END) AS jv_members
        FROM org_memberships m WHERE m.org_id = ?
        """,
        (org_id,),
    ).fetchone()
    tx = db.execute(
        f"""
        SELECT COUNT(DISTINCT t.source_id) AS txns,
               COALESCE(SUM(t.sale_price), 0) AS gross
        FROM (
          SELECT DISTINCT ea.source_id
          FROM org_memberships m
          JOIN entity_appearances ea ON ea.fingerprint = m.ent_fingerprint
          WHERE m.org_id = ? AND ea.role = 'owner_side'
            {verdict_clause}
        ) s
        JOIN transactions t ON t.source_id = s.source_id
        """,
        (org_id,),
    ).fetchone()
    return {
        "member_count": row["members"] or 0,
        "confirmed_count": row["confirmed"] or 0,
        "struck_count": row["struck"] or 0,
        "jv_member_count": row["jv_members"] or 0,
        "transaction_count": tx["txns"] or 0,
        "gross_value": tx["gross"] or 0,
    }


@router.get("")
def browse_organizations(db=Depends(get_db), user=Depends(get_current_user)):
    orgs = [dict(r) for r in db.execute(
        """SELECT org_id, org_slug, display_name, status, known_flag, run_at
           FROM organizations ORDER BY display_name"""
    )]
    for o in orgs:
        o.update(_rollup(db, o["org_id"]))
    return {"results": orgs, "total": len(orgs)}


@router.get("/{org_id}")
def organization_detail(org_id: str, db=Depends(get_db), user=Depends(get_current_user)):
    org = db.execute(
        "SELECT * FROM organizations WHERE org_id = ? OR org_slug = ?",
        (org_id, org_id),
    ).fetchone()
    if not org:
        raise HTTPException(404, "Organization not found")
    org = dict(org)
    org_id = org["org_id"]
    for k in ("spine_json", "flags_json", "exclusions_json", "inputs_json"):
        org[k.replace("_json", "")] = json.loads(org.pop(k) or "null")
    org.update(_rollup(db, org_id))

    members = []
    for m in db.execute(
        """SELECT m.*, e.ent_id, e.canonical_name, e.n_appearances,
                  e.first_seen, e.last_seen
           FROM org_memberships m
           LEFT JOIN entities e ON e.fingerprint = m.ent_fingerprint
           WHERE m.org_id = ?
           ORDER BY (m.verdict = 'struck'), m.class, m.entity_name""",
        (org_id,),
    ):
        m = dict(m)
        m["evidence"] = json.loads(m.pop("evidence_json") or "[]")
        m["registry_linked"] = m["ent_id"] is not None
        members.append(m)
    org["members"] = members

    # Transactions: ONE row per deal (RT184886 with two DH entities on it is
    # still one transaction); entities collapsed into a list, side = the
    # owner-side role the group played.
    org["transactions"] = [dict(r) for r in db.execute(
        """SELECT t.source_id, t.sale_date, t.sale_price,
                  t.display_address, t.city, t.property_id,
                  GROUP_CONCAT(DISTINCT ea.raw_name) AS via_entities,
                  MIN(ea.side) AS side
           FROM org_memberships m
           JOIN entity_appearances ea ON ea.fingerprint = m.ent_fingerprint
           JOIN transactions t ON t.source_id = ea.source_id
           WHERE m.org_id = ? AND ea.role = 'owner_side'
             AND (m.verdict IS NULL OR m.verdict != 'struck')
           GROUP BY t.source_id
           ORDER BY t.sale_date DESC""",
        (org_id,),
    )]

    # Buy / sell split (distinct deals per side the group's entities were on)
    org["activity"] = {
        r["side"] + "s": {"count": r["n"], "volume": r["vol"] or 0}
        for r in db.execute(
            """SELECT ea.side, COUNT(DISTINCT t.source_id) AS n,
                      SUM(t.sale_price) AS vol
               FROM (SELECT DISTINCT ea.source_id, ea.side
                     FROM org_memberships m
                     JOIN entity_appearances ea ON ea.fingerprint = m.ent_fingerprint
                     WHERE m.org_id = ? AND ea.role = 'owner_side'
                       AND (m.verdict IS NULL OR m.verdict != 'struck')) ea
               JOIN transactions t ON t.source_id = ea.source_id
               GROUP BY ea.side""",
            (org_id,),
        )
    }

    # Current portfolio: properties whose MOST RECENT transaction has a
    # (non-detached) group entity on the buy side — i.e. they bought it and
    # nothing later shows it leaving. Value = what they paid (acquisition
    # price), labeled as such; assessed/current value comes with GW joins.
    holdings = [dict(r) for r in db.execute(
        """SELECT p.id AS property_id, p.display_address, p.city,
                  p.asset_class, p.most_recent_sale_date AS acquired_date,
                  p.most_recent_sale_price AS acquired_price,
                  p.building_size_value, p.building_size_unit,
                  GROUP_CONCAT(DISTINCT ea.raw_name) AS held_via
           FROM properties p
           JOIN entity_appearances ea ON ea.source_id = p.most_recent_source_id
                AND ea.side = 'buyer' AND ea.role = 'owner_side'
           JOIN org_memberships m ON m.ent_fingerprint = ea.fingerprint
           WHERE m.org_id = ?
             AND (m.verdict IS NULL OR m.verdict != 'struck')
           GROUP BY p.id
           ORDER BY p.most_recent_sale_price DESC""",
        (org_id,),
    )]
    org["portfolio"] = {
        "properties": holdings,
        "count": len(holdings),
        "acquisition_value": sum(h["acquired_price"] or 0 for h in holdings),
        "asset_mix": _asset_mix(holdings),
    }
    return org


def _asset_mix(holdings):
    mix = {}
    for h in holdings:
        k = h["asset_class"] or "unclassified"
        mix[k] = mix.get(k, 0) + 1
    return dict(sorted(mix.items(), key=lambda kv: -kv[1]))


@router.post("/{org_id}/memberships/{membership_id}/verdict")
def rule_membership(org_id: str, membership_id: int, body: dict,
                    db=Depends(get_db), user=Depends(get_current_user)):
    verdict = body.get("verdict")
    if verdict not in ("confirmed", "struck", None):
        raise HTTPException(400, "verdict must be 'confirmed', 'struck', or null")
    row = db.execute(
        "SELECT id FROM org_memberships WHERE id = ? AND org_id = ?",
        (membership_id, org_id),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Membership not found")
    db.execute(
        """UPDATE org_memberships
           SET verdict = ?, ruled_by = ?, ruled_at = datetime('now'),
               struck_reason = ?, updated_at = datetime('now')
           WHERE id = ?""",
        (verdict, user["username"] if isinstance(user, dict) else getattr(user, "username", "user"),
         body.get("reason") if verdict == "struck" else None, membership_id),
    )
    db.commit()
    return {"ok": True, "membership_id": membership_id, "verdict": verdict}


@router.post("/reload")
def reload_org_files(db=Depends(get_db), user=Depends(require_admin)):
    """Re-read clean-data/organizations/*.json. In-app rulings are preserved
    (DB is authoritative for verdicts; files are immutable run artifacts)."""
    from cleo.organizations.loader import load_org_files
    stats = load_org_files(db)
    return stats
