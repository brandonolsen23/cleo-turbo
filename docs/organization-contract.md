# Organization Contract (Gate B) — v0.1 DRAFT, calibrating

**Status: DRAFT. Ratifies after the manual calibration run (Brandon feeds ~12 groups in chat;
each run can amend this contract; freeze at v1.0 when a full dozen needed no amendments).
First calibration org: DH Property Management.**

**Fresh start, ruled by Brandon 2026-08-04: GRP_ and AGRP_ are BOTH retired.** No migration,
no inheritance, no frankenstein. Old tables archive read-only at Part 5; the few attached CRM
rows re-point. Organizations are built from zero, correctly, by the process below.

---

## 1. The model (three sentences)

**Entities (ENT_) are facts:** one row per distinct registered name that appears in evidence
(party names, trade names, care_of, companies, GW owners, lenders), with role-tagged
appearances and aliases for typos. **Organizations (ORG_) are stored rulings:** a membership
row = {entity → org, evidence, written explanation, ruled_by, ruled_at} — produced by the
AI-assisted process, confirmed by Brandon, never recomputed. **The compiler only looks up:**
entity fingerprint → membership → org; a rebuild can no more reshuffle organizations than it
can reshuffle deals.

## 2. What the app must deliver (Brandon's demand-side spec)

- Property page: the ORG name ("Loblaw Properties") displayed prominently where the raw
  entity ("LOBLAW PROPERTIES LIMITED") shows today; entity + provenance one disclosure below
  (conglomerate principle). **"Add to group"** on the property: search orgs, select, confirm —
  that click writes a membership ruling.
- Groups browse: one list = ORGs (plus unclustered entities, clearly marked). Filter by
  status: **confirmed / proposed / dark** (dark = no org, or org not yet reviewed).
  **Exclude-known filter:** hide RioCan / First Capital / CT REIT / Effort Trust / any org
  Brandon flags as known-engaged — so prospecting focuses on the dark ones.
- Org page: accurate portfolio (open holdings), full transaction history, portfolio value,
  best contacts, map view of just their assets.
- Map: filter to one org's portfolio; exclude known orgs.
- No new review page. Confirm/strike happens inline: group evidence panel, property
  add-to-group, map quick-assign. All three write the same membership rows.

## 3. The AI run — same inputs, same steps, same output, every time

**Inputs given to the AI per run (the whole context, nothing hidden):**
1. The seed (an entity, a trade name, a property, or Brandon's named target).
2. Query access to: entities + appearances, transactions, parties, contacts,
   mailing addresses, phones, n-gram candidate tables, existing ORG memberships.
3. This contract.

**Method (fixed steps):**
1. **Fetch wide:** dumb searches on the seed (names, trade_name, care_of) — expect noise.
2. **Find the spine:** open anchor records fully; extract shared mailing addresses, contacts,
   phones, trade names.
3. **Gate every edge with arithmetic:** before trusting a shared value, COUNT how many
   distinct entities use it corpus-wide. Office (≤~5, mostly ours) = strong. Tower/lawyer
   (10+ unrelated) = not evidence. The number goes in the memo.
4. **Expand from the spine** (addresses → contacts → phones → entities), one hop at a time.
   **No transitive closure:** every candidate is examined as a row-in-context.
5. **Explain or flag:** each member gets a written reason that ACCOUNTS for the evidence
   ("Nina Hagler-Wine = Hagler family + same office + same phone"), not a score. No
   explanation → FLAG for Brandon, never silently include or exclude. Known name-collisions
   (n-gram families) require the negative clause: "not the other X because…".
6. **Verdicts never generalize:** a confirmed identity is evidence for the next row, never a
   rule. Each new appearance of a name is re-examined in its own context.

**Output (the memo — one per org, same shape every time):**
- Members: entity, role, evidence rows, one-line explanation each.
- Flags: candidates I could not explain, with what would decide them.
- Exclusions worth recording: near-misses and why they're out (the Vipe/Isshak class).
- Spine summary + discriminativeness numbers.

**Hard guardrails:** nothing auto-confirms — every membership is Brandon-ruled (his click or
his explicit "approve the memo"); no iteration-to-convergence exists; lender appearances are
excluded from ownership evidence by default; entity-name-equality attaches new transactions
to existing orgs (lookup, the only automation); genuinely new entities with spine evidence go
to a small inbox, never auto-attach.

## 3b. Calibration output schema (declared before run #1; amendment 2026-08-04)

Each run writes `clean-data/organizations/ORG-<slug>.json`:

```json
{
  "org_slug": "dh-property-management",
  "display_name": "DH Property Management",
  "status": "proposed | confirmed",
  "known_flag": false,
  "seed": "what Brandon fed",
  "spine": {"addresses": [...], "contacts": [...], "phones": [...],
             "discriminativeness": {"value": count, ...}},
  "members": [{
    "entity_name": "verbatim registered name",
    "fingerprint": "normalized (same fn the ENT registry uses)",
    "role": "owner_side | trade_name | care_of | company",
    "evidence": [{"source_id": "RTxxxxx", "kind": "address|contact|phone|trade|care_of",
                   "value": "...", "corpus_count": n}],
    "explanation": "one line that ACCOUNTS for the evidence",
    "verdict": null, "ruled_by": null, "ruled_at": null
  }],
  "flags": [{"candidate": "...", "question": "...", "would_decide": "..."}],
  "exclusions": [{"candidate": "...", "reason": "..."}],
  "run_at": "...", "amendments_triggered": [],
  "inputs_consulted": {"<field>": {"corpus_sides_nonempty": n, "dh_hits": n, "note": "..."}}
}
```

**Amendment (run #1, DH, 2026-08-04):** every run MUST include `inputs_consulted` — one entry
per input field the method reads (parties, trade_name, care_of, companies, law_firms, contacts,
phone, all address subfields, GW owners, chargees, n-grams), with corpus non-empty count, this
run's hit count, and a note — **including zero-hit and deliberately-unconsulted fields.**
Brandon's rule: it must be visible that care_of etc. were checked, not skipped, and that
nothing kept-worthy was discarded. Fields excluded by guardrail (lenders) are still listed,
marked as such.

Brandon's chat rulings write verdict/ruled_by/ruled_at into the file. These files seed
`organizations` + `org_memberships` verbatim when the substrate builds — calibration work
is production data, not rehearsal. The calibration list (2026-08-04, priority order):
Primary — Skyline, First Capital, RioCan, Choice Properties, Crombie REIT, Canadian
Commercial, Plaza REIT, Canada Net REIT, Goldmanco, Loblaw Properties, Cadillac Fairview,
Manulife, Longos, Salthill Capital, Fiera Real Estate, Morguard. Secondary — Value Centres,
Sobeys, Rock Developments, Southside Group, Rosart Properties, Biddington, Fieldgate,
The Properties Group, DH Property Management, Strongman Group, Trinity Group, Dellray Group.
Known boundary questions to flag, not guess: Loblaw↔Choice, Sobeys↔Crombie, Manulife
namesakes, Canadian Commercial collision (incl. Brandon's brokerage name).

## 3c. JV and management rulings (Brandon, 2026-08-04, from RioCan run #2)

**JV vehicles → dual membership.** A JV entity (RioKim, RioTrin, RK, RAD, …) is a member of
EVERY parent org that possesses it. Membership is an **association, not a share**:
- `org_memberships.membership_kind`: `sole | jv`; JV rows carry the partner org(s) in evidence.
- Per-org rollups count the whole asset; **nothing ever sums across orgs** (org portfolios are
  views, not a partition of the market); JV assets are badged in rollups and on property pages
  so Brandon sees the JV before reaching out.
- **Exclude-known: if ANY org on the asset is excluded, the asset hides** (a RioCan JV asset
  means talking to RioCan — the thing exclude exists to avoid). CONFIRMED by Brandon 2026-08-04.
- **Rationale (Brandon): AUM.** Orgs are measured by Assets Under Management; a JV asset is
  under management and belongs in the total. Dual counting is the point, not a defect.
- **App requirement (#56):** the JV badge MUST surface anywhere the asset or org total shows —
  property page, org rollup, map popup — so Brandon sees the JV before reaching out.

**Management companies → the parent org.** "Marked down for = owned": RioCan Management Inc
attributes to RioCan. Known residual risk: a nominee managed-for-a-third-owner occasionally
misattributes; the remedy is a strike ruling when GW or a call reveals the real owner —
strikes are stored and never recomputed away.

## 3d. Review model — innocent until proven guilty (Brandon, 2026-08-04)

No bulk entity review. `verdict: null` = TRUSTED-proposed; the AI run's memo is the
standing evidence. Verdicts get written where prospecting happens: the property page
(detach this property's entity from the org / attach to the right one), the org page
for spot checks. Confirm is optional and opportunistic; detach is the working gesture.
The entities tab is an audit trail, not a to-do list. Bulk-confirm queues must never
be built.

## 4. Substrate (the ~200 dumb lines)

- `entities(ent_id, canonical_name, fingerprint)` + `entity_aliases` + `entity_appearances`
  (derived from clean each compile; ENT_ ids stable via app_meta, like PRO_/CON_).
- `organizations(org_id, display_name, status: confirmed|proposed|dark, known_flag)` — CRM-class.
- `org_memberships(org_id, ent_id_fingerprint, evidence_json, explanation, ruled_by, ruled_at)`
  — CRM-class, keyed on entity FINGERPRINT (survives rebuilds; the specific fix for the
  wrong-keyed evidence that killed discovery v1).
- `org_inbox(ent_fingerprint, suggested_org, evidence, created_at)` — the daily drip (~29
  txns/day; most attach by entity lookup; a handful of inbox rows per week).
- Compile: rebuild entities → JOIN memberships by fingerprint → orgs materialize → per-org
  analytics from the one membership population.

## 5. Retirement (at Part 5)

GRP_/AGRP_ tables archive read-only (`_retired_` prefix). Groups pages repoint to ORG/ENT.
`group_notes/contacts/overrides/hubspot_id` re-point to orgs where the org exists, else park
on the entity. `group_merges` archives (superseded by rulings). Omnisearch serves ORGs and
entities, labeled.

## 6. Calibration plan (before ratification)

Brandon feeds ~12 known groups in chat, starting with **DH Property Management** (his manual
list = the grading key). For each: AI runs the §3 method live → memo → Brandon rules →
**any correction becomes a contract amendment** (same protocol as the parsers). Freeze v1.0
when a run needs no amendments. Then: substrate build, the three inline surfaces, ranked
bulk runs (top portfolios first, ~$300–700 one-time API), daily drip.
