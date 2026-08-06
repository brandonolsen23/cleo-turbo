"""
Compile stage — merges classified + addresses + parcel_links into Clean Records.

Reads:
    pipeline/classified/*.json     (transaction data, parties, contacts, broker)
    pipeline/addresses/*.json      (normalized addresses, search keys, ARN/PIN)
    pipeline/parcel_links/*.json   (parcel resolution: ARN → parcel file, or unresolved)

Writes:
    clean-data/rt/{RT_ID}.json     (one Clean Record per unique RT ID)

Deduplication:
    Early dedup now happens in dedup.py (before classify). By the time files
    reach compile, each RT ID should have only one file in classified/.
    The grouping/scoring logic below is kept as a SAFETY NET — if duplicates
    slip through, compile still picks the best one. In normal operation,
    every group will be size 1.

Usage:
    python3 compile.py
    python3 compile.py --limit 100
    python3 compile.py --dry-run
"""

import json
import os
import sys
import time
import argparse
from datetime import datetime, timezone

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, PROJECT_ROOT)
from engines.shared.io import safe_write_json
from engines.rt.building_size import parse_building_size
from engines.rt.address_normalizer.group import group_addresses
from engines.rt.legal_parser import parse_legal_description, build_keys


# Paths relative to this script (engines/rt/)
CLASSIFIED_DIR = os.path.join(os.path.dirname(__file__), 'pipeline', 'classified')
ADDRESSES_DIR = os.path.join(os.path.dirname(__file__), 'pipeline', 'addresses')
PARCEL_LINKS_DIR = os.path.join(os.path.dirname(__file__), 'pipeline', 'parcel_links')
GEOCODED_DIR = os.path.join(os.path.dirname(__file__), 'pipeline', 'geocoded')
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'clean-data', 'rt')

for d in [CLASSIFIED_DIR, ADDRESSES_DIR, PARCEL_LINKS_DIR, GEOCODED_DIR, OUTPUT_DIR]:
    globals()[list(globals().keys())[-1]]  # no-op, just to keep linter happy

CLASSIFIED_DIR = os.path.abspath(CLASSIFIED_DIR)
ADDRESSES_DIR = os.path.abspath(ADDRESSES_DIR)
PARCEL_LINKS_DIR = os.path.abspath(PARCEL_LINKS_DIR)
GEOCODED_DIR = os.path.abspath(GEOCODED_DIR)
OUTPUT_DIR = os.path.abspath(OUTPUT_DIR)


def score_record(classified, addresses, parcel_link):
    """Score a record for deduplication. Higher = better."""
    score = 0

    # Prefer join-verified records
    if classified.get('join_verified'):
        score += 10

    # Prefer records with ARN
    arn = addresses.get('arn', {}).get('api_format', '').strip()
    if arn and not all(c == '0' for c in arn):
        score += 5

    # Prefer records with a resolved parcel
    if parcel_link and parcel_link.get('resolved_arn'):
        score += 5

    # Prefer records with buyer contacts
    buyer_contacts = classified.get('buyer', {}).get('contacts', [])
    if buyer_contacts:
        score += 3

    # Prefer records with seller contacts
    seller_contacts = classified.get('seller', {}).get('contacts', [])
    if seller_contacts:
        score += 3

    # Prefer records with broker info
    brokers = classified.get('broker', {}).get('brokers', [])
    if brokers:
        score += 2

    # Prefer records with phone numbers
    if classified.get('buyer', {}).get('phone'):
        score += 1
    if classified.get('seller', {}).get('phone'):
        score += 1

    return score


def build_clean_record(classified, addresses):
    """Assemble the RT-only Clean Record from classified + addresses.

    D9 (clean/determination split): parcel resolution and geocoding are NOT
    included here - they are the external determination layer produced by
    engines/rt/determine.py. See docs/clean-determination-split-build-plan.md.
    """
    header = classified.get('header', {})
    seller = classified.get('seller', {})
    buyer = classified.get('buyer', {})
    site = classified.get('site', {})
    export = classified.get('export') or {}

    bldg_raw = export.get('bldg') or None
    bldg_value, bldg_unit = parse_building_size(bldg_raw)
    bldg_unparseable = bool(bldg_raw) and bldg_value is None

    # Address grouping (approved 2026-08-04): stamps group_index/group_role
    # per line, returns group summaries. Additive; see address_normalizer/group.py.
    prop_addresses = addresses.get('property', {}).get('addresses', [])
    address_groups = group_addresses(prop_addresses)

    # Legal descriptions (2026-08-05). RT states them as free text; the land
    # registry identifies a parcel by plan + part/lot/block, so parsing them
    # yields a third join path alongside ARN and PIN — and the only one
    # available when both are missing (RT79077: no ARN, one PIN, 43 parts).
    #
    # They arrive in TWO places and are parsed with the SAME parser so the two
    # cannot drift:
    #   1. site.legal_description  (from detail.site_lines)
    #   2. header address lines typed legal_description / lot_continuation
    legal = parse_legal_description(site.get('legal_description', ''))

    legal_ids = list(legal['identifiers'])
    legal_instruments = list(legal['instruments'])
    for addr in prop_addresses:
        if addr.get('type') not in ('legal_description', 'lot_continuation'):
            continue
        sub = parse_legal_description(addr.get('original', ''))
        # Attach to the address line itself, so the entity survives per-address.
        addr['legal_identifiers'] = sub['identifiers']
        addr['legal_keys'] = sub['keys']
        legal_ids.extend(sub['identifiers'])
        legal_instruments.extend(sub['instruments'])

    legal_keys = build_keys(legal_ids)
    legal_status = legal['status']
    if legal_status != 'parsed' and legal_keys:
        legal_status = 'parsed'

    return {
        'source_id': classified['rt_id'],
        'source': 'rt',
        'source_folder': classified.get('source_folder', ''),
        'source_position': classified.get('position'),
        'compiled_at': datetime.now(timezone.utc).isoformat(),

        'transaction': {
            'sale_date': header.get('sale_date'),
            'sale_price': header.get('sale_price'),
            'transaction_note': header.get('transaction_note', ''),
            'city': header.get('city', ''),
            'region': header.get('region', ''),
        },

        'property': {
            'addresses': prop_addresses,
            'address_groups': address_groups,
            'city': addresses.get('property', {}).get('city', ''),
            'region': addresses.get('property', {}).get('region', ''),
            'postal': addresses.get('property', {}).get('postal_from_export', ''),
        },

        'seller': {
            'parties': seller.get('parties', []),
            'phone': seller.get('phone', ''),
            'trade_name': seller.get('trade_name', ''),
            'contacts': seller.get('contacts', []),
            'care_of': seller.get('care_of'),
            'law_firms': seller.get('law_firms', []),
            'companies': seller.get('companies', []),
            'address': addresses.get('seller', {}).get('address', {}),
        },

        'buyer': {
            'parties': buyer.get('parties', []),
            'phone': buyer.get('phone', ''),
            'trade_name': buyer.get('trade_name', ''),
            'contacts': buyer.get('contacts', []),
            'care_of': buyer.get('care_of'),
            'law_firms': buyer.get('law_firms', []),
            'companies': buyer.get('companies', []),
            'address': addresses.get('buyer', {}).get('address', {}),
        },

        'site': {
            'pin': addresses.get('pin', {}),
            'arn': addresses.get('arn', {}),
            'acreage': site.get('acreage'),
            # Land area, unified with GW (2026-08-06). RT states acres, GW
            # states square feet; both now populate the same canonical field
            # so "how big is the land" is one question with one answer.
            # Building size stays separate below — it is a different fact.
            'land_area_sqft': (round(site['acreage'] * 43560.0, 1)
                               if site.get('acreage') else None),
            'land_area_acres': site.get('acreage'),
            'land_area_source': 'rt_export_acreage' if site.get('acreage') else None,
            'building_size_raw': bldg_raw,
            'building_size_value': bldg_value,
            'building_size_unit': bldg_unit,
            'building_size_unparseable': bldg_unparseable,
            'legal_description': site.get('legal_description', ''),
            'legal_identifiers': legal_ids,
            'legal_keys': legal_keys,
            'legal_instruments': sorted(set(legal_instruments)),
            'legal_parse_status': legal_status,
            'legal_part_count': sum(
                len(e['parts']) + len(e['lots']) + len(e['blocks']) + len(e['units'])
                for e in legal_ids if not e['is_exception']
            ),
            'location': site.get('location', ''),
            'surface_rights_only': site.get('surface_rights_only', False),
        },

        'consideration': classified.get('consideration', {}),

        'broker': classified.get('broker', {}),

        'description': classified.get('description', {}),

        'photos': classified.get('photos', {}),
    }


def run(limit=None, dry_run=False):
    """Run the Compile stage."""

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Build file list — we need files that exist in all three pipeline dirs
    classified_files = set(f for f in os.listdir(CLASSIFIED_DIR) if f.endswith('.json'))
    addresses_files = set(f for f in os.listdir(ADDRESSES_DIR) if f.endswith('.json'))
    parcel_links_files = set(f for f in os.listdir(PARCEL_LINKS_DIR) if f.endswith('.json')) if os.path.isdir(PARCEL_LINKS_DIR) else set()

    # Files present in both classified and addresses (parcel_links may be missing for some)
    all_files = sorted(classified_files & addresses_files)

    print(f'Cleo Engine — Compile')
    print(f'Classified files:   {len(classified_files):,}')
    print(f'Addresses files:    {len(addresses_files):,}')
    print(f'Parcel links files: {len(parcel_links_files):,}')
    print(f'Files to process:   {len(all_files):,}')
    print()

    # Group by RT ID for deduplication
    # Filename format: RT{id}__{region}__{type}__{page}__pos{NNN}.json
    rt_groups = {}
    for fname in all_files:
        rt_id = fname.split('__')[0]  # e.g. "RT100000"
        if rt_id not in rt_groups:
            rt_groups[rt_id] = []
        rt_groups[rt_id].append(fname)

    unique_ids = len(rt_groups)
    duplicated = sum(1 for files in rt_groups.values() if len(files) > 1)

    print(f'Unique RT IDs:      {unique_ids:,}')
    print(f'IDs with duplicates: {duplicated:,}')
    print(f'Total after dedup:  {unique_ids:,}')
    print()

    if dry_run:
        # Show duplicate distribution
        dup_counts = {}
        for files in rt_groups.values():
            n = len(files)
            dup_counts[n] = dup_counts.get(n, 0) + 1
        print('Duplicate distribution:')
        for n in sorted(dup_counts.keys()):
            label = f'{n} file{"s" if n > 1 else ""}'
            print(f'  {label}: {dup_counts[n]:,} RT IDs')
        return

    if limit:
        rt_ids = sorted(rt_groups.keys())[:limit]
    else:
        rt_ids = sorted(rt_groups.keys())

    # Process each unique RT ID
    stats = {'compiled': 0, 'errors': 0, 'with_parcel': 0, 'without_parcel': 0}
    start_time = time.time()

    for i, rt_id in enumerate(rt_ids):
        try:
            candidate_files = rt_groups[rt_id]

            # Load all candidates and score them
            best_fname = None
            best_score = -1
            best_data = None

            for fname in candidate_files:
                with open(os.path.join(CLASSIFIED_DIR, fname)) as f:
                    classified = json.load(f)
                with open(os.path.join(ADDRESSES_DIR, fname)) as f:
                    addresses = json.load(f)

                parcel_link = None
                if fname in parcel_links_files:
                    with open(os.path.join(PARCEL_LINKS_DIR, fname)) as f:
                        parcel_link = json.load(f)

                s = score_record(classified, addresses, parcel_link)
                if s > best_score:
                    best_score = s
                    best_fname = fname
                    best_data = (classified, addresses, parcel_link)

            # Build the RT-only Clean Record from the best candidate.
            # D9: parcel resolution + geocoding are the determination layer now
            # (engines/rt/determine.py), not part of the clean record.
            classified, addresses, _parcel_link = best_data

            clean_record = build_clean_record(classified, addresses)

            # Write to clean-data/rt/
            out_path = os.path.join(OUTPUT_DIR, f'{rt_id}.json')
            safe_write_json(out_path, clean_record)

            stats['compiled'] += 1

        except Exception as e:
            stats['errors'] += 1
            if stats['errors'] <= 10:
                print(f'  ERROR: {rt_id}: {e}')

        # Progress
        if (i + 1) % 5000 == 0 or (i + 1) == len(rt_ids):
            elapsed = time.time() - start_time
            rate = (i + 1) / elapsed if elapsed > 0 else 0
            print(
                f'  [{i+1:,}/{len(rt_ids):,}] '
                f'compiled: {stats["compiled"]:,}  '
                f'with_parcel: {stats["with_parcel"]:,}  '
                f'errors: {stats["errors"]:,}  '
                f'({rate:.0f} rec/s, {elapsed:.0f}s)'
            )

    elapsed = time.time() - start_time
    print()
    print(f'Done in {elapsed:.1f}s')
    print(f'  Compiled:       {stats["compiled"]:,}')
    print(f'  Errors:         {stats["errors"]:,}')
    print(f'  Output dir:     {OUTPUT_DIR}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Compile Clean Records from pipeline outputs')
    parser.add_argument('--limit', type=int, help='Compile only the first N unique RT IDs')
    parser.add_argument('--dry-run', action='store_true', help='Show stats without compiling')
    args = parser.parse_args()

    run(limit=args.limit, dry_run=args.dry_run)
