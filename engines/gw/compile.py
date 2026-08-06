"""
GeoWarehouse Compiler -- merges all pipeline stages into clean records.

Input:  engines/gw/pipeline/{parsed,normalized,parcel_links}/{GW_ID}.json
Output: clean-data/gw/{GW_ID}.json

Usage:
    python engines/gw/compile.py
    python engines/gw/compile.py --dry-run
"""

import json
import re
import os
import sys
import argparse
from datetime import datetime, timezone

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, PROJECT_ROOT)
from engines.shared.io import safe_write_json
from cleo.legal import parse as legal_parse
from engines.gw.normalize import parse_date, parse_price

PARSED_DIR = os.path.join(PROJECT_ROOT, 'engines', 'gw', 'pipeline', 'parsed')
NORMALIZED_DIR = os.path.join(PROJECT_ROOT, 'engines', 'gw', 'pipeline', 'normalized')
PARCEL_LINKS_DIR = os.path.join(PROJECT_ROOT, 'engines', 'gw', 'pipeline', 'parcel_links')
CLEAN_DIR = os.path.join(PROJECT_ROOT, 'clean-data', 'gw')
# Determination sidecar — parcel resolution lives here, not in the clean
# record. Mirrors engines/rt/pipeline/parcel_links/.
DETERMINATION_DIR = os.path.join(PROJECT_ROOT, 'clean-data', 'gw-parcel-links')


def _parse_measure(raw):
    """'130,598  ft²' -> 130598.0 ; '1,581 ft' -> 1581.0. None when absent."""
    if not raw:
        return None
    m = re.search(r'([\d,]+(?:\.\d+)?)', str(raw))
    if not m:
        return None
    try:
        return float(m.group(1).replace(',', ''))
    except ValueError:
        return None


def load_json(directory, fname):
    """Load a JSON file, return None if missing."""
    path = os.path.join(directory, fname)
    if not os.path.isfile(path):
        return None
    with open(path) as f:
        return json.load(f)


def compile_record(parsed, normalized, parcel_link):
    """Merge pipeline stages into a single clean record."""
    gw_id = parsed.get('gw_id', '')
    addr = normalized.get('address') or {}
    norm_assessments = normalized.get('assessments', [])
    resolutions = parcel_link.get('resolutions', []) if parcel_link else []

    # Build resolution lookup by ARN
    resolution_map = {}
    for r in resolutions:
        if r.get('arn'):
            resolution_map[r['arn']] = r

    # Build assessments with parcel info
    assessments = []
    primary_arn = None
    all_legal_keys = []
    all_legal_identifiers = []
    all_legal_instruments = []
    for a in norm_assessments:
        arn_api = a.get('arn_api', '')
        res = resolution_map.get(arn_api, {})

        assessment = {
            'arn': a.get('arn', ''),
            'arn_api': arn_api,
            'zoning': a.get('zoning', ''),
            'assessed_value': a.get('assessed_value'),
            'valuation_date': a.get('valuation_date', ''),
            'property_code': a.get('property_code', ''),
            'property_description': a.get('property_description', ''),
            'frontage_ft': a.get('frontage_ft'),
            'depth_ft': a.get('depth_ft'),
            'site_area_sqft': a['site_area']['value'] if a.get('site_area') and a['site_area'].get('unit') == 'sqft' else None,
            'acreage': a.get('acreage'),
            'municipality': a.get('municipality', ''),
            'owner_names_mpac': a.get('owner_names_mpac', ''),
            'owner_mailing_address': a.get('owner_mailing_address', ''),
            'legal_description': a.get('legal_description', ''),
        }

        # Legal descriptions, parsed with the GW dialect (2026-08-06).
        # GW writes one flat string where a new designator opens a new segment;
        # RT writes one fragment per line. Using RT's parser here mis-attributes
        # one plan's parts to another, so the dialect is always explicit.
        legal_muni = a.get('municipality', '') or addr.get('display_city', '')
        parsed_legal = legal_parse(
            assessment['legal_description'], dialect='gw', municipality=legal_muni)
        assessment['legal_identifiers'] = [i.to_dict() for i in parsed_legal.identifiers]
        assessment['legal_keys'] = parsed_legal.keys
        assessment['legal_instruments'] = parsed_legal.instruments
        assessment['legal_parse_status'] = parsed_legal.status
        assessment['legal_part_count'] = parsed_legal.part_count

        assessments.append(assessment)
        all_legal_keys.extend(parsed_legal.keys)
        all_legal_identifiers.extend(assessment['legal_identifiers'])
        all_legal_instruments.extend(parsed_legal.instruments)

        if not primary_arn and arn_api:
            primary_arn = arn_api

    # Find primary resolution
    primary_res = resolution_map.get(primary_arn, {})

    # The land-registry legal description — a different text from the
    # assessment one, with its own grammar, so its own dialect.
    summary = parsed.get('summary') or {}
    registry_legal_raw = (summary.get('legal_description') or '').strip()
    registry_muni = (norm_assessments[0].get('municipality', '')
                     if norm_assessments else '') or addr.get('display_city', '')
    if registry_legal_raw:
        _r = legal_parse(registry_legal_raw, dialect='gw_registry',
                         municipality=registry_muni)
        registry_legal = {
            'identifiers': [i.to_dict() for i in _r.identifiers],
            'keys': _r.keys,
            'instruments': _r.instruments,
            'status': _r.status,
        }
    else:
        registry_legal = {'identifiers': [], 'keys': [], 'instruments': [],
                          'status': 'unparsed'}

    lot_area_sqft = _parse_measure(summary.get('lot_size_area', ''))
    lot_perimeter_ft = _parse_measure(summary.get('lot_size_perimeter', ''))

    record = {
        'source_id': gw_id,
        'source': 'gw',
        'source_file': parsed.get('source_file', ''),
        'compiled_at': datetime.now(timezone.utc).isoformat(),
        'pin': normalized.get('pin_api', '') or parsed.get('pin', ''),
        'property': {
            'display_address': addr.get('display_street', ''),
            'city': addr.get('display_city', ''),
            'province': addr.get('province', 'ON'),
            'postal': addr.get('postal_code', ''),
            'municipality': (norm_assessments[0].get('municipality', '') if norm_assessments else ''),
            'geocode_string': addr.get('geocode_string'),
            'components': addr.get('components'),
            # Unified with RT (2026-08-06): same search_keys and range
            # variations, produced by the same code, so the two sources key
            # identically for the same building.
            'search_keys': addr.get('search_keys') or [],
            'variations': addr.get('variations') or [],
            'geocodable': bool(addr.get('geocodable')),
            # Every address GW stated, labelled by where it came from.
            # 28.6% of records disagree between the top-of-record address and
            # the MPAC municipal line — sometimes a different street entirely.
            'addresses': [
                {
                    'original': a.get('original', ''),
                    'source_field': a.get('source_field', ''),
                    'display': a.get('display_street', ''),
                    'city': a.get('display_city', ''),
                    'postal': a.get('postal_code', ''),
                    'components': a.get('components') or {},
                    'search_keys': a.get('search_keys') or [],
                    'variations': a.get('variations') or [],
                    'geocodable': bool(a.get('geocodable')),
                    'geocode_string': a.get('geocode_string'),
                    'type': 'street_address',
                }
                for a in (normalized.get('addresses') or [])
            ],
        },

        # Where the current owner receives mail — the corporate/HQ address.
        # Never the land: it carries its own role so it can never become a
        # path to a parcel, same discipline as RT's mailing addresses.
        'owner_mailing': normalized.get('owner_mailing'),

        # Site block, named to match RT's `site`. Legal descriptions live per
        # assessment in GW (an ARN can carry its own), and are also rolled up
        # here so a consumer can read one place regardless of source.
        #
        # GW states the legal description TWICE and they are different texts.
        # The registry version is authoritative and carries easements, S/T
        # clauses and instrument references the assessment version drops.
        # Both are kept, parsed by their own dialect, and their keys merged.
        'site': {
            'pin': normalized.get('pin_api', '') or parsed.get('pin', ''),
            'arn': primary_arn or '',
            'legal_description': '\n'.join(
                a['legal_description'] for a in assessments if a.get('legal_description')),
            'legal_description_registry': registry_legal_raw,
            'legal_identifiers': all_legal_identifiers + registry_legal['identifiers'],
            'legal_keys': sorted(set(all_legal_keys) | set(registry_legal['keys'])),
            'legal_keys_assessment': sorted(set(all_legal_keys)),
            'legal_keys_registry': sorted(set(registry_legal['keys'])),
            'legal_instruments': sorted(
                set(all_legal_instruments) | set(registry_legal['instruments'])),
            'legal_parse_status': (
                'parsed' if (all_legal_keys or registry_legal['keys']) else
                ('partial' if all_legal_identifiers else 'unparsed')),
            'legal_parse_status_registry': registry_legal['status'],
            'legal_part_count': sum(
                a.get('legal_part_count', 0) for a in assessments),
        },

        # Parcel dimensions as GW states them. Land size is fundamental and
        # was parsed then dropped at compile until 2026-08-06.
        'lot': {
            'area_raw': (parsed.get('summary') or {}).get('lot_size_area', ''),
            'area_sqft': lot_area_sqft,
            'perimeter_raw': (parsed.get('summary') or {}).get('lot_size_perimeter', ''),
            'perimeter_ft': lot_perimeter_ft,
        },

        # The headline sale GW shows at the top of the record. Distinct from
        # sales_history, which is the full list.
        'last_sale': {
            'date': parse_date((parsed.get('summary') or {}).get('last_sale_date', '')),
            'amount': parse_price((parsed.get('summary') or {}).get('last_sale_price', '')),
            'party_to': ((parsed.get('summary') or {}).get('party_to', '') or '').rstrip(';').strip(),
        },
        'owner': {
            'name': (norm_assessments[0].get('owner_names_mpac', '') if norm_assessments
                     else parsed.get('summary', {}).get('owner_names', '')),
            'mailing_address': (norm_assessments[0].get('owner_mailing_address', '') if norm_assessments else ''),
        },
        'registry': {
            'ownership_type': parsed.get('registry', {}).get('ownership_type', ''),
            'property_type': parsed.get('registry', {}).get('property_type', ''),
            'land_registry_status': parsed.get('registry', {}).get('land_registry_status', ''),
            'registration_type': parsed.get('registry', {}).get('registration_type', ''),
            'lro': parsed.get('registry', {}).get('land_registry_office', ''),
        },
        'assessments': assessments,
        'sales_history': normalized.get('sales_history', []),
        'quality': {
            'has_mpac_data': parsed.get('has_mpac_data', False),
            'is_active': parsed.get('is_active', True),
            'address_parsed': addr is not None and bool(addr.get('street')),
            'issues': normalized.get('issues', []),
        },
    }

    # Determination (2026-08-06). Parcel resolution is an OUTPUT of the
    # resolver, not something the source said, so it does not belong in a
    # clean record. RT keeps it in pipeline/parcel_links/; GW now mirrors
    # that with clean-data/gw-parcel-links/. cleo/compiler/reader.py merges
    # it back for consumers that need it, so nothing downstream changes.
    determination = {
        'source_id': gw_id,
        'resolved_arn': primary_arn if primary_res.get('parcel_file') else None,
        'method': primary_res.get('method', ''),
        'parcel_file': primary_res.get('parcel_file'),
        'per_assessment': [
            {
                'arn_api': a.get('arn_api', ''),
                'resolved': resolution_map.get(a.get('arn_api', ''), {}).get(
                    'method') in ('arn_cache', 'arn_api'),
                'method': resolution_map.get(a.get('arn_api', ''), {}).get('method', ''),
                'parcel_file': resolution_map.get(a.get('arn_api', ''), {}).get('parcel_file'),
            }
            for a in assessments
        ],
    }

    return record, determination


def run(dry_run=False):
    """Compile all GW pipeline stages into clean records."""
    if not os.path.isdir(PARSED_DIR):
        print(f'ERROR: Parsed directory not found: {PARSED_DIR}')
        sys.exit(1)

    files = sorted(f for f in os.listdir(PARSED_DIR)
                   if f.endswith('.json') and not f.startswith('_'))

    print('Cleo Engine -- Compile GeoWarehouse Records')
    print(f'Records: {len(files):,}')
    print()

    os.makedirs(CLEAN_DIR, exist_ok=True)
    os.makedirs(DETERMINATION_DIR, exist_ok=True)

    stats = {'compiled': 0, 'resolved': 0, 'unresolved': 0, 'errors': 0,
             'legal_parsed': 0, 'legal_keys': 0}

    for fname in files:
        try:
            parsed = load_json(PARSED_DIR, fname)
            normalized = load_json(NORMALIZED_DIR, fname)
            parcel_link = load_json(PARCEL_LINKS_DIR, fname)

            if not parsed or not normalized:
                stats['errors'] += 1
                continue

            record, determination = compile_record(parsed, normalized, parcel_link)

            if determination['resolved_arn']:
                stats['resolved'] += 1
            else:
                stats['unresolved'] += 1

            if record['site']['legal_parse_status'] == 'parsed':
                stats['legal_parsed'] += 1
            stats['legal_keys'] += len(record['site']['legal_keys'])

            if not dry_run:
                safe_write_json(os.path.join(CLEAN_DIR, fname), record)
                safe_write_json(os.path.join(DETERMINATION_DIR, fname), determination)

            stats['compiled'] += 1

        except Exception as e:
            stats['errors'] += 1
            print(f'  ERROR {fname}: {e}')

    print(f'Compiled:     {stats["compiled"]:,}')
    print(f'Resolved:     {stats["resolved"]:,}')
    print(f'Unresolved:   {stats["unresolved"]:,}')
    print(f'Legal parsed: {stats["legal_parsed"]:,}  ({stats["legal_keys"]:,} keys)')
    print(f'Errors:       {stats["errors"]:,}')

    final = len([f for f in os.listdir(CLEAN_DIR) if f.endswith('.json') and not f.startswith('_')]) if not dry_run else 0
    if not dry_run:
        print(f'\nTotal in clean-data/gw/: {final:,}')


def main():
    parser = argparse.ArgumentParser(description='Compile GeoWarehouse clean records')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    run(dry_run=args.dry_run)


if __name__ == '__main__':
    main()
