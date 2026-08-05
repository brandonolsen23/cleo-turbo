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

    org["transactions"] = [dict(r) for r in db.execute(
        """SELECT DISTINCT t.source_id, t.sale_date, t.sale_price,
                  t.display_address, t.city, t.property_id, ea.role,
                  ea.raw_name AS via_entity, ea.side
           FROM org_memberships m
           JOIN entity_appearances ea ON ea.fingerprint = m.ent_fingerprint
           JOIN transactions t ON t.source_id = ea.source_id
           WHERE m.org_id = ? AND ea.role = 'owner_side'
             AND (m.verdict IS NULL OR m.verdict != 'struck')
           ORDER BY t.sale_date DESC""",
        (org_id,),
    )]
    return org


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
