"""
GeoWarehouse Normalizer -- cleans addresses, dates, prices, and PIN/ARN formats.

Input:  engines/gw/pipeline/parsed/{GW_ID}.json
Output: engines/gw/pipeline/normalized/{GW_ID}.json

Usage:
    python engines/gw/normalize.py
    python engines/gw/normalize.py --dry-run
"""

import json
import os
import re
import sys
import argparse
from datetime import datetime

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

PARSED_DIR = os.path.join(PROJECT_ROOT, 'engines', 'gw', 'pipeline', 'parsed')
NORMALIZED_DIR = os.path.join(PROJECT_ROOT, 'engines', 'gw', 'pipeline', 'normalized')


# ================================================================
# Address parsing
# ================================================================

# Canonical decomposer shared with the RT lane (cleo/address/decompose.py).
# GW previously used the lightweight decompose_simple; it now gets the full
# 11-step decomposer so both lanes normalize addresses identically.
from cleo.address.decompose import decompose
from cleo.address.normalize import to_title_case
from cleo.address.geocode import build_geocode_string


def parse_mpac_address(property_address, municipality=''):
    """Parse MPAC property address into components.

    Input:  "121 CONCESSION ST E TILLSONBURG ON N4G4W4"
    Output: {street, city, province, postal_code, display_street, display_city,
             geocode_string, components}
    """
    if not property_address:
        return None

    raw = property_address.strip()

    # Extract postal code
    postal_match = re.search(r'([A-Z]\d[A-Z])\s?(\d[A-Z]\d)\s*$', raw)
    postal = ''
    if postal_match:
        postal = f'{postal_match.group(1)} {postal_match.group(2)}'
        raw = raw[:postal_match.start()].strip()

    # Strip trailing province
    raw = re.sub(r'\s+ON\s*$', '', raw).strip()

    # Use municipality as anchor to split street from city
    street = raw
    city = municipality.strip() if municipality else ''

    if municipality:
        muni_upper = municipality.upper().strip()
        idx = raw.upper().rfind(muni_upper)
        if idx > 0:
            street = raw[:idx].strip()
            city = raw[idx:idx + len(muni_upper)]

    # Use the canonical decomposer for consistent components + display
    components = decompose(street)
    display_street = components['display']
    display_city = to_title_case(city) if city else ''

    # Same search_keys and range variations RT produces. Without these, GW and
    # RT addresses are normalized by different code and the same building can
    # yield two different keys — which is exactly the mix-matching we are
    # trying to prevent. Unified 2026-08-06.
    from engines.rt.address_normalizer.expand import (
        expand_range,
        generate_search_keys,
        is_geocodable,
    )

    search_keys = generate_search_keys(components)
    variations = expand_range(components)
    for v in variations:
        if v.get('search_key') and v['search_key'] not in search_keys:
            search_keys.append(v['search_key'])
        if is_geocodable(components):
            v['geocode_string'] = build_geocode_string(
                v['display'], display_city, 'ON', postal)

    return {
        'street': street,
        'city': city,
        'province': 'ON',
        'postal_code': postal,
        'display_street': display_street,
        'display_city': display_city,
        'geocode_string': build_geocode_string(display_street, display_city, 'ON', postal) if display_street else None,
        'components': components,
        'search_keys': search_keys,
        'variations': variations,
        'geocodable': is_geocodable(components),
    }


def parse_owner_mailing_address(raw):
    """Decompose an owner mailing address.

    GW writes it as one flat run: '4 ABACUS RD UNIT 3 BRAMPTON ON L6T 5J6'.
    No commas, city and province embedded. Peel the postal and province off
    the end, treat the token before them as the city, and decompose the rest
    with the shared decomposer so it keys like every other address.
    """
    if not raw or not str(raw).strip():
        return None

    s = ' '.join(str(raw).upper().split())
    postal = ''
    m = re.search(r'([A-Z]\d[A-Z])\s?(\d[A-Z]\d)\s*$', s)
    if m:
        postal = f'{m.group(1)} {m.group(2)}'
        s = s[:m.start()].strip()

    province = ''
    m = re.search(r'\b(ON|ONTARIO|AB|BC|MB|NB|NL|NS|NT|NU|PE|QC|SK|YT)\s*$', s)
    if m:
        province = 'ON' if m.group(1).startswith('ON') else m.group(1)
        s = s[:m.start()].strip()

    # Anchor on the street-type token rather than scanning backwards from the
    # end. Scanning back breaks two-word municipalities: "700 LAWRENCE AVE W
    # NORTH YORK" stops at NORTH and yields city "York".
    #
    # Everything up to and including the last street type (plus a trailing
    # direction and any unit block) is the street; whatever follows is the city.
    STREET_TYPES = {
        'RD', 'ROAD', 'ST', 'STREET', 'AVE', 'AV', 'AVENUE', 'DR', 'DRIVE',
        'BLVD', 'BOULEVARD', 'CRT', 'CT', 'COURT', 'CRES', 'CRESCENT', 'PL',
        'PLACE', 'WAY', 'LANE', 'LN', 'HWY', 'HIGHWAY', 'PKWY', 'PARKWAY',
        'TERR', 'TERRACE', 'CIR', 'CIRCLE', 'TRAIL', 'TRL', 'GATE', 'GDNS',
        'GARDENS', 'SQ', 'SQUARE', 'LINE', 'CONC', 'SIDEROAD', 'SDRD',
    }
    DIRECTIONS = {'N', 'S', 'E', 'W', 'NE', 'NW', 'SE', 'SW'}
    UNIT_MARKERS = {'UNIT', 'SUITE', 'STE', 'APT', 'APARTMENT', 'FLOOR', 'FL',
                    'PH', 'BOX', 'PO', 'RR', 'BSMT', '#'}

    tokens = s.split()
    last_type = -1
    for i, t in enumerate(tokens):
        if t.strip('.,') in STREET_TYPES:
            last_type = i

    if last_type >= 0:
        cut = last_type + 1
        # A single trailing direction belongs to the street.
        if cut < len(tokens) and tokens[cut].strip('.,') in DIRECTIONS:
            cut += 1
        # A unit block belongs to the street.
        if cut < len(tokens) and tokens[cut].strip('.,#') in UNIT_MARKERS:
            cut += 1
            while cut < len(tokens) and not re.fullmatch(r"[A-Z]{2,}", tokens[cut]):
                cut += 1
        street = ' '.join(tokens[:cut])
        city = ' '.join(tokens[cut:])
    else:
        # No recognisable street type — treat the last token as the city.
        street = ' '.join(tokens[:-1]) if len(tokens) > 1 else ' '.join(tokens)
        city = tokens[-1] if len(tokens) > 1 else ''

    components = decompose(street) if street else {}
    display_street = components.get('display', to_title_case(street))
    display_city = to_title_case(city) if city else ''

    from engines.rt.address_normalizer.expand import (
        generate_search_keys, is_geocodable)

    return {
        'original': str(raw).strip(),
        'street': street,
        'city': city,
        'province': province or 'ON',
        'postal_code': postal,
        'display_street': display_street,
        'display_city': display_city,
        'components': components,
        'search_keys': generate_search_keys(components) if components else [],
        'geocodable': is_geocodable(components) if components else False,
        'geocode_string': build_geocode_string(
            display_street, display_city, province or 'ON', postal
        ) if display_street else None,
    }


# ================================================================
# Price/date/area normalization
# ================================================================

def parse_price(raw):
    """Parse "$3,700,000" → 3700000"""
    if not raw:
        return None
    digits = re.sub(r'[^\d]', '', raw)
    return int(digits) if digits else None


def parse_date(raw):
    """Parse "Oct 28, 2020" → "2020-10-28" """
    if not raw:
        return None
    for fmt in ('%b %d, %Y', '%B %d, %Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(raw.strip(), fmt).strftime('%Y-%m-%d')
        except ValueError:
            continue
    return raw  # return original if unparseable


def parse_site_area(raw):
    """Parse site area from MPAC format.

    "104963.55F" → {value: 104963.55, unit: "sqft", acres: 2.41}
    "50,806  ft²" → {value: 50806, unit: "sqft", acres: 1.17}
    """
    if not raw or raw.strip() in ('', 'N/A'):
        return None

    text = raw.strip()

    # MPAC format: "104963.55F" or "500M"
    mpac_match = re.match(r'^([\d,.]+)\s*([FM])\s*$', text)
    if mpac_match:
        value = float(mpac_match.group(1).replace(',', ''))
        unit = 'sqft' if mpac_match.group(2) == 'F' else 'sqm'
        acres = value / 43560 if unit == 'sqft' else value / 4046.86
        return {'value': round(value, 2), 'unit': unit, 'acres': round(acres, 2)}

    # Display format: "50,806  ft²" or "1.2  acres"
    display_match = re.match(r'^([\d,.]+)\s*(ft²|sq\s*ft|acres?|ac|m²|hectares?|ha)', text, re.IGNORECASE)
    if display_match:
        value = float(display_match.group(1).replace(',', ''))
        unit_raw = display_match.group(2).lower()
        if 'ft' in unit_raw:
            return {'value': round(value, 2), 'unit': 'sqft', 'acres': round(value / 43560, 2)}
        elif 'acre' in unit_raw or unit_raw == 'ac':
            return {'value': round(value, 2), 'unit': 'acres', 'acres': round(value, 2)}
        elif 'm' in unit_raw:
            return {'value': round(value, 2), 'unit': 'sqm', 'acres': round(value / 4046.86, 2)}
        elif 'hectare' in unit_raw or unit_raw == 'ha':
            return {'value': round(value, 2), 'unit': 'hectares', 'acres': round(value * 2.471, 2)}

    return None


def parse_dimension(raw):
    """Parse "237.84 ft" → 237.84 (float in feet), or None."""
    if not raw or raw.strip() in ('', 'N/A'):
        return None
    m = re.match(r'^([\d,.]+)', raw.strip())
    if m:
        return float(m.group(1).replace(',', ''))
    return None


def format_pin(raw):
    """Normalize PIN to 9-digit api_format."""
    if not raw:
        return ''
    digits = re.sub(r'[^\d]', '', raw)
    if not digits:
        return ''
    return digits.zfill(9)


def format_arn(raw):
    """Normalize ARN to 20-digit api_format."""
    if not raw:
        return ''
    digits = re.sub(r'[^\d]', '', raw)
    if not digits:
        return ''
    return digits.ljust(20, '0')[:20]


# ================================================================
# Record normalizer
# ================================================================

def normalize_record(record):
    """Normalize a parsed GW record."""
    normalized = dict(record)  # shallow copy base fields
    issues = []

    # --- Addresses ---
    # GW states the address in three places and they genuinely disagree:
    # 296 of 1,036 records (28.6%) have a different street number at the top
    # of the record than in the MPAC municipal line, and some are a different
    # street entirely (421 Bryne Dr vs 37 Caplan Ave). Keeping only one loses
    # a real address, so capture every one, labelled by where it came from.
    # `address` below stays the primary for backward compatibility.
    all_addresses = []
    seen_addr = set()

    def _collect(raw, municipality, source_field):
        if not raw or not str(raw).strip():
            return
        if str(raw).strip().upper() in ('ADDRESS NOT AVAILABLE', 'N/A'):
            return
        a = parse_mpac_address(str(raw), municipality or '')
        if not a or not a.get('street'):
            return
        fingerprint = (a.get('display_street', ''), a.get('display_city', ''))
        if fingerprint in seen_addr:
            return
        seen_addr.add(fingerprint)
        a['source_field'] = source_field
        a['original'] = str(raw).strip()
        if not a.get('search_keys') and a.get('components'):
            from engines.rt.address_normalizer.expand import (
                expand_range, generate_search_keys, is_geocodable)
            comp = a['components']
            a['search_keys'] = generate_search_keys(comp)
            a['variations'] = expand_range(comp)
            for v in a['variations']:
                if v.get('search_key') and v['search_key'] not in a['search_keys']:
                    a['search_keys'].append(v['search_key'])
            a['geocodable'] = is_geocodable(comp)
        all_addresses.append(a)

    for assessment in record.get('assessments', []):
        _collect(assessment.get('property_address', ''),
                 assessment.get('municipality', ''), 'gw_mpac')
    _collect((record.get('summary') or {}).get('address', ''), '', 'gw_summary')
    _collect((record.get('registry') or {}).get('gw_address', ''), '', 'gw_registry')

    normalized['addresses'] = all_addresses

    # Try MPAC address first (most structured), fall back to summary
    best_address = None
    for assessment in record.get('assessments', []):
        addr = parse_mpac_address(
            assessment.get('property_address', ''),
            assessment.get('municipality', ''),
        )
        if addr and addr.get('street'):
            best_address = addr
            break

    if not best_address:
        # Fall back to summary address
        summary_addr = record.get('summary', {}).get('address', '')
        if summary_addr:
            # Summary format: "121 CONCESSION ST E, TILLSONBURG, N4G4W4"
            parts = [p.strip() for p in summary_addr.split(',')]
            street = parts[0] if parts else ''
            city = parts[1] if len(parts) > 1 else ''
            postal = parts[2] if len(parts) > 2 else ''
            best_address = {
                'street': street,
                'city': city,
                'province': 'ON',
                'postal_code': postal if re.match(r'^[A-Z]\d[A-Z]', postal) else '',
                'display_street': to_title_case(street),
                'display_city': to_title_case(city) if city else '',
                'geocode_string': f'{to_title_case(street)}, {to_title_case(city)}, Ontario, Canada' if street else None,
            }

    if not best_address:
        issues.append('address_parse_failed')

    normalized['address'] = best_address

    # Field-contract Wave 1 (#2/#5): decompose summary-fallback addresses and
    # use the shared geocoder-string builder, so every GW address carries
    # components and an identically-assembled geocode_string (same as MPAC).
    if best_address is not None and not best_address.get('components'):
        _street = best_address.get('street', '')
        _comp = decompose(_street) if _street else {}
        if _comp:
            best_address['components'] = _comp
            best_address['display_street'] = _comp.get('display', best_address.get('display_street', ''))
        best_address['geocode_string'] = build_geocode_string(
            best_address.get('display_street', ''),
            best_address.get('display_city', ''),
            'ON',
            best_address.get('postal_code', ''),
        ) or best_address.get('geocode_string')


    # --- PIN/ARN formatting ---
    normalized['pin_api'] = format_pin(record.get('pin', ''))

    # --- Assessments normalization ---
    norm_assessments = []
    for a in record.get('assessments', []):
        norm_a = {
            'arn': a.get('arn', ''),
            'arn_api': format_arn(a.get('arn', '')),
            'zoning': a.get('zoning', ''),
            'assessed_value': parse_price(a.get('assessed_value', '')),
            'valuation_date': a.get('valuation_date', ''),
            'property_code': a.get('property_code', ''),
            'property_description': a.get('property_description', ''),
            'frontage_ft': parse_dimension(a.get('frontage', '')),
            'depth_ft': parse_dimension(a.get('depth', '')),
            'site_area': parse_site_area(a.get('site_area', '')),
            'acreage': None,
            'municipality': a.get('municipality', ''),
            'owner_names_mpac': a.get('owner_names_mpac', ''),
            'owner_mailing_address': a.get('owner_mailing_address', ''),
            'legal_description': a.get('legal_description', ''),
            'property_address': a.get('property_address', ''),
        }
        # Compute acreage
        if norm_a['site_area']:
            norm_a['acreage'] = norm_a['site_area'].get('acres')
        norm_assessments.append(norm_a)

    normalized['assessments'] = norm_assessments

    # --- Sales history normalization ---
    norm_sales = []
    for sale in record.get('sales_history', []):
        norm_sales.append({
            'date': parse_date(sale.get('sale_date', '')),
            'amount': parse_price(sale.get('sale_amount', '')),
            'type': sale.get('type', ''),
            'party_to': sale.get('party_to', '').rstrip(';').strip(),
            'notes': sale.get('notes', ''),
            'pins_transferred_together': [
                p for p in sale.get('pins_transferred_together', []) if p
            ],
        })
    normalized['sales_history'] = norm_sales

    # --- Owner mailing address ---
    # Where the current owner receives mail. This is the corporate/HQ address,
    # NOT the land — it gets its own role so it can never become a path to a
    # parcel, the same discipline RT's mailing addresses follow.
    owner_mail_raw = ''
    for a in norm_assessments:
        if a.get('owner_mailing_address'):
            owner_mail_raw = a['owner_mailing_address']
            break
    owner_mail = None
    if owner_mail_raw:
        owner_mail = parse_owner_mailing_address(owner_mail_raw)
    normalized['owner_mailing'] = owner_mail

    # --- Quality tracking ---
    if not normalized.get('pin'):
        issues.append('no_pin')
    if not norm_assessments:
        issues.append('no_arn')
    if not best_address:
        issues.append('no_address')
    if best_address and not best_address.get('postal_code'):
        issues.append('no_postal')

    normalized['issues'] = issues

    return normalized


# ================================================================
# Pipeline runner
# ================================================================

def run(dry_run=False):
    """Normalize all parsed GW records."""
    if not os.path.isdir(PARSED_DIR):
        print(f'ERROR: Parsed directory not found: {PARSED_DIR}')
        sys.exit(1)

    files = sorted(f for f in os.listdir(PARSED_DIR)
                   if f.endswith('.json') and not f.startswith('_'))

    print('Cleo Engine -- Normalize GeoWarehouse Records')
    print(f'Parsed records: {len(files):,}')
    print()

    if not files:
        print('Nothing to normalize.')
        return

    os.makedirs(NORMALIZED_DIR, exist_ok=True)

    stats = {'normalized': 0, 'issues': {}}

    for i, fname in enumerate(files):
        with open(os.path.join(PARSED_DIR, fname)) as f:
            record = json.load(f)

        normalized = normalize_record(record)

        for issue in normalized.get('issues', []):
            stats['issues'][issue] = stats['issues'].get(issue, 0) + 1

        if not dry_run:
            with open(os.path.join(NORMALIZED_DIR, fname), 'w') as f:
                json.dump(normalized, f, indent=2, ensure_ascii=False)

        stats['normalized'] += 1

    print(f'Normalized: {stats["normalized"]:,}')
    if stats['issues']:
        print(f'Issues:')
        for issue, count in sorted(stats['issues'].items(), key=lambda x: -x[1]):
            print(f'  {issue}: {count}')


def main():
    parser = argparse.ArgumentParser(description='Normalize GeoWarehouse parsed records')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    run(dry_run=args.dry_run)


if __name__ == '__main__':
    main()
