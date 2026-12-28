"""Requester type normalisation mapping for FOI disclosure records."""
import re
import unicodedata
from typing import Optional

from lib.value_kinds import strip_value_punctuation

CANONICAL_REQUESTER_TYPES: list[str] = [
    'Journalist',
    'Other',
    'Member of the Public',
    'Non-Personal',
    'Client',
    'Business/Interest Group',
    'Elected-Oireachtas',
    'Elected-Councillor',
    'Elected-Unknown',
    'Media',
    'Individual',
    'Personal',
    'Staff',
    'Public',
    'Solicitor',
    'Appellant',
]

# Maps value.strip().lower() → canonical string.
_LOOKUP: dict[str, str] = {
    # Journalist
    'journalist': 'Journalist',
    'journalists': 'Journalist',
    # Other
    'other': 'Other',
    'others': 'Other',
    'applicant': 'Other',
    # Appellant — a person appealing a licensing decision (e.g. ALAB)
    'appellant': 'Appellant',
    # Member of the Public
    'member of the public': 'Member of the Public',
    'member of public': 'Member of the Public',
    'a member of the public': 'Member of the Public',
    'mop': 'Member of the Public',
    # Non-Personal
    'non-personal': 'Non-Personal',
    'non personal': 'Non-Personal',
    'non pers': 'Non-Personal',
    'non- personal': 'Non-Personal',
    'non -personal': 'Non-Personal',
    'individual (non-personal)': 'Non-Personal',
    'individual (non- personal)': 'Non-Personal',
    # Client
    'client': 'Client',
    'clients': 'Client',
    # Business/Interest Group
    'business/interest group': 'Business/Interest Group',
    'business / interest group': 'Business/Interest Group',
    'business/ interest group': 'Business/Interest Group',
    'business/interest groups': 'Business/Interest Group',
    'business / interest groups': 'Business/Interest Group',
    'business interest group': 'Business/Interest Group',
    'business interest groups': 'Business/Interest Group',
    'business interest': 'Business/Interest Group',
    'business/interest': 'Business/Interest Group',
    'business/inte rest group': 'Business/Interest Group',  # OCR word-wrap artefact
    'interest groups': 'Business/Interest Group',
    'commercial': 'Business/Interest Group',
    'organisation': 'Business/Interest Group',
    'business group': 'Business/Interest Group',
    'business': 'Business/Interest Group',
    'association': 'Business/Interest Group',
    'residents association': 'Business/Interest Group',
    'housing association': 'Business/Interest Group',
    'campaign organisation': 'Business/Interest Group',
    'campaign organization': 'Business/Interest Group',
    'app.housing body': 'Business/Interest Group',
    'member of business/interest group': 'Business/Interest Group',
    'industry': 'Business/Interest Group',
    'business / industry': 'Business/Interest Group',
    'group': 'Business/Interest Group',
    'groups': 'Business/Interest Group',
    'interested group': 'Business/Interest Group',
    'interest group': 'Business/Interest Group',
    'business/ interest groups': 'Business/Interest Group',
    'business/ interest': 'Business/Interest Group',
    'group business/interest': 'Business/Interest Group',
    'company': 'Business/Interest Group',
    'ngo': 'Business/Interest Group',
    'charitable organisation': 'Business/Interest Group',
    'business/in terest group': 'Business/Interest Group',  # OCR word-wrap artefact
    # Elected-Oireachtas — national parliament elected members
    'oireachtas': 'Elected-Oireachtas',
    'oireachtas/public representatives': 'Elected-Oireachtas',
    'oireachtas/public representative': 'Elected-Oireachtas',
    'oireachtas / public representative': 'Elected-Oireachtas',
    'oireachtas / public representatives': 'Elected-Oireachtas',
    'oireachtas / public reps': 'Elected-Oireachtas',
    'oireachtas/ public reps': 'Elected-Oireachtas',
    'oireachtas/public reps': 'Elected-Oireachtas',
    'oireachtas member/ councillor': 'Elected-Oireachtas',
    'oireachtas member/councillor': 'Elected-Oireachtas',
    'oireachtas/elected representative': 'Elected-Oireachtas',
    'oireachtas/elected representatives': 'Elected-Oireachtas',
    'oireachtas member': 'Elected-Oireachtas',
    'member of oireachtas': 'Elected-Oireachtas',
    'member of the oireachtas': 'Elected-Oireachtas',
    'member of the oireachtas/elected representative': 'Elected-Oireachtas',
    'oireactas / public reps': 'Elected-Oireachtas',  # typo (missing 'h')
    'oireachtas members': 'Elected-Oireachtas',
    'oireactas': 'Elected-Oireachtas',          # standalone typo (missing 'h')
    'oireachtas/public': 'Elected-Oireachtas',
    'td / senator': 'Elected-Oireachtas',
    'public rep': 'Elected-Oireachtas',
    # Elected-Councillor — local authority elected members
    'councillor': 'Elected-Councillor',
    'member of local authority': 'Elected-Councillor',
    # Elected-Unknown — elected representative, level unclear
    'public representative': 'Elected-Unknown',
    'politician': 'Elected-Unknown',
    'elected member': 'Elected-Unknown',
    # Media
    'media': 'Media',
    'press': 'Media',
    'reporter': 'Media',
    # Individual
    'individual': 'Individual',
    'private individual': 'Individual',
    # Personal
    'personal': 'Personal',
    'individual (personal)': 'Personal',
    # Staff
    'staff': 'Staff',
    # Public
    'public': 'Public',
    # Solicitor
    'solicitor': 'Solicitor',
    'solicitors': 'Solicitor',
    'legal firm': 'Solicitor',
    'solicitor on behalf of member of the public': 'Solicitor',
    # Client
    'client request': 'Client',
    # Business/Interest Group
    'interested party': 'Business/Interest Group',
    'non personal media': 'Journalist',
    'special interest group': 'Business/Interest Group',
    # Health and Safety Authority codes; the key is printed in its 2015 log
    'sol': 'Solicitor', 'soll': 'Solicitor', 'sol-solicitor': 'Solicitor',
    'jou': 'Journalist',
    'ins': 'Business/Interest Group',  # insurance company
    'pol': 'Elected-Unknown',          # politician
    'oth': 'Other', 'oth-other': 'Other', 'o': 'Other',
    # Irish (accents are stripped before lookup)
    'iriseoir': 'Journalist',
    'gno': 'Business/Interest Group',
    'duine aonair': 'Individual',
    # Abbreviations, typos and lost spaces
    'solrs': 'Solicitor', 'lawyer': 'Solicitor', 'firm of solicitors': 'Solicitor',
    'td': 'Elected-Oireachtas',
    'cllr': 'Elected-Councillor',
    'privateindividual': 'Individual',
    'businessinterest group': 'Business/Interest Group',
    'journlist': 'Journalist', 'jounalist': 'Journalist',
    'oirecahtas': 'Elected-Oireachtas', 'oirechatas': 'Elected-Oireachtas',
    'pulbic': 'Public',
}

# 'Journalist Non-Personal' names the requester, then the kind of request
_REQUEST_KIND_SUFFIX = re.compile(r'\s+non-?\s?personal(?: request)?$')

# Values that mean "no requester data was recorded" — not a category and not a
# vocabulary gap. Per the project's skip-not-null rule these clear the field and
# keep the record, without logging an UnrecognizedRequesterType error (analysis §4 M4).
REQUESTER_NO_DATA_SENTINELS: frozenset[str] = frozenset({
    'n/a', 'na', 'n/a.', 'blank error', 'none', 'null', 'nil', '-', '--', '---',
})


def is_no_data_sentinel(value: str | None) -> bool:
    """True if value is a no-data placeholder (N/A, Blank Error, …)."""
    if not value or not isinstance(value, str):
        return False
    return value.strip().lower() in REQUESTER_NO_DATA_SENTINELS


def canonicalize_requester_type(value: str | None) -> Optional[str]:
    """Return canonical requester type for a value, or None if unrecognised.

    If every existing lookup fails, the lookup is repeated once on the value with
    surrounding punctuation removed ('Journalist.'), so values that resolved before
    resolve identically.
    """
    result = _canonicalize_requester_type_once(value)
    if result is None and isinstance(value, str) and value.strip():
        stripped = strip_value_punctuation(value)
        if stripped:
            result = _canonicalize_requester_type_once(stripped)
    return result


def is_wholly_requester_type(value: str | None) -> bool:
    """True only if nothing in ``value`` is left over once known categories are read.

    Unlike ``canonicalize_requester_type``, one known half of 'A / B' is not
    enough: 'Journalist / Joe Bloggs' is False. For deciding whether a value may
    be stored at all, where the other half could be a person's name.
    """
    if not value or not isinstance(value, str):
        return False
    text = strip_value_punctuation(value)
    key = _lookup_key(text)
    if key in _LOOKUP or _REQUEST_KIND_SUFFIX.sub('', key) in _LOOKUP:
        return True
    return '/' in key and all(
        _REQUEST_KIND_SUFFIX.sub('', part.strip()) in _LOOKUP for part in key.split('/'))


def _lookup_key(value: str) -> str:
    decomposed = unicodedata.normalize('NFKD', value.strip().lower())
    return ''.join(c for c in decomposed if unicodedata.category(c) != 'Mn')


def _canonicalize_requester_type_once(value: str | None) -> Optional[str]:
    if not value or not isinstance(value, str) or not value.strip():
        return None
    key = _lookup_key(value)
    if key in _LOOKUP:
        return _LOOKUP[key]
    requester = _REQUEST_KIND_SUFFIX.sub('', key)
    if requester in _LOOKUP:
        return _LOOKUP[requester]
    # Bilingual 'English / Irish' (or reverse) forms: try each half after the
    # whole-value lookup fails. Only exact per-half matches count, so a misplaced
    # decision value like 'Ceadaithe/Granted' still returns None (analysis §4 M3).
    if '/' in key:
        for part in key.split('/'):
            part = part.strip()
            if part in _LOOKUP:
                return _LOOKUP[part]
    return None
