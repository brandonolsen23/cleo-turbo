"""
Description classifier — joins lines into a single string, and (approved
2026-08-04) parses STRUCTURED figures only:

- the HEADLINE (first non-empty line) grammar: use label, storeys, unit count
  ("46 tenants" / "22 beds" / "10 Lots"), total sf, "@ $" price, acreage.
- NAMED BLOCKS (RT79077 pattern): a name line followed by
  "<n> tenants, <sf> sf on <acres> acres" and optional "<pct>% leased".

Prose figures ("1,400 sf leased to a tattoo parlour") are deliberately NOT
parsed — ruled by Brandon; free text stays free text.

Reference: schema/engine_reference.md — DESCRIPTION SECTION
"""

import re

_STOREYS_RE = re.compile(r'([\d.]+)\s+storey', re.IGNORECASE)
_UNITS_RE = re.compile(
    r'(\d[\d,]*)\s+(tenants?|beds?|units?|rooms?|suites?|bdrms?|lots?)\b',
    re.IGNORECASE)
_SF_RE = re.compile(r'([\d,]+)\s*sf\b', re.IGNORECASE)
_AT_RAW_RE = re.compile(r'@\s*(\$[\d,][^\n;]*)')
_AT_VALUE_RE = re.compile(r'@\s*\$([\d,]+(?:\.\d+)?)\s*(?:$|[^\d,to])')
_ACRES_RE = re.compile(r'([\d.]+)\s*(?:ac\b|acres?\b)', re.IGNORECASE)
_LABEL_RE = re.compile(r'^(.{2,60}?)(?::|\s+-\s+)')

_NAMED_FIG_RE = re.compile(
    r'^(\d[\d,]*)\s+tenants?,\s*([\d,]+)\s*sf(?:\s+on\s+([\d.]+)\s+acres?)?\s*$',
    re.IGNORECASE)
_LEASED_RE = re.compile(r'^([\d.]+)%\s+leased\s*$', re.IGNORECASE)


def _num(s):
    return int(s.replace(',', '')) if s else None


def _parse_headline(line):
    """Parse the first-line grammar. Returns a dict or None if no figures."""
    fig = {'scope': 'headline', 'raw': line}
    m = _LABEL_RE.match(line)
    fig['label'] = m.group(1).strip() if m else None
    m = _STOREYS_RE.search(line)
    fig['storeys'] = float(m.group(1)) if m else None
    m = _UNITS_RE.search(line)
    if m:
        fig['unit_count'] = _num(m.group(1))
        fig['unit_type'] = m.group(2).lower().rstrip('s')
    else:
        fig['unit_count'] = fig['unit_type'] = None
    m = _SF_RE.search(line)
    fig['size_sf'] = _num(m.group(1)) if m else None
    m = _AT_RAW_RE.search(line)
    fig['price_at_raw'] = m.group(1).strip() if m else None
    m = _AT_VALUE_RE.search(line)
    fig['price_at'] = _num(m.group(1).split('.')[0]) if m else None
    m = _ACRES_RE.search(line)
    fig['acres'] = float(m.group(1)) if m else None
    has_figures = any(fig[k] is not None for k in
                      ('storeys', 'unit_count', 'size_sf', 'price_at_raw', 'acres'))
    return fig if has_figures else None


def parse_description_figures(description_lines):
    """Structured figures from the description block (headline + named blocks)."""
    figures = []
    lines = [ln.strip() for ln in (description_lines or [])]
    nonempty = [ln for ln in lines if ln]
    if not nonempty:
        return figures

    headline = _parse_headline(nonempty[0])
    if headline:
        figures.append(headline)

    prev_nonempty = None
    for i, ln in enumerate(lines):
        if not ln:
            continue
        m = _NAMED_FIG_RE.match(ln)
        if m and prev_nonempty and prev_nonempty != nonempty[0] \
                and not _NAMED_FIG_RE.match(prev_nonempty) \
                and not _LEASED_RE.match(prev_nonempty):
            block = {
                'scope': 'named',
                'name': prev_nonempty,
                'unit_count': _num(m.group(1)),
                'unit_type': 'tenant',
                'size_sf': _num(m.group(2)),
                'acres': float(m.group(3)) if m.group(3) else None,
                'leased_pct': None,
                'raw': ln,
            }
            # optional "% leased" on the next non-empty line
            for nxt in lines[i + 1:]:
                if not nxt:
                    break
                lm = _LEASED_RE.match(nxt)
                if lm:
                    block['leased_pct'] = float(lm.group(1))
                break
            figures.append(block)
        prev_nonempty = ln
    return figures


def classify_description(description_lines, more_info_url=''):
    """Classify description — join lines + parse structured figures.

    Args:
        description_lines: list of strings from structural extraction
        more_info_url: URL path to more info PDF if present

    Returns:
        dict with description text, more_info_url, and figures
    """
    return {
        'description': '\n'.join(description_lines) if description_lines else '',
        'more_info_url': more_info_url,
        'figures': parse_description_figures(description_lines),
    }
