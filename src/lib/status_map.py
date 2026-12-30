"""Status normalization mapping for FOI decision status values."""
import functools
import re
from typing import Optional

from lib.text_utils import normalize_header
from lib.value_kinds import strip_value_punctuation

# The canonical status values
CANONICAL_STATUSES: list[str] = [
    'Granted',
    'Refused',
    'Part-Granted',
    'Withdrawn',
    'Handled outside of FOI',
    'Transferred',
    'Deemed Refused',
    'Personal',
    'Unknown',
]

# Minimal initial mapping - will be expanded based on error review
# Maps canonical status to list of known synonyms
_STATUS_SYNONYMS: dict[str, list[str]] = {
    'Granted': [
        'Granted',
        'Grant',
        'GRANTED',
        'Grant - FOI Non Personal',
        'Access: Granted',
        'Access Granted',
        'Granted in Full',
        '2017-09-01 Decision - Granted in full',
        'Affirm (Internal Review)',
        'Admin Access',
        'Final',
        'Released',
        'Fully Released',
        'Issued',           # "document issued" = released/granted
        'G r a n t e d',   # OCR spaced-letter artefact
        'GGrraanntteedd',   # OCR double-print artefact
        'Gtant',            # typo for "Grant"
        'Gtrant',           # typo for "Grant"
        'Gtanted', 'Graned', 'Gratnted', 'Grantedc',  # typos for "Granted"
        'Deonaithe', 'Ceadaithe', 'Ceadaigh',         # Irish
    ],
    'Refused': [
        'Refused',
        'Refuse',
        'REFUSED',
        'Refusal - FOI Non Personal',
        'Access Refused',
        'No',
        'Refusal',
        'Refused (not answered within time period)',
        'Refuse (record does not exist)',
        'Refused under',
        'R e f u s e d',
        'Refused under the provisions of Schedule 1, Part 1(d)',
        'INVALID',
        'Not Valid',
        'Request not Valid',
        'Invalid Request',
        'Not a valid request',
        'Administrative refusals',
        'Diúltaithe', 'Diúltaigh',  # Irish
        '37(1)',            # Courts Service — refused under s.37(1) FOI Act
    ],
    'Part-Granted': [
        'Part-Granted',
        'Part Granted',
        'Part Grant',
        'Part-Grant',
        'Part-grant',
        'Part- Granted',
        'Partially Granted',
        'Partial Grant',
        'Part -Grant',
        'Partly Granted',
        'Part grant - non personal',
        'Part Grant - FOI Non Personal',
        'Part Released',
        'Part Release',
        'Partial Release',
        'PART-GRAN',
        'PartGranted', 'RequestPartGranted',  # letter-spaced text, rejoined
        'Deonaithe i bpáirt', 'Páirt-cheadú', 'Partial Approval',  # Irish / bilingual
        'Part',
    ],
    'Withdrawn': [
        'Withdrawn',
        'Withdraw',
        'Request Withdrawn',
        'Withdrew',
        'Withdrawal',
        'Case Closed',
        'WITHDRA WN/OUT',
        'Not Progressed',     # request abandoned without formal withdrawal
        'sought refinement',  # requester sought refinement then abandoned
    ],
    'Handled outside of FOI': [
        'Handled outside of FOI',
        'Handled Outside FOI',
        'Handled Outside',
        'Handled outside FOI',
        'O/s FOI',
        'Outisde FOI',  # typo
        'Handled O/S FOI',
        'Non FOI',
        'Outside FOI',
        'Dealt with outside FOI',
        'outside of FOI',
        'outside of FOI Act',
        'Outside of FOI',
        'Information provided outside of the FOI Act.',  # literal statement
        'Outside AIE',                                   # Access to Info on the Environment
        'Directed to NMI website',                       # info available on NMI website
        'dealt with outside of F',                       # truncated "dealt with outside of FOI"
        'Dealt with out',                                # truncated "Dealt with outside FOI"
        'Dealt with outside of the FOI Act',
        'Withdrawn and dealt with outside of FOI',
        'Withdraw and handle outside FOI',
        'Withdrawn and Handled Outside of FOI',
        'Withdrawn/ ha',        # Longford: cut-off 'Withdrawn/ handled outside FOI'
    ],
    'Transferred': [
        'Transferred',
        'Transfer',
        'Transferred to another body',
        'Transferred to DoD',
        'RETURNED',      # request returned/redirected to responsible body
        'Redirected',    # redirected to another body
        'Transfered',    # typo (one 'r')
        'Tranferred', 'Transferrred',  # typos
    ],
    'Deemed Refused': [
        'Deemed Refused',
        'Deemed refused',
        'Deemed-Refused',
        'Time limit expired',
        'Deemed Refused No records found',
        'Deemed to be refused as reply not sent within timeframes',
        'lapsed - S & R fee not received',
        'S & R',            # Search & Retrieve fee not paid → lapsed
        'S & R Exceed',     # S&R fee exceeded threshold → lapsed
    ],
    'Personal': [
        'PERSONAL',
        'Personal',
    ],
    'Unknown': [
        'N/A',
        'n/a',
        'NA',
        'Unknown',
        'Queried',
        'In Progress',        # still in progress at log publication time
        'Awaiting final report',
        'Awaiting decision',  # outcome not recorded
        'Active',             # same — in-progress indicator
        'Blank Error',        # extraction artefact for blank status cell
        'Ext of time',        # extension granted; final outcome not yet recorded
        'On Hold',
    ],
}


# Letter codes used by the Health and Safety Authority; the key is printed in the
# header of its 2015 log. Matched only as a whole cell, never inside other text.
_EXACT_CODES: dict[str, str] = {
    'fg': 'Granted', 'pg': 'Part-Granted', 'r': 'Refused', 't': 'Transferred', 'w': 'Withdrawn',
    'ai': 'Unknown',  # awaiting information from requester
}


# Synonyms that count only when they are the whole cell. Inside other text they describe
# the request or cite an exemption ('37(1) – Personal Information', 'non-personal').
_WHOLE_CELL_ONLY = ('Personal', '37(1)')


def _normalize_status(status: str) -> str:
    """Normalize a status string for matching."""
    return normalize_header(re.sub(r'[-\u2010-\u2015]', ' ', status))


# Build inverted lookup dict at module load time for O(1) lookups
# Key: normalized status string -> Value: canonical status
_STATUS_LOOKUP: dict[str, str] = {}
for canonical, synonyms in _STATUS_SYNONYMS.items():
    for synonym in synonyms:
        norm = _normalize_status(synonym)
        if norm not in _STATUS_LOOKUP:
            _STATUS_LOOKUP[norm] = canonical


_OUTCOME = r'(?:grant|refus|releas|approv)'
# 'part' beside an outcome, or 'granted in part'. Not 'Refused Schedule 1, Part 1(q)'.
_PARTIAL_RE = re.compile(
    rf'^p\W*grant|\bp ?art(?:ly|ial|ially)?\W*(?:access\W*)?{_OUTCOME}|\b{_OUTCOME}\w*\W+(?:in part|partly|partially|partial|part)\b(?!\W*\d)')


# Words beside a grant that say part of the request was not given
_PART_WITHHELD_RE = re.compile(
    r'\bnot the entirety\b|\bpart \d.*?\b(?:section \d|referral\b)|\bparts\b.*?\bsections \d'
    r'|\bother records? requested not available\b|\baccess denied\b|\brecords for .*?\bnot retained\b'
    r'|\bno records exist for \w+ part\b|\breleased all except\b|\bwhere records did not exist\b|^withheld\b'
    r'|\bfee estimate\b', re.DOTALL)
# '(i) Released (ii) Refused': numbered parts with two outcomes
_PARTS_RELEASED_REFUSED_RE = re.compile(r'\(i+\) released\b.*\brefus', re.DOTALL)


# Withdrawn as an FOI request but still answered: the maintainer ruled that every
# wording of this is 'Handled outside of FOI'. Limerick's unexplained 'WITHDRAWN/OUT'
# stays Withdrawn, as does 'dealt with in subsequent refined request'.
_WITHDRAWN_OUTSIDE_RE = re.compile(
    r'\bwithdr.*(?:\boutside\b|\boutisde\b|\bouside\b|\bo/s\b|\bhandled?\b|\bdealt\b(?! with in\b))', re.DOTALL)


_BOTH_RE = re.compile(r'(?<!to )\bgrant(?:ed)?\b.*\brefuse|\brefuse.*(?<!to )\bgrant(?:ed)?\b', re.DOTALL)


def canonicalize_status(status: str | None) -> Optional[str]:
    """Return the canonical status for a decision status string, or None.

    If every existing lookup fails, the lookup is repeated once on the value with
    surrounding punctuation removed, so values that resolved before resolve identically.
    """
    if not isinstance(status, str):
        return None  # also: a list cell cannot be a cache key
    # 'P a r t G r a n t e d': letter-spaced text from PDFs
    status = re.sub(r'\b(?:[A-Za-z] ){3,}[A-Za-z]\b', lambda m: m[0].replace(' ', ''), status)
    result = _canonicalize_status_once(status)
    if result is None and status.strip():
        stripped = strip_value_punctuation(status)
        if stripped:
            result = _canonicalize_status_once(stripped)
    return result


@functools.lru_cache(maxsize=None)
def _canonicalize_status_once(status: str | None) -> Optional[str]:
    if not status or not isinstance(status, str) or not status.strip():
        return None

    norm = _normalize_status(status)
    # Someone who applied for a student grant, not a request that was granted
    if norm == 'grant applicant':
        return None

    result = _STATUS_LOOKUP.get(norm) or _EXACT_CODES.get(norm)
    if result:
        return result

    if _WITHDRAWN_OUTSIDE_RE.search(norm) and 'grant' not in norm:
        return 'Handled outside of FOI'

    all_synonyms = []
    for canonical, synonyms in _STATUS_SYNONYMS.items():
        for synonym in synonyms:
            if synonym in _WHOLE_CELL_ONLY or synonym == 'PERSONAL':
                continue
            norm_syn = _normalize_status(synonym)
            all_synonyms.append((len(norm_syn), canonical, norm_syn))

    all_synonyms.sort(key=lambda x: (-x[0], x[1]))

    for _, canonical, norm_syn in all_synonyms:
        pattern = r'\b' + re.escape(norm_syn) + r'\b'
        if re.search(pattern, norm):
            has_partial = _PARTIAL_RE.search(norm)
            # Two different outcomes in one cell ('Refused (a) Granted (b)', 'Part Grant /
            # Part Transferred'): not ours to choose, so leave it for a reviewer.
            if canonical in ('Granted', 'Refused') and not has_partial and _BOTH_RE.search(norm):
                return None
            if canonical in ('Withdrawn', 'Transferred', 'Handled outside of FOI') \
                    and has_partial and 'grant' in has_partial[0]:
                return None
            if canonical == 'Granted' and not has_partial and _PART_WITHHELD_RE.search(norm):
                return None
            if canonical in ('Granted', 'Refused') and _PARTS_RELEASED_REFUSED_RE.search(norm):
                return None
            if canonical == 'Granted' and not has_partial \
                    and re.search(r'\bnot (?:granted|released)\b', norm):
                return 'Refused'
            # 'Refused section 15 - records already released' explains a refusal
            if canonical == 'Granted' and not has_partial and norm.startswith('refus'):
                return 'Refused'
            # 'Part/Granted' and 'Granted in part' contain 'granted' but are not full grants
            if canonical in ('Granted', 'Refused') and has_partial:
                return 'Part-Granted'
            return canonical

    return None


def get_canonical_statuses() -> list[str]:
    """Return the list of canonical status values."""
    return CANONICAL_STATUSES.copy()


def get_status_synonyms() -> dict[str, list[str]]:
    """Return the synonym mapping dictionary."""
    return _STATUS_SYNONYMS.copy()
