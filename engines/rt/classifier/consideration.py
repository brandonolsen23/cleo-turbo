"""
Consideration classifier — parses cash, debt, chattels, other, and chargee blocks.

Chargee names (approved 2026-08-04): each charge carries a `chargees` LIST —
one entry per lender entity (joint chargees are common: corp + person VTBs,
MCAP + Terra Firma co-lends). Wrapped long names (Crown, "in its capacity as
General Partner of...") are rejoined using the same continuation rules
ratified for party lines (R1/R2/R3). The legacy `chargee` string field is
kept as "\n".join(chargees) until the Part 4 disposition migration.

Reference: schema/engine_reference.md — CONSIDERATION SECTION
"""

import re

from classifier.parties import (
    CONTINUATION_ENDINGS,
    CONTINUATION_STARTS,
    COMPLETE_NAME_SUFFIX,
    LOWERCASE_CONTINUATION,
)


def _parse_dollar(text):
    """Parse a dollar amount string → integer. Returns None if unparseable."""
    if not text:
        return None
    digits = re.sub(r'[^\d]', '', text)
    if digits:
        return int(digits)
    return None


def classify_consideration(consideration_lines):
    """Classify consideration lines into structured fields.

    Args:
        consideration_lines: list of strings from structural extraction

    Returns:
        dict with cash, debt, chattels, other, charges array
    """
    result = {
        'cash': None,
        'debt': None,
        'chattels': None,
        'other': None,
        'charges': [],
    }

    if not consideration_lines:
        return result

    # First pass: extract cash/debt from the first line
    first_line = consideration_lines[0] if consideration_lines else ''

    cash_match = re.search(r'cash:\s*\$?([\d,]+)', first_line)
    if cash_match:
        result['cash'] = _parse_dollar(cash_match.group(1))

    debt_match = re.search(r'debt:\s*\$?([\d,]+)', first_line)
    if debt_match:
        result['debt'] = _parse_dollar(debt_match.group(1))

    # Check for chattels and other on subsequent lines
    for line in consideration_lines[1:]:
        line = line.strip()
        chattels_match = re.match(r'chattels:\s*\$?([\d,]+)', line)
        if chattels_match:
            result['chattels'] = _parse_dollar(chattels_match.group(1))
            continue

        other_match = re.match(r'other:\s*\$?([\d,]+)', line)
        if other_match:
            result['other'] = _parse_dollar(other_match.group(1))
            continue

    # Second pass: extract chargee blocks
    # Chargee blocks are separated by empty lines
    # Each block starts with "chargee:" or "Named Individual(s)"
    current_charge = None

    def _finalize(charge):
        charge['chargee'] = '\n'.join(charge['chargees'])
        return charge

    def _new_charge(name):
        return {
            'chargee': name,          # legacy string, rebuilt at finalize
            'chargees': [name],       # one entry per lender entity
            'principal': None,
            'rate': '',
            'registered': '',
            'due': '',
        }

    def _absorb_name_line(charge, line):
        """A name line inside a chargee block: continuation of the previous
        lender's wrapped name, or an additional joint chargee. Same ratified
        rules as party lines (R1/R2/R3)."""
        prev = charge['chargees'][-1]
        if line.startswith('& '):
            if COMPLETE_NAME_SUFFIX.search(prev.rstrip('.,')):
                charge['chargees'].append(line[2:].strip())
            else:
                charge['chargees'][-1] = prev + ' ' + line
            return
        if (CONTINUATION_ENDINGS.search(prev)
                or CONTINUATION_STARTS.match(line)
                or line.startswith('(')
                or LOWERCASE_CONTINUATION.match(line)):
            charge['chargees'][-1] = prev + ' ' + line
        else:
            charge['chargees'].append(line)

    for line in consideration_lines:
        line = line.strip()

        # Empty line = end of current charge block
        if not line:
            if current_charge:
                result['charges'].append(_finalize(current_charge))
                current_charge = None
            continue

        # Skip the cash/debt/chattels/other lines
        if re.match(r'^(cash:|chattels:|other:)', line):
            continue

        # Start of a new chargee block
        chargee_match = re.match(r'^chargee:\s*(.*)', line)
        if chargee_match:
            if current_charge:
                result['charges'].append(_finalize(current_charge))
            current_charge = _new_charge(chargee_match.group(1).strip())
            continue

        # "Named Individual(s)" as chargee (no "chargee:" prefix)
        if line == 'Named Individual(s)' and current_charge is None:
            current_charge = _new_charge('Named Individual(s)')
            continue

        # Lines within a chargee block
        if current_charge:
            # Additional chargee name line (multi-name chargees)
            if not line.startswith('principal:') and not line.startswith('registered:'):
                # Wrapped-name continuation or additional joint chargee
                if not current_charge.get('principal'):
                    _absorb_name_line(current_charge, line)
                    continue

            # Principal + rate
            principal_match = re.search(r'principal:\s*\$?([\d,]+)', line)
            if principal_match:
                current_charge['principal'] = _parse_dollar(principal_match.group(1))

            rate_match = re.search(r'rate:\s*(.*?)(?:\s*$)', line)
            if rate_match:
                current_charge['rate'] = rate_match.group(1).strip()

            # Registered + due
            reg_match = re.search(r'registered:\s*(\d{2}/\d{2}/\d{4})', line)
            if reg_match:
                current_charge['registered'] = reg_match.group(1)

            due_match = re.search(r'due:\s*(.*?)(?:\s*$)', line)
            if due_match:
                current_charge['due'] = due_match.group(1).strip()

    # Don't forget the last charge block
    if current_charge:
        result['charges'].append(_finalize(current_charge))

    return result
