"""
Spine — identity and link records.

The spine is a precondition for enrichment, not a product of it.

Source records assert. Links carry evidence. Identities dedupe. There is no
hub: the link table is a table of edges, not of things, which is what lets
addresses, PINs, ARNs and legal parts all relate without any one of them being
the backbone.

See docs/spine-phase-a.md.
"""

from .keys import (
    address_key,
    address_key_for,
    is_mintable_address,
    legal_key,
    normalize_city,
    parcel_key,
    pin_key,
    split_scope,
    SCOPE_SEP,
)

__all__ = [
    "address_key",
    "address_key_for",
    "is_mintable_address",
    "legal_key",
    "normalize_city",
    "parcel_key",
    "pin_key",
    "split_scope",
    "SCOPE_SEP",
]
