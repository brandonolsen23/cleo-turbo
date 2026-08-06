"""
Spine schema — identity and link tables.

Ownership
---------
These tables are **owned by the spine builder**, not by the DB compiler. They
are deliberately kept OUT of `drop_derived_tables()` so that a compiler run or
a `--rebuild` cannot silently wipe them: the compiler does not populate them,
so if it dropped them the spine would vanish on the next pipeline run.

`rebuild_spine_tables()` is the only thing that drops them, and it repopulates
in the same pass. This follows the existing precedent in cleo/database/schema.py
for labelling and org tables.

No existing table is modified. `entities`, `entity_appearances`, `id_mappings`,
`properties`, `transactions` and every CRM table are untouched.

See docs/spine-phase-a.md.
"""

SPINE_TABLES = """
-- ============================================================
-- IDENTITY TABLES — one row per real-world thing, deduped
-- ============================================================

-- Addresses. Key is city-scoped: "MISSISSAUGA|2825 eglinton avenue west".
-- Junk lines (legal descriptions, bare numbers) never reach this table; they
-- are recorded on `links` with evidence only. See docs/spine-phase-a.md 2.1.1.
CREATE TABLE IF NOT EXISTS identity_address (
    address_key     TEXT PRIMARY KEY,
    city            TEXT NOT NULL,
    normalized      TEXT NOT NULL,
    display         TEXT,
    street_number   TEXT,
    street_name     TEXT,
    street_suffix   TEXT,
    street_direction TEXT,
    suite_type      TEXT,
    suite_number    TEXT,
    region          TEXT,
    postal          TEXT,
    postal_source   TEXT,
    address_type    TEXT,
    geocodable      INTEGER DEFAULT 0,
    is_variation_of TEXT,
    -- The exact string that was sent to the geocoder. Reconstructing it from
    -- city + normalized loses the postal and misses the cache 96% of the time.
    geocode_string  TEXT,
    lat             REAL,
    lng             REAL,
    geocode_addr_type TEXT,
    geocode_loc_name  TEXT,
    geocode_score   REAL,
    n_links         INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_ia_city       ON identity_address(city);
CREATE INDEX IF NOT EXISTS idx_ia_normalized ON identity_address(normalized);
CREATE INDEX IF NOT EXISTS idx_ia_variation  ON identity_address(is_variation_of);

-- PINs. 9 digits, province-unique, never scoped.
CREATE TABLE IF NOT EXISTS identity_pin (
    pin       TEXT PRIMARY KEY,
    display   TEXT,
    has_more  INTEGER DEFAULT 0,
    n_links   INTEGER DEFAULT 0
);

-- Parcels. The ONLY identity holding geometry, which makes it the arbiter.
-- Minted from clean-data/parcels/ (PIP-confirmed geometry) or from a source
-- record's stated ARN. NEVER minted from a geocode result alone.
CREATE TABLE IF NOT EXISTS identity_parcel (
    arn             TEXT PRIMARY KEY,
    geometry_json   TEXT,
    centroid_lat    REAL,
    centroid_lng    REAL,
    area_sqm        REAL,
    municipality    TEXT,
    attributes_json TEXT,
    has_geometry    INTEGER DEFAULT 0,
    source          TEXT,
    n_links         INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_ip_geom ON identity_parcel(has_geometry);

-- Legal parts. Plan keys are province-unique ("43R-23352:PT18"); concession
-- keys are city-scoped ("MISSISSAUGA|CONC1:LOT101") because concession
-- numbering restarts in every township.
CREATE TABLE IF NOT EXISTS identity_legal (
    legal_key      TEXT PRIMARY KEY,
    key_class      TEXT NOT NULL,     -- plan | concession
    plan           TEXT,
    plan_type      TEXT,
    concession     TEXT,
    municipality   TEXT,
    unit_type      TEXT,              -- PT | LOT | BLK | U
    unit_number    TEXT,
    needs_township INTEGER DEFAULT 0,
    n_links        INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_il_class ON identity_legal(key_class);
CREATE INDEX IF NOT EXISTS idx_il_plan  ON identity_legal(plan);

-- ============================================================
-- LINKS — the spine. One row per assertion, carrying its evidence.
-- ============================================================
--
-- A source record never points at another source record. It only emits
-- assertions. Every relationship is discovered, never stated.
--
-- role is load-bearing: "sold this" and "mails from here" must never collapse
-- together. 20,733 addresses are BOTH a mailing address on one transaction and
-- the property that sold on another, so the address string cannot distinguish
-- them -- only role can. mailing_address_* is excluded from parcel traversal;
-- that rule is enforced centrally in cleo/spine/traverse.py.
CREATE TABLE IF NOT EXISTS links (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type   TEXT NOT NULL,      -- rt | gw | osm
    source_id     TEXT NOT NULL,
    -- address | pin | parcel | legal | entity
    -- `entity` has no identity_* table of its own: `entities.fingerprint` IS
    -- the identity table for parties, already deduped by Gate B. A party link
    -- joins straight to it, which is how a question crosses from the party
    -- half of the graph to the location half in one hop.
    identity_type TEXT NOT NULL,
    identity_key  TEXT NOT NULL,
    role          TEXT NOT NULL,
    method        TEXT NOT NULL,
    confidence    REAL,
    evidence_json TEXT,
    created_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_links_source   ON links(source_type, source_id);
-- source_id alone. SQLite cannot use the composite index above when the
-- leading column is absent, and every traversal starts "WHERE source_id = ?"
-- — without this each hop is a full scan of 1.5M rows.
CREATE INDEX IF NOT EXISTS idx_links_sid      ON links(source_id);
CREATE INDEX IF NOT EXISTS idx_links_identity ON links(identity_type, identity_key);
CREATE INDEX IF NOT EXISTS idx_links_role     ON links(role);
CREATE INDEX IF NOT EXISTS idx_links_method   ON links(method);

-- Address lines that were rejected as identities (junk: bare numbers, legal
-- descriptions, no street name). Kept so that a missing identity always means
-- "we never looked", never "we looked and dropped it".
CREATE TABLE IF NOT EXISTS link_rejects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,
    source_id   TEXT NOT NULL,
    raw_line    TEXT,
    reason      TEXT,
    created_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_lr_source ON link_rejects(source_type, source_id);
"""


SPINE_TABLE_NAMES = [
    "links",
    "link_rejects",
    "identity_address",
    "identity_pin",
    "identity_parcel",
    "identity_legal",
]


def create_spine_tables(conn):
    """Create spine tables if absent. Safe to call repeatedly."""
    conn.executescript(SPINE_TABLES)
    conn.commit()


def drop_spine_tables(conn):
    """Drop only spine tables.

    Deliberately NOT wired into drop_derived_tables() — the DB compiler does
    not populate these, so letting it drop them would delete the spine on
    every pipeline run.
    """
    for t in SPINE_TABLE_NAMES:
        conn.execute(f"DROP TABLE IF EXISTS {t}")
    conn.commit()


def rebuild_spine_tables(conn):
    """Drop and recreate. The builder calls this at the start of a full run."""
    drop_spine_tables(conn)
    create_spine_tables(conn)


def spine_counts(conn):
    """Row counts per spine table, for verification output."""
    out = {}
    for t in SPINE_TABLE_NAMES:
        try:
            out[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except Exception:
            out[t] = None
    return out
