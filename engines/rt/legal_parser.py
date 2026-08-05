"""
Legal description parser — turns RT legal-description text into structured,
matchable identifiers.

RT gives legal descriptions as free text, one fragment per line, e.g.:

    Plan 43R-23352
    Parts 1-3, 18-24, 30, 31 & 40
    Plan 43R-29505, Part 4
    Plan 43M-674
    Blocks 1, 2, 6, 28, 32, 36,

The Ontario land registry identifies a parcel by plan + part/lot/block, so a
tuple like ("43R-23352", part 18) is close to a unique parcel identifier. That
makes legal descriptions a third join path alongside ARN and PIN — and the only
one available when both are missing. RT79077 has no ARN and one PIN, but nine
plans and ~43 parts.

Grammar handled
---------------
    Plan 62R-773, Part 1                 plan + part, same line
    Plan 43R-5540, Parts 13-15           ranges
    Plan 43R-23352 / Parts 1-3, 18-24    plan on one line, parts on the next
    Plan 805, Lot 12                     registered plan + lot
    Plan 39M-875 / Lots 1-17, 58-73      subdivision plan + lots
    Plan 65M-2493, Block 164             blocks
    Conc 1, Part Lot 101                 concession + lot (township style)
    Conc 7 - EHS, Part Lot 8             concession with directional suffix
    Condo Plan 667 / Level 11, Units 3 & 13    condominium
    As in Inst No RO-492820              instrument reference

Exceptions
----------
"Except:", "Save and except:" and "Together with:" switch the parse mode. Parts
listed after an Except marker are NOT part of the conveyance:

    Plan 51R-31240, Parts 4, 6, 9 & 10
    Except:
    Plan 51R-32148, Part 2          <- excluded

Excluded entries are still returned (never silently dropped) but carry
is_exception=True and are omitted from `keys`. Treating them as included would
produce match keys for land that did not transfer.

Pure functions, no I/O.
"""

import re


# ---------------------------------------------------------------- patterns

# Plan designators: 43R-23352, 62R-773, 39M-875, 2M-1854, M-67, M-48A, 805, 3922
_PLAN_BODY = r'(?:\d{1,3}[A-Z]{1,2}-\s?\d{1,6}[A-Z]?)|(?:[A-Z]{1,2}-\s?\d{1,6}[A-Z]?)|(?:\d{1,6})'
_PLAN = re.compile(r'\bPLANS?\s+(' + _PLAN_BODY + r')\b', re.I)
# "Plans D-10 & D-33" — additional plans sharing the same parts/lots
_PLAN_EXTRA = re.compile(
    r'\bPLANS\s+(?:' + _PLAN_BODY + r')\s*(?:,|&|\bAND\b)\s*(' + _PLAN_BODY + r')\b', re.I)
_CONDO_PLAN = re.compile(r'\bCONDO(?:MINIUM)?\s+PLAN\s+(\d{1,6})\b', re.I)

# "Part Lot 7" / "Part Lots 9-11" must be tested before bare "Parts 4, 6"
_PART_LOT = re.compile(r'\bPART\s+LOTS?\s+([\d,\s&\-]+?)(?=[,;]?\s*(?:[NSEW]\s|AS\s+IN|PLAN|CONC|$))', re.I)
_PART = re.compile(r'\bPARTS?\s+([\d,\s&\-]+)', re.I)
_LOT = re.compile(r'\bLOTS?\s+([\d,\s&\-]+)', re.I)
_BLOCK = re.compile(r'\bBLOCKS?\s+([\dA-Z,\s&\-]+?)(?=[,;]?\s*(?:AS\s+IN|PLAN|CONC|$))', re.I)
_CONC = re.compile(r'\bCONC(?:ESSION)?\s*\.?\s*([\dA-Z]+(?:\s*-\s*[A-Z]{1,4})?)', re.I)
_LEVEL = re.compile(r'\bLEVELS?\s+([\dA-Z]+)', re.I)
_UNIT = re.compile(r'\bUNITS?\s+([\d,\s&\-]+)', re.I)
_INST = re.compile(r'\bINST(?:RUMENT)?\s+NO\.?\s*([A-Z0-9\-]+)', re.I)

_EXCEPT = re.compile(r'^\s*(?:SAVE\s+AND\s+)?EXCEPT(?:ING)?\b', re.I)
_TOGETHER = re.compile(r'^\s*TOGETHER\s+WITH\b', re.I)

_MAX_RANGE = 400  # guard against "Lots 1-99999" typos


def _norm_plan(raw):
    """43r- 23352 -> 43R-23352"""
    return re.sub(r'\s+', '', (raw or '')).upper()


def plan_type(plan):
    """Classify a normalized plan number."""
    if not plan:
        return None
    if re.fullmatch(r'\d{1,3}R-\d{1,6}', plan):
        return 'reference'      # 43R- : reference (survey) plan
    if re.fullmatch(r'(?:\d{1,3})?M-\d{1,6}', plan):
        return 'subdivision'    # 39M- / M-67
    if re.fullmatch(r'\d{1,6}', plan):
        return 'registered'     # older registered plan
    return 'other'


def expand_numbers(text):
    """'1-3, 18-24, 30, 31 & 40' -> [1,2,3,18,...,24,30,31,40]

    Ranges are expanded so downstream joins are plain equality. The raw source
    line is preserved separately for provenance.
    """
    out = []
    seen = set()
    for tok in re.split(r'[,&]| AND ', text or '', flags=re.I):
        tok = tok.strip().rstrip('.')
        if not tok:
            continue
        m = re.fullmatch(r'(\d+)\s*-\s*(\d+)', tok)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a <= b and (b - a) < _MAX_RANGE:
                for n in range(a, b + 1):
                    if n not in seen:
                        seen.add(n)
                        out.append(n)
            continue
        m = re.fullmatch(r'(\d+)', tok)
        if m:
            n = int(m.group(1))
            if n not in seen:
                seen.add(n)
                out.append(n)
    return out


def _blank_entry(**kw):
    e = {
        'plan': None,
        'plan_type': None,
        'concession': None,
        'parts': [],
        'lots': [],
        'blocks': [],
        'level': None,
        'units': [],
        'part_lot': False,
        'is_condo': False,
        'is_exception': False,
        'instruments': [],
        'raw_lines': [],
    }
    e.update(kw)
    return e


def _has_content(e):
    return bool(e['parts'] or e['lots'] or e['blocks'] or e['units']
                or e['plan'] or e['concession'])


def parse_legal_description(text):
    """Parse a legal description into structured identifiers.

    Args:
        text: the raw legal description. Newline-separated fragments, or a
              list of lines.

    Returns:
        {
          'identifiers': [ {plan, plan_type, parts, lots, blocks, ...}, ... ],
          'keys':        ['43R-23352:PT1', ...],   # excludes exceptions
          'instruments': ['RO-492820', ...],
          'status':      'parsed' | 'partial' | 'unparsed',
          'part_count':  int,
        }
    """
    if isinstance(text, (list, tuple)):
        lines = [str(x) for x in text]
    else:
        lines = (text or '').split('\n')

    entries = []
    instruments = []
    cur = None
    siblings = []          # "Plans D-10 & D-33" — share this line's parts/lots
    mode_exception = False
    saw_text = False

    def flush():
        nonlocal cur, siblings
        if cur is not None and _has_content(cur):
            entries.append(cur)
        for s in siblings:
            if _has_content(s):
                entries.append(s)
        cur = None
        siblings = []

    def targets():
        """Every entry that should receive this line's numbers."""
        return [cur] + siblings if cur is not None else []

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        saw_text = True

        # Mode switches -------------------------------------------------
        if _EXCEPT.match(line):
            flush()
            mode_exception = True
            # "Except: Plan 51R-32148, Part 2" may continue on the same line
            line = _EXCEPT.sub('', line).lstrip(': ').strip()
            if not line:
                continue
        elif _TOGETHER.match(line):
            flush()
            mode_exception = False
            line = _TOGETHER.sub('', line).lstrip(': ').strip()
            if not line:
                continue

        # Instrument references ----------------------------------------
        insts = _INST.findall(line)
        if insts:
            instruments.extend(i.upper() for i in insts)
            if cur is not None:
                cur['instruments'].extend(i.upper() for i in insts)
            if re.fullmatch(r'(?i)\s*(?:as\s+in\s+)?inst(?:rument)?\s+no\.?\s*[A-Z0-9\-]+\s*',
                            line):
                if cur is not None:
                    cur['raw_lines'].append(raw_line)
                continue

        condo_m = _CONDO_PLAN.search(line)
        plan_m = None if condo_m else _PLAN.search(line)

        # A new plan on this line opens a new entry.
        if condo_m or plan_m:
            flush()
            if condo_m:
                cur = _blank_entry(
                    plan=_norm_plan(condo_m.group(1)),
                    plan_type='condominium',
                    is_condo=True,
                    is_exception=mode_exception,
                )
            else:
                p = _norm_plan(plan_m.group(1))
                cur = _blank_entry(plan=p, plan_type=plan_type(p),
                                   is_exception=mode_exception)
                # "Plans D-10 & D-33, Part Lots 24 & 25" — the lots belong to both
                for extra in _PLAN_EXTRA.findall(line):
                    ep = _norm_plan(extra)
                    if ep and ep != p:
                        siblings.append(_blank_entry(
                            plan=ep, plan_type=plan_type(ep),
                            is_exception=mode_exception))

        # Concession opens an entry when no plan is in play.
        conc_m = _CONC.search(line)
        if conc_m and cur is None:
            cur = _blank_entry(
                concession=re.sub(r'\s*-\s*', '-', conc_m.group(1).strip()).upper(),
                is_exception=mode_exception,
            )
        elif conc_m and cur is not None and cur['concession'] is None and not cur['plan']:
            cur['concession'] = re.sub(r'\s*-\s*', '-', conc_m.group(1).strip()).upper()

        if cur is None:
            cur = _blank_entry(is_exception=mode_exception)

        cur['raw_lines'].append(raw_line)

        # Condo level/unit ---------------------------------------------
        lvl = _LEVEL.search(line)
        if lvl:
            level = lvl.group(1).upper()
            units = expand_numbers(''.join(_UNIT.findall(line)))
            if cur['level'] is not None and cur['units']:
                # A second "Level x, Units..." line: split into its own entry.
                parent = cur
                flush()
                cur = _blank_entry(
                    plan=parent['plan'], plan_type=parent['plan_type'],
                    is_condo=parent['is_condo'], is_exception=parent['is_exception'],
                    raw_lines=[raw_line],
                )
            cur['level'] = level
            cur['units'].extend(u for u in units if u not in cur['units'])
            continue

        def add(field, nums):
            for e in targets():
                for n in nums:
                    if n not in e[field]:
                        e[field].append(n)

        # Part Lot / Lot ------------------------------------------------
        pl = _PART_LOT.search(line)
        if pl:
            for e in targets():
                e['part_lot'] = True
            add('lots', expand_numbers(pl.group(1)))
        else:
            # Bare "Parts 4, 6, 9 & 10"
            for chunk in _PART.findall(line):
                add('parts', expand_numbers(chunk))
            # Bare "Lots 22 & 23"
            lot_line = _PART.sub(' ', line)
            for chunk in _LOT.findall(lot_line):
                add('lots', expand_numbers(chunk))

        # Blocks --------------------------------------------------------
        for chunk in _BLOCK.findall(line):
            add('blocks', expand_numbers(chunk))

    flush()

    keys = build_keys(entries)
    part_count = sum(len(e['parts']) + len(e['lots']) + len(e['blocks']) + len(e['units'])
                     for e in entries if not e['is_exception'])

    if not saw_text:
        status = 'unparsed'
    elif not entries:
        status = 'unparsed'
    elif keys:
        status = 'parsed'
    else:
        status = 'partial'

    return {
        'identifiers': entries,
        'keys': keys,
        'instruments': sorted(set(instruments)),
        'status': status,
        'part_count': part_count,
    }


def build_keys(entries):
    """Flat match keys, one per identifiable parcel unit.

    Excludes entries flagged is_exception — that land did not transfer.
    Entries with a plan but no part/lot/block still yield a plan-level key so a
    bare "Plan 43M-674" is not lost.
    """
    keys = []
    seen = set()

    def add(k):
        if k and k not in seen:
            seen.add(k)
            keys.append(k)

    for e in entries:
        if e['is_exception']:
            continue
        base = e['plan'] or (f"CONC{e['concession']}" if e['concession'] else None)
        if not base:
            continue
        if e['concession'] and e['plan']:
            base = e['plan']
        for n in e['parts']:
            add(f'{base}:PT{n}')
        for n in e['lots']:
            add(f'{base}:LOT{n}')
        for n in e['blocks']:
            add(f'{base}:BLK{n}')
        for n in e['units']:
            add(f'{base}:L{e["level"]}U{n}' if e['level'] else f'{base}:U{n}')
        if not (e['parts'] or e['lots'] or e['blocks'] or e['units']):
            # A bare plan number is globally unique in Ontario, so it stands
            # alone as an identity. A bare concession is NOT — "Conc 1" exists
            # in every township in the province and would join hundreds of
            # unrelated records. Emit it only when qualified by a lot.
            if e['plan']:
                add(base)
    return keys
