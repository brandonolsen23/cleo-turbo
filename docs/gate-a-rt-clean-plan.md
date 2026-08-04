# Gate A Plan — RT Data Complete & Accurate Through to Clean Records

**Status: APPROVED by Brandon 2026-08-04 (working session). This is the P2 execution plan; the reprocess at the end also waits on Gate B (unified-group contract).**

Objective in Brandon's words: get ALL the RT data through to clean records (clean = pre-geocoding,
pre-parcel-resolution), tighten the parsers that aren't doing their jobs quite right, and label
what we find (e.g., legal-description address lines) so it's visible and workable later.
Core principle: the 126k-record reprocess runs **ONCE**, with every fix bundled.

Evidence baseline (2026-08-04): RT79077 buyer block fully captured incl. `trade_name=CREIT` and
address `modifiers`; corpus bucket fill: trade_name 25,655 sides, care_of ~7k, companies ~12k,
law_firms ~2.5k; address-line types already classified in clean (20,692 `legal_description`,
27,604 `street_name_only`, 274 `lot_continuation`, 101 `unknown`); known parse defects:
415 party-name continuation events ("(" and "&" patterns).

---

## Part 1 — HTML → clean parse audit (find the unknown-unknowns)

Sample raw RT detail pages stratified by era (RT id ranges), property type, and record shape
(multi-address, multi-party, charges, brokers). For each sample: diff every visible HTML section
against the clean record field-by-field. Deliverable: gap list with per-gap record counts
(estimated corpus-wide via pattern scan), appended to this doc.
**Gate:** every HTML section is either (a) parsed to a clean field, (b) explicitly declared
out-of-scope with a reason, or (c) on the Part 2 fix list. No silent gaps.

### Part 1 RESULTS (2026-08-04 — audit complete, gate MET)

Method: residue detection — every visible HTML line not attributable to a clean field, over a
stratified sample (81 records across 5 RT-id eras + shape-targeted: multi-address, multi-charge,
care_of, trade_name, companies, unknown-address) plus 3 deep-dives (RT79077, RT186374, RT100047).

**No new capture gaps found.** Every residue class traced to either matcher artifacts over
already-captured data (spaced ARNs, comma-grouped charge figures, date-format variants,
label-gloms) or page chrome. Verified captured along the way: `transaction_note` flags
("Related Parties"), `care_of` **typed** ({type: company, text: "Choice Properties REIT"} on
RT186374 — Choice's name is on file), `trade_name` (CREIT), address `modifiers`
("Suite 500, North Tower"), and — better than the disposition doc feared — **charge details
principal/rate/registered/due are fully parsed**, not just chargee.

**RETRACTION + reframe (2026-08-04, after source-line verification):** the initially
reported "chargee cross-contamination" was NOT a bug — RT itself prints joint chargees on
each charge (RT79077's two mortgages genuinely list both lenders, lead first). The parser
was source-faithful. Corpus: 4,162 multi-name chargees = joint lenders (majority) + wrapped
long names (Crown, "in its capacity as..."). Approved fix (Brandon): chargee becomes a
`chargees` LIST (one entry per lender entity — lenders are an identity bucket), wrapped
names rejoined with the ratified continuation rules. Verified: 197 charges change names
(docs/chargee-join-change-list.md), 158,178 identical; zero field-value changes.

Caveat recorded: sample-based; a layout unique to an unsampled era could hide a gap, but no
high-frequency residue pointed at one. The clean→DB losses (24% multi-address drop etc.)
are Boundary 2 — the disposition ledger (Part 4), not this audit.

## Part 2 — Parser tightening (fix everything found, in one pass)

Known list going in (audit may extend):
1. Party continuation joins — "(" pattern (372 events) and "&" pattern (43 events); SPV names
   survive intact. Acceptance: RT79077 buyer = exactly 3 entities.
2. Description-block figures — per-property name lines, sf, acreage, tenant counts, leased %
   parsed to structured fields (basis 'rt_description'). Acceptance: RT79077 yields both
   centres' stated figures.
3. Charge detail — principal/rate/registered/due already parsed per charge; verify accuracy
   and completeness across eras (15,232 records carry charges).
4. Address-group rule — a name-line groups the street-address lines that follow it (RT79077's
   two centres). Stored as structure in clean, not inferred downstream.
5. Anything Part 1 adds.
**Gate:** parser unit fixtures per fix; re-run of the P2 GRP dry-run confirms join totals.

## Part 3 — Labels surfaced (make data quality visible and workable)

Address-line types (street_address / legal_description / street_name_only / lot_continuation /
rural_route / unknown) persist through to the compiled DB (rides the P3 `transaction_parcels`
table — one row per address line with its type) and get a visible surface: counts by type on
the Data Quality page + filterable lists, so "legal-desc addresses" becomes a workable queue
like the GW recapture tab. Future work (parcel resolution from legal descriptions) hangs off
that label — out of scope here, visible from here.
**Gate:** Brandon can see the 20,692 count in the app and click into the records.

## Part 4 — Disposition ledger ratification (clean → DB becomes contract-governed)

Working session: fill the DECISION column of `docs/rt-compiled-field-disposition.md` — for every
clean field, what the DB does with it (rows / column / blob / declared-not-carried). The known
headline: 24% of records carry >1 property address, all dropped after [0] today — decision
already made in effect (P3 transaction_parcels), the rest of the ledger needs the same treatment.
**Gate:** DECISION column complete; P3 schema tasks updated to match.

## Part 5 — The single reprocess

`process.py --from classify --skip resolve` (resolve links preserved) with all Part 2 fixes in,
immediately followed by the GRP migration **into the unified group process** (Gate B contract —
this task is blocked on Gate B's ratification). Reconciliation report: field fill-rate diffs
before/after, join counts, dissolved fragment groups and successors, RT79077 + Summerlea
acceptance checks.
**Gate:** reconciliation reviewed by Brandon before the compiled DB goes live.

---

## Sequencing & dependencies

Part 1 → informs Part 2 (fixes) and Part 4 (ledger rows for new fields).
Parts 2-4 proceed in parallel once Part 1 lands.
Part 5 runs once, after Parts 1-4 AND Gate B (unified-group contract, separate session).
Display of new fields/labels = P5 (evidence view), not this plan.
