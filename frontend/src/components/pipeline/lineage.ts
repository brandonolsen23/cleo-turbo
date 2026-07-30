// ============================================================
// Field lineage overlay for the RT Trace / Pipeline Flow View
// ------------------------------------------------------------
// This is a plain-English knowledge layer keyed by each field's
// "stage:path" id (the same id the Flow View already renders as
// data-field-id). It is a pure overlay: no backend, no effect on
// the live values. When a field has an entry here, the Trace view
// shows the rule that moved it, where it is stored, which other
// modules read it, and whether it is a drop point.
//
// Keys are normalized so array indices ([0], [1], ...) collapse to
// [*], so one entry covers every item of an array field.
//
// COVERAGE: address family first (proof of concept). Extend family
// by family. Every entry is grounded to real code (file:line) so it
// can be checked, and should be re-derived when the code changes.
// ============================================================

export interface FieldLineage {
  /** Plain-English rule that produced/transformed this field at this stage. */
  rule: string;
  /** Where the value is stored at this stage (file/path or DB table.column). */
  storage: string;
  /** Other modules that read this field. Scan the code to keep this current. */
  readers?: string[];
  /** For the source column: which of the three RealTrack docs it came from. */
  sourceDoc?: "detail" | "export" | "results";
  /** If this stage is where a version is lost/unused, what is dropped. */
  drop?: string;
}

/** Collapse array indices so [0], [1]... share one lineage entry. */
export function normalizeId(id: string): string {
  return id.replace(/\[\d+\]/g, "[*]");
}

const LINEAGE: Record<string, FieldLineage> = {
  // ---- SOURCE / ASSEMBLED ----
  "assembled:detail.header.address_lines": {
    sourceDoc: "detail",
    rule:
      'The property address lines are whatever sits inside the <strong id="address"> tag in the RealTrack detail HTML, split on each line break. Not positional. Only line 1 is cross-checked against the export doc; the rest are carried but never verified.',
    storage: "assembled JSON: detail.header.address_lines (raw strings)",
    readers: ["engines/rt/classifier/header.py (_classify_address_lines)"],
  },

  // ---- CLASSIFIED ----
  "classified:header.address_entries": {
    rule:
      'Each line is typed by how it starts: "# & #" or "#-#" becomes a range address (geocodable); PLAN / PT / LOT / CONC becomes a legal description (not geocodable); a UNIT/SUITE line attaches to the line above it.',
    storage: "classified JSON: header.address_entries [{lines, type, geocodable}]",
    readers: ["engines/rt/address_normalizer/run.py (reads only entry['lines'])"],
    drop:
      "The type and geocodable flags set here are never read again. Normalize reads only the raw line, and the real geocodable decision is remade later from the split parts.",
  },

  // ---- ADDRESSES (normalize) ----
  "addresses:property.addresses[*].components": {
    rule:
      'decompose() splits each line into street_number / name / suffix / direction / suite. If two numbers are joined by "&" or ",", both are kept (e.g. "2264,2270"). Suffix is mapped via a lookup (DR to Drive), with guards for County / Concession roads.',
    storage: "addresses JSON: property.addresses[i].components",
    readers: [
      "engines/rt/parcel_resolver/adapter.py",
      "engines/rt/compile.py (into the clean record)",
    ],
  },
  "addresses:property.addresses[*].geocode_string": {
    rule:
      'Built from the re-strung parts (number + name + suffix, no suite) + city + hardcoded "Ontario" + postal from the export doc. For a range, the primary uses the FIRST individual number. This is the string geocoding actually uses, not the display.',
    storage: "addresses JSON: property.addresses[i].geocode_string",
    readers: ["cleo/resolver/chain.py (_geocode_address)"],
  },
  "addresses:property.addresses[*].display": {
    rule: "Human-readable re-assembly of the components.",
    storage: "addresses JSON: property.addresses[i].display",
    readers: [
      "engines/rt/compile.py (into the clean record)",
      "cleo/compiler/writer.py (only addresses[0].display reaches the DB)",
    ],
  },

  // ---- CLEAN RECORD ----
  "clean:property.addresses[*].search_keys": {
    rule:
      "Lookup keys: full (number + name + suffix), partial (number + name), plus ordinal swaps (fifth <-> 5th).",
    storage: "clean record only: property.addresses[i].search_keys",
    readers: ["none in the main pipeline (only review tooling)"],
    drop:
      "Generated and then abandoned: no DB column, not read by the resolver or compiler. If field-matching should use these, that wire does not exist yet.",
  },
  "clean:property.addresses[*].variations": {
    rule: "Range expansion: the combined form plus one entry per individual civic number.",
    storage: "clean record only: property.addresses[i].variations",
    readers: ["cleo/resolver (consumes them for geocoding)"],
    drop:
      "Used for resolution, but never stored in the DB (no column). Invisible once the parcel is chosen.",
  },

  // ---- COMPILED (DB) ----
  "compiled:property.display_address": {
    rule:
      "The database write keeps ONLY addresses[0].display (and normalizes comma spacing).",
    storage: "DB: properties.display_address and transactions.display_address (one string)",
    readers: ["frontend property/transaction pages; property search"],
    drop:
      "This is the flatten point (cleo/compiler/writer.py:685). Every other address, all components, variations, search_keys, geocode_string and the original raw line are dropped here. Pick-up: a property_addresses child table modeled on transaction_mailing_addresses.",
  },
};

/** Look up lineage for a field id (array indices normalized to [*]). */
export function getLineage(id: string): FieldLineage | undefined {
  return LINEAGE[normalizeId(id)] ?? LINEAGE[id];
}
