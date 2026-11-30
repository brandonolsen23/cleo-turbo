"""
Reader — loads Clean Records from clean-data/rt/.
"""

import json
import os


CLEAN_DATA_RT = os.path.join(os.path.dirname(__file__), '..', '..', 'clean-data', 'rt')
CLEAN_DATA_RT = os.path.abspath(CLEAN_DATA_RT)

CLEAN_DATA_PARCELS = os.path.join(os.path.dirname(__file__), '..', '..', 'clean-data', 'parcels')
CLEAN_DATA_PARCELS = os.path.abspath(CLEAN_DATA_PARCELS)

CLEAN_DATA_OSM = os.path.join(os.path.dirname(__file__), '..', '..', 'clean-data', 'osm')
CLEAN_DATA_OSM = os.path.abspath(CLEAN_DATA_OSM)

CLEAN_DATA_GW = os.path.join(os.path.dirname(__file__), '..', '..', 'clean-data', 'gw')
# Determination sidecar for GW — parcel resolution, kept out of clean records.
CLEAN_DATA_GW_LINKS = os.path.join(
    os.path.dirname(__file__), '..', '..', 'clean-data', 'gw-parcel-links')
CLEAN_DATA_GW = os.path.abspath(CLEAN_DATA_GW)


def iter_clean_records(data_dir=None):
    """Yield (source_id, record_dict) for each Clean Record."""
    data_dir = data_dir or CLEAN_DATA_RT
    files = sorted(f for f in os.listdir(data_dir) if f.endswith('.json'))
    for fname in files:
        with open(os.path.join(data_dir, fname)) as f:
            record = json.load(f)
        yield record.get('source_id', fname.replace('.json', '')), record


def count_clean_records(data_dir=None):
    """Count Clean Records without loading them."""
    data_dir = data_dir or CLEAN_DATA_RT
    return len([f for f in os.listdir(data_dir) if f.endswith('.json')])


def iter_osm_records(data_dir=None):
    """Yield (poi_id, record_dict) for each OSM POI file."""
    data_dir = data_dir or CLEAN_DATA_OSM
    if not os.path.isdir(data_dir):
        return
    files = sorted(
        f for f in os.listdir(data_dir)
        if f.endswith('.json') and not f.startswith('_')
    )
    for fname in files:
        with open(os.path.join(data_dir, fname)) as f:
            record = json.load(f)
        yield record.get('id', fname.replace('.json', '')), record


def count_osm_records(data_dir=None):
    """Count OSM POI records without loading them."""
    data_dir = data_dir or CLEAN_DATA_OSM
    if not os.path.isdir(data_dir):
        return 0
    return len([
        f for f in os.listdir(data_dir)
        if f.endswith('.json') and not f.startswith('_')
    ])


def iter_gw_records(data_dir=None):
    """Yield (gw_id, record_dict) for each GW clean record.

    Parcel resolution is a determination, so as of 2026-08-06 it lives in
    clean-data/gw-parcel-links/ rather than inside the clean record — same
    split RT has always had. It is merged back onto `record['parcel']` here so
    every existing consumer (writer.py in particular) is unaffected.
    """
    data_dir = data_dir or CLEAN_DATA_GW
    if not os.path.isdir(data_dir):
        return
    files = sorted(
        f for f in os.listdir(data_dir)
        if f.endswith('.json') and not f.startswith('_')
    )
    for fname in files:
        with open(os.path.join(data_dir, fname)) as f:
            record = json.load(f)

        # Since Aug 7 2026 the GW lane writes [record, parcel_link] pairs
        # instead of a bare record. Unpack them so the rebuild doesn't crash
        # on Pass 5 (Aug-Nov 2026 outage).
        if isinstance(record, list):
            rec = next((x for x in record if isinstance(x, dict) and 'assessments' in x), None)
            link = next((x for x in record if isinstance(x, dict) and 'resolved_arn' in x), None)
            if rec is None:
                print(f'  WARN: skipping unrecognised GW record shape in {fname}')
                continue
            if link is not None and 'parcel' not in rec:
                rec['parcel'] = {
                    'resolved_arn': link.get('resolved_arn'),
                    'method': link.get('method', ''),
                    'parcel_file': link.get('parcel_file'),
                }
            record = rec

        if 'parcel' not in record:
            det_path = os.path.join(CLEAN_DATA_GW_LINKS, fname)
            if os.path.isfile(det_path):
                try:
                    with open(det_path) as f:
                        det = json.load(f)
                    record['parcel'] = {
                        'resolved_arn': det.get('resolved_arn'),
                        'method': det.get('method', ''),
                        'parcel_file': det.get('parcel_file'),
                    }
                except (json.JSONDecodeError, OSError):
                    record['parcel'] = {}
            else:
                record['parcel'] = {}

        yield record.get('source_id', fname.replace('.json', '')), record


def count_gw_records(data_dir=None):
    """Count GW clean records without loading them."""
    data_dir = data_dir or CLEAN_DATA_GW
    if not os.path.isdir(data_dir):
        return 0
    return len([
        f for f in os.listdir(data_dir)
        if f.endswith('.json') and not f.startswith('_')
    ])


def read_parcel(arn):
    """Read a parcel polygon from the parcel cache. Returns dict or None."""
    path = os.path.join(CLEAN_DATA_PARCELS, f'{arn}.json')
    if not os.path.isfile(path):
        return None
    with open(path) as f:
        return json.load(f)
