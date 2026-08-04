# P2 Dry-Run: GRP-id Migration Impact (SPV name fix)

Generated 2026-08-04 · read-only simulation over all 126,626 clean-data/rt records + live DB.
Method: simulate the P2 parser fix (join party fragments beginning with "(" to the preceding
party name), recompute `normalize_group_name()` for old fragments and joined names, diff
against the live `groups` table, and count CRM rows attached to affected GRP ids.

## Headline: the "riskiest step" is small

| Measure | Count |
|---|---|
| Records scanned | 126,626 |
| Paren-continuation join events | 372 (373 fragment lines) |
| Distinct corrected entity names | 241 |
| **Existing GRP ids affected (fragment groups that dissolve)** | **368** |
| Transactions touching affected groups | 1,556 |
| Joined name matches an EXISTING group (merge into it) | 23 |
| Joined name creates a NEW correctly-named group | 218 |
| Secondary pattern: "&"-led continuations (also joins, not yet simulated) | 43 |
| Bare-suffix fragments ("Inc" alone) | 1 |

## CRM exposure on the 368 affected groups — near zero

| Table | Rows |
|---|---|
| group_notes / group_contacts / group_field_overrides | 0 / 0 / 0 |
| deals / buy_mandates / activities (group-linked) | 0 / 0 / 0 |
| group_merges (as source / as target) | 2 / 38 |
| legacy_to_auto_group_map | 364 |

The feared scenario — corrected names orphaning CRM data at scale — does not exist in the
current database. The CRM is young enough that fragment groups carry almost nothing. The
whole migration reduces to two small jobs plus the rebuild machinery that already runs.

## Sample corrections (all real)

- `Seasons Retirement Communities` + `(Clarington) GP Inc` → **Seasons Retirement Communities (Clarington) GP Inc**
- `Centurion Apartment Properties` + `(4 Antrim) Inc` → **Centurion Apartment Properties (4 Antrim) Inc**
- `Mizrahi Development Group` + `(The One) Inc` → **Mizrahi Development Group (The One) Inc**
- `Standard Life Investments` + `(General Partner CREF) Inc` → …
- RT79077's `Canadian Property Holdings` + `(Winston Churchill One) Inc` is this exact pattern.

"&"-led fragments are genuine continuations too (`& Groundskeeping Ltd`, `& Construction Ltd`
= second half of a split company name) — the parser fix must join both patterns. That adds
~43 more joins of the same shape; re-run this dry-run after implementing to confirm totals.

Data quality note found in passing: some source names are truncated by RT itself
(`Ontario Superior Court of Justic`) — parser fix won't repair those; they normalize apart
from their full-length twins and remain an identity-layer (Relate/Determine) problem.

## Migration mechanics (proposal — approve with the P2 parser go-ahead)

1. **Parser fix** (engines/rt): join "("-led and "&"-led continuation lines to the previous
   party name. Reprocess with `process.py --from classify --skip resolve`.
2. **app_meta key migration** for the 23 joined-norms that match existing groups: fragments'
   GRP ids retire; the existing group's id continues (no churn). For the 218 new names: new
   GRP ids mint naturally — nothing referenced the fragment ids except:
3. **group_merges remap** (40 rows): map each affected source/target GRP id to its successor
   (joined-name group). Small enough to review by hand in the reconciliation report.
4. **legacy_to_auto_group_map**: no manual migration — rebuilt by discovery Stage A8; the 364
   rows regenerate on the next discovery run (which P2 should trigger — see Groups G1
   staleness finding).
5. **Reconciliation gate**: post-compile report lists every dissolved fragment group, its
   successor, and before/after transaction counts on the 1,556 touched transactions;
   RT79077's buyer must render as the three intact CPH SPV names (acceptance).

## Verdict

Proceed-with-confidence. The blocking decision Brandon flagged ("riskiest step in the plan")
is de-risked by measurement: 368 nearly-empty groups, 40 merge rows to remap, zero user data
at stake today. Executing the parser fix now — while the CRM is still light — is materially
safer than executing it in six months.
