"""
Address grouping — assigns every property address line a group and a role
(approved rules, 2026-08-04; evidence: docs/gate-a-rt-clean-plan.md Part 2).

The four rules, from the corpus shapes (126,626 records):
1. A name-line (type street_name_only) that PRECEDES address/legal lines opens
   a new group ("WINSTON CHURCHILL POWER CENTRE" + its addresses). 123 records
   are true multi-centre (2+ openers) — RT79077 the flagship.
2. A name-line that FOLLOWS address lines (with no addresses after it) is a
   LABEL for the current group ("185 The West Mall" + "Westmetro Corp Centre"
   + "Phase 3") — the dominant shape (4,596 records). Ruled by Brandon.
3. Legal-description / lot-continuation lines attach to the current group.
4. Consecutive name-lines merge into one multi-line name.

Output: each address dict gains group_index + group_role
(name | label | address | legal); the property gains address_groups summaries.
Purely additive at the clean stage — nothing downstream reads it yet
(P3 transaction_parcels persists it; P5 displays it).
"""

_LEGAL_TYPES = {'legal_description', 'lot_continuation'}
_ADDRESS_TYPES = {'street_address', 'rural_route', 'unknown'}


def group_addresses(addresses):
    """Stamp group_index/group_role on each address; return group summaries.

    Args:
        addresses: list of normalized address dicts (each carries 'type').

    Returns:
        list of group summary dicts:
        {group_index, name, address_count, legal_count}
    """
    groups = []
    cur = None

    def _open():
        nonlocal cur
        cur = {'group_index': len(groups), 'name_parts': [],
               'address_count': 0, 'legal_count': 0}
        groups.append(cur)

    n = len(addresses or [])
    for i, a in enumerate(addresses or []):
        t = a.get('type', 'unknown')

        if t == 'street_name_only':
            followed_by_content = any(
                b.get('type') != 'street_name_only' for b in addresses[i + 1:])
            if followed_by_content:
                # Rule 1 opener — new group unless the current group is still
                # nameable-and-empty (Rule 4: consecutive openers merge).
                if cur is None or cur['address_count'] or cur['legal_count']:
                    _open()
                cur['name_parts'].append(a.get('display', ''))
                a['group_role'] = 'name'
            else:
                # Rule 2 trailing label for the current group.
                if cur is None:
                    _open()
                cur['name_parts'].append(a.get('display', ''))
                a['group_role'] = 'label'
        else:
            if cur is None:
                _open()
            if t in _LEGAL_TYPES:
                cur['legal_count'] += 1
                a['group_role'] = 'legal'
            else:
                cur['address_count'] += 1
                a['group_role'] = 'address'
        a['group_index'] = cur['group_index']

    return [
        {'group_index': g['group_index'],
         'name': ' '.join(p for p in g['name_parts'] if p) or None,
         'address_count': g['address_count'],
         'legal_count': g['legal_count']}
        for g in groups
    ]
