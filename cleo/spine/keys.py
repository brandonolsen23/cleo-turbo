"""
Identity keys for the spine.

Every identity in the spine — address, PIN, parcel, legal part — is filed under
a key. The key is how two records are recognised as talking about the same
thing. Get the format wrong and everything filed under it has to be refiled, so
this module is deliberately small, pure, and heavily tested.

Design rules
------------
1. **Scope is baked into the key, never stored beside it.** A key that is only
   safe when the caller remembers a WHERE clause will eventually be joined
   without it. `MISSISSAUGA|2825 eglinton avenue west` cannot be misused;
   `2825 eglinton avenue west` + a city column can.

2. **Globally unique identifiers are not scoped.** A 20-digit ARN, a 9-digit
   PIN and an Ontario plan number (43R-23352) are unique province-wide. Adding
   a city to those would only fragment them.

3. **Junk does not mint an identity.** A line that normalises to "1" or
   "various suites" is not an address. It still gets recorded as a link against
   its transaction — the raw text is never lost — but it must not become a
   folder that unrelated records get filed into.

Measured basis (2026-08-05, 113,090 address folders, resolved ARN as ground
truth for "same land"):

    address only (today)          2,757 folders mixed 2+ parcels, worst 194
    city + address                2,453                            worst  26
    city + address, junk rejected 1,857                            worst  24

The residual 1,857 is mostly correct — one address genuinely covering several
parcels, which is the normal case for a power centre.
"""

import re

SCOPE_SEP = "|"

# Address lines that never describe a street location.
_NON_ADDRESS_TYPES = {"legal_description", "lot_continuation"}

# Geographically-scoped designators. Concession and township-lot numbering
# both restart in every township, so neither is province-unique the way a plan
# number is. Both are the weak evidence class.
_CONCESSION_PREFIX = "CONC"
_SCOPED_PREFIXES = ("CONC", "TWP", "RANGE")


# ----------------------------------------------------------------- city

def normalize_city(city):
    """Uppercase, strip punctuation noise, collapse whitespace.

    RT city values include artefacts like ': Dundas County'. Without cleaning,
    'Mississauga' and ' mississauga ' would scope to different keys.

    Returns '' when there is nothing usable.
    """
    if not city:
        return ""
    c = str(city).upper()
    c = re.sub(r"^[\s:;,\-]+", "", c)
    c = re.sub(r"[\s:;,\-]+$", "", c)
    c = re.sub(r"\s+", " ", c)
    return c.strip()


# -------------------------------------------------------------- address

def is_mintable_address(address):
    """Should this address line create an identity of its own?

    Args:
        address: a clean-record address dict (type, components, search_keys).

    Two rejections, both measured:
      - legal_description / lot_continuation lines. They already become
        identity_legal entries; as addresses they produce folders like
        'part lot 12' spanning 144 records across four counties.
      - lines with no alphabetic street name. 'various suites' held 116
        parcels across 45 cities; '1' held 194 across 38.
    """
    if not address:
        return False
    if address.get("type") in _NON_ADDRESS_TYPES:
        return False
    name = ((address.get("components") or {}).get("street_name") or "").strip()
    if not name:
        return False
    if not re.search(r"[A-Za-z]", name):
        return False
    if not (address.get("search_keys") or []):
        return False
    return True


def address_key(city, normalized):
    """'Mississauga', '2825 eglinton avenue west'
        -> 'MISSISSAUGA|2825 eglinton avenue west'

    Returns None when the address cannot be safely keyed. A missing city is a
    hard stop: without it the key silently merges every town in Ontario that
    has a Main Street.
    """
    c = normalize_city(city)
    n = re.sub(r"\s+", " ", (normalized or "").strip().lower())
    if not c or not n:
        return None
    return f"{c}{SCOPE_SEP}{n}"


def address_key_for(address, city):
    """Convenience: clean-record address dict -> key, or None if not mintable."""
    if not is_mintable_address(address):
        return None
    return address_key(city, (address.get("search_keys") or [None])[0])


# ------------------------------------------------------------------ pin

def _identifier_digits(value):
    """Digits from a PIN/ARN that may be a bare string or the unified
    identifier object {original, display, api_format, multiple, has_more}.

    Both shapes exist in clean-data — RT and GW carry the object, some older
    fields carry the string. Stringifying the object and digit-stripping it
    silently concatenates original + display + api_format, which produced 827
    sixty-digit "ARNs" and 1,000 links pointing at parcels that do not exist.
    A key builder that accepts anything and returns something is worse than
    one that returns None, so unwrap explicitly.
    """
    if not value:
        return None
    if isinstance(value, dict):
        value = value.get("api_format") or value.get("display") \
            or value.get("original")
        if isinstance(value, (list, tuple)):
            # normalize_pin returns a list when the source stated several
            value = value[0] if value else None
        if not value:
            return None
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
        if not value:
            return None
    digits = re.sub(r"\D", "", str(value))
    return digits or None


def pin_key(pin):
    """9-digit PIN, dashes stripped. Province-unique, so never scoped."""
    return _identifier_digits(pin)


# --------------------------------------------------------------- parcel

def parcel_key(arn):
    """20-digit ARN, spaces stripped. Province-unique, so never scoped.

    Returns None for anything that is not 20 digits. An ARN is a fixed-width
    identifier, so a 60-digit result is not a long ARN — it is a parsing
    accident, and minting it creates a parcel nothing can ever join to.
    """
    digits = _identifier_digits(arn)
    if not digits or len(digits) != 20:
        return None
    return digits


# ---------------------------------------------------------------- legal

def legal_key(raw_key, city=None):
    """Scope a legal key from legal_parser and classify its evidence strength.

    Returns (key, key_class) or (None, None).

    Plan keys ('43R-23352:PT18') are province-unique and pass through
    untouched. Concession keys ('CONC1:LOT101') are township-scoped —
    concession numbering restarts in every township, so unscoped CONC1:LOT3
    joined 214 unrelated records — and get the city baked in.

    key_class drives link confidence: plan keys are survey-precise, concession
    keys are a rough historical grid and must never establish parcel
    membership on their own.
    """
    if not raw_key:
        return None, None
    k = str(raw_key).strip().upper()
    if not k:
        return None, None

    # cleo.legal already scopes concession keys ("YARMOUTH|CONC4:LOT22").
    # Re-scoping would double the prefix, and classifying by the leading token
    # would call it a plan. Trust the existing scope and classify on the body.
    if SCOPE_SEP in k:
        _scope, body = k.split(SCOPE_SEP, 1)
        scoped = body.startswith(_SCOPED_PREFIXES)
        return k, ("concession" if scoped else "plan")

    if k.startswith(_SCOPED_PREFIXES):
        c = normalize_city(city)
        if not c:
            # An unscoped concession key is worse than no key at all.
            return None, None
        return f"{c}{SCOPE_SEP}{k}", "concession"

    return k, "plan"


# ------------------------------------------------------------- inspection

def split_scope(key):
    """'MISSISSAUGA|CONC1:LOT101' -> ('MISSISSAUGA', 'CONC1:LOT101')

    Unscoped keys return (None, key).
    """
    if not key:
        return None, None
    if SCOPE_SEP in key:
        scope, rest = key.split(SCOPE_SEP, 1)
        return scope, rest
    return None, key
