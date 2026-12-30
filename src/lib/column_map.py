import hashlib
import re
from typing import Optional
from lib.text_utils import normalize_header

_FULL_DATE_CELL = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-](\d{4}|\d{2})")

CANONICAL_COLUMNS: list[str] = [
    'foi_reference_id',
    'date_received',
    'decision_date',
    'requester_type',
    'decision_status',
    'review_status',
    'related_request',
    'request_description',
]

REQUIRED_COLUMNS: frozenset[str] = frozenset({'foi_reference_id', 'request_description'})

# Normalised headers of columns that contain both a date AND request description in the same cell.
# These are split by extract_disclosures_split_combined_columns before date normalisation.
COMBINED_DATE_HEADERS: frozenset[str] = frozenset({
    'date and details of request received',
    'date and details of request',
})


_SYNONYMS: dict[str, list[str]] = {
    'foi_reference_id': [
        'r eference',
        'our ref', 'our ref.', 'foi reference number', 'request assignment id',
        'request number', 'ref no', 'ref no.', 'ref. no.', 'reference number',
        'case id', 'query number', 'ref number', 'foi reference', 'request id',
        'reference no', 'reference no.', 'ref nr', 'query number/uimhir',
        'query number/uimhir cháis', 'case number', 'reference no.',
        'reference number', 'foi no.', 'foi ref', 'ref. no. foi–',
        'reference', 'ref', 'date received reference no', 'request reference',
        'no', 'number', 'id', 'aie no.', 'request no.', 'index',
        'our reference',
        # additional synonyms derived from columns.csv profiling
        'foi req no', 'aie req no', 'foi no',
        'tag / reference', 'tag / ref', 'tag/reference',
        'rec. no',
        'case file',
        'freedom of information (foi) ref',
        # pdfplumber mid-word line-wrap artefacts (Pleanála PDFs)
        'query number/ui mhir',   # Query\nNumber/Ui\nmhir
        'query number/ uimhir',   # Query\nNumber/\nUimhir
        'tag/ref',
        'document no',
        'reco rd no',             # OCR artefact for 'Record No'
        # Group E — PDF variants from disclosure logs
        'file ref.', 'file ref',
        'foi file no',
        # Irish-language synonyms (Fingal, DLR PDFs)
        'uimhir thagartha', 'uimhir',
        # Meath County Council 2016–2019 PDFs (7-row multi-row header, assembled by normalize_header)
        'number assigned by the department',             # Meath 2018/2019
        'reference number assigned by the department',   # Meath 2016/2017
        'reference number assigned by the departme nt',  # Meath 2025 (mid-word wrap)
        # Body-specific and reworded reference headers
        'ucd reference', 'file reference', 'internal reference',
        'foi request number', 'foirequest number', 'foi number',
        'tii foi ref', 'ref file no', 'ref id', 'ref.no', 'ref gmit', 'rté ref no',
        'reference request number', 'request reference number', 'assignment id',
        'our referen ce',                                # mid-word wrap
        # Clear variants found in the December 2026 review of unmapped headers
        'trinity reference number',
        'our ref number',
        'rté foi no',
        'f oi no',
    ],
    'date_received': [
        'date received', "date rec'd", "date rcv'd",
        'date of request', 'request date',
        'date received/dáta a fuarthas',
        'date and details of request received',
        'date and details of request',
        'foi request date received',
        # additional synonyms derived from columns.csv profiling
        'date request received',
        'dáta faighte / date received',  # Irish-first bilingual header
        'dáta faighte/ date received',   # no-space variant
        # Meath PDFs
        'date of receipt',
        'date when',
        # Charities Regulator — reversed word order
        'received date',
        'received', 'date of receipt of request',
        # Meath County Council 2016–2019 PDFs (7-row multi-row header, assembled by normalize_header)
        'date of receipt of request in department',      # Meath 2018/2019 and 2016/2017 (same assembled form)
        # Clear variants found in the December 2026 review of unmapped headers
        'date foi received',
        'date foi receive d',
        'date foi request received',
        'date opened',
        'date recd',
        'request received date',
        'date request was received',
        '1date request received',
        'daterequest received',
        'request date received',
        'foi request date',
        'date rec',
        'date rec / dáta a fuarthas',
        'dáta an iarratais / date of the request',
        'dáta iarratais',
        'date of reques t',
        'request received',
        'date submitted',
        'date requested',
        'date request',
        'date receive',
    ],
    'decision_date': [
        'response issue date', 'response issuedate',
        'decision d ate',
        # reworded or cut off by the column width (CEA, NTMA, Tipperary)
        'decision issue date', 'date response',
        'date decision issue', 'date decision iss', 'date decision issu',
        'decision date', 'date issued', 'date released',
        'date issued/dáta a eisíodh an cinneadh', 'decisiondate',
        'completion date', 'date of decision', 'date completed',
        'released',                      # date released (Research Ireland)
        'date of release', 'reply date', 'date of reply', 'date',
        # additional synonyms derived from columns.csv profiling
        'date decision letter issued',
        'date of decision letter',
        'response date',
        'response sent date',
        'date of of release',            # typo in source data
        'cinneadh eisithe / decision issued',
        'cinneadh eisithe / date decision issued',
        'cinneadh eisithe/ decision issued',
        'cinneadh eisithe/decision made',      # Donegal compiled PDF (no spaces around /)
        'cinneadh eisithe/ decision made',     # Waterford 2025 (newline after / normalises to a space)
        # Leitrim and Fingal/DLR variants
        'date outcome',
        'dáta eisiúna',
        # Task 2: header-leakage values (multi-row PDF headers bleeding into data)
        'dáta',               # Irish for "Date" (standalone column header)
        # Galway City Council OCR artefacts: "Cinneadh Eisithe" = "Decision Issued" (a date column,
        # not the decision type). OCR adds spaces within the Irish word, breaking the exact-match
        # on the clean synonym above and letting the bilingual fallback pick up "decision made"
        # → decision_status instead. These explicit entries win before the fallback fires.
        'C i nneadh Eisithe/\nDecision Made',    # 2022–2024 PDFs
        'C i n n e adh Eisithe/\nDecision Made', # 2025 PDF variant
        'C i n n eadh Eisithe/ Decision Made',   # Galway City 2024 (space not \n, different OCR spacing)
        # Cork County Council 2025 PDF: OCR splits "Decision" into "D e c ision"
        'D e c ision date',
        # Fingal County Council: "Decision/Response Sent" is the date the decision was sent,
        # not the decision type. Without these entries the bilingual fallback splits on "/" and
        # picks up "decision" → decision_status, overriding the correct Cineál Cinneadh column.
        'Decision/Response\nSent',               # 2021–2022 PDFs
        'Decision/Respons\ne Sent',              # pdfplumber line-wrap artefact
        'Decision/\nResponse\nSent',             # another line-wrap variant
        'Decision/Response \nBreith ar',         # 2023–2024 PDFs ("breith ar" = IR review)
        # Meath County Council 2016–2019 PDFs (7-row multi-row header, assembled by normalize_header)
        'the decision issued to the applicant',           # Meath 2018/2019 col 4
        'date when the decision issued to the applicant', # Meath 2016/2017 col 4
        # Clear variants found in the December 2026 review of unmapped headers
        'decision letter date',
        'date decision issued',
        'decision issued',
        'date closed',
        'closed date',
        'decision made date',
        'date response sent',
        'decision letter issued',
        'decision ltr issued',
        'release date',
        'releasedate',
        'date of response',
        'date resolved',
        'date decision was made',
        'date request issued',
        'cinneadh eisithe / decision issued (date)',
        'cinneadh eisithe/dec made',
        'cinneadh seolta',
        'dáta an chinnidh / date of the decision',
        'response sent',
        'response issued',
        'date decision is',
        'date decision i',
        'date granted / refused',
    ],
    'requester_type': [
        # footnote mark, mid-word wraps and typos
        'category of requester1', 'requeste r type', 'request er type',
        'category of foi requestor', 'requet category',
        'requester type', 'category', 'category of requester', 'requester',
        'request category', 'requestor category', 'request type',
        'requester category', 'requester/cineál', 'category of request',
        'category of requestor', 'requestor', 'requestor type',
        'type of requester', 'name of requester', 'type request',
        # additional synonyms derived from columns.csv profiling
        'cineál iarratasóra / type of requestor',  # Irish bilingual (Galway)
        'cineál iarratasóra/ type of requestor',   # no-space variant
        'cineál iarratasóra/type of requestor',    # Donegal compiled PDF (no spaces around /)
        'cinéal iarratasóra/ type of requestor',   # Waterford 2025 ("Cinéal" spelling, newline after /)
        'type of request',
        # Group E — additional body variants
        'category of applicant',
        'personal (p)/non- persona (np)',
        # OCR spacing artefact — each character separated by space
        'c a t e g o r y o f requester',
        # Irish-language synonyms (Fingal, DLR PDFs)
        'catagóir',
        'iarrthóra',
        # Task 2: header-leakage values (multi-row PDF headers bleeding into data)
        'type',               # standalone "Type" column header (requester type)
        'cineál',             # Irish for "Type" — standalone (not compound form)
        'non pers',           # "Non-Personal" requester category abbreviation
        'member of the',      # fragment of "Member of the Oireachtas/Public Representatives"
        'category of',        # fragment of "Category of Requester"
        'catagóir on',        # Irish fragment "Category of"
        # Clear variants found in the December 2026 review of unmapped headers
        'applicant details',
        'applicant type',
        'applicant category',
        'category of req',
        'categories of requests',
        'requester details',
        'requestor details',
        'requested by',
        'journalist / business etc',
        'cineál iarratasóra',
        'category of reuester',
        'categoryof requester',
        'categoryofrequester',
        'requestercategory',
        'requester dcategory',
        'requester categor',
        '.c ategory of request',
        'iarrathóir',
        'catagóir iarrthóra/req uestrr category',
        'request type: journalists, business/ interest groups, oireachtas/ public representatives, other',
    ],
    'decision_status': [
        'grant / refuse / part grant',
        'decsion made',
        'd ecision',
        'request decision',
        'date decision',    # Tipperary: can hold the outcome; name_bare_date() renames it when it holds dates
        'decision made', 'decision', 'status', 'decision/cinneadh',
        'dm decision', 'reason',
        'foi decision',
        # additional synonyms derived from columns.csv profiling
        'foi result', 'foi outcome',
        'catagóir cinnidh / decision category',    # Irish bilingual (Galway) — space-padded /
        'Catagóir Cinnidh/\nDecision Category',    # Galway PDFs: \n collapses to space, drops the padding
        'C atagóir Cinnidh/ Decision\nCategory',   # Galway 2025 PDF — OCR splits "Catagóir"
        'catagóir cinnidh/decision category',      # Donegal compiled PDF (no spaces around /)
        'decision grant part grant refuse',
        'decision granted/part granted/refused',
        'decision grant, grant part or refuse',
        'decision grant, part grant or refuse',
        'grant, part grant, refusal',
        'decisions',
        # pdfplumber mid-word line-wrap artefact
        'decision/cinne adh',   # Decision/Cinne\nadh
        # Group E — additional PDF variants
        'decisions made',
        'request outcome',
        'result',
        'granted / not granted', 'summaryof decision',
        # Cork County Council 2025 PDF
        'decision and exemption applied',
        # Irish-language and reversed variants (Fingal, DLR, Tipperary PDFs)
        'cinneadh',
           # Tipperary PDFs: "Date Decision" is their decision outcome column, not a date
        'decision type',
        'Cineál\nCinneadh/Decisio\nn Type',  # Fingal 2022 PDF: pdfplumber splits "Decision" across lines
        # Task 2: header-leakage values (multi-row PDF headers bleeding into data)
        'made',               # 2nd line of split "Decision / Made" header (body 1211)
        # Meath County Council 2016–2019 PDFs (col 5 assembled from 7-row header)
        'summary of decision',                           # Meath 2016–2019 col 5
        # Clear variants found in the December 2026 review of unmapped headers
        'decision on request',
        'level of release',
        'outcome',
        'final outcome',
        'granted/refused',
        'released/withheld',
        'g/pg/r',
        'an bhreith a tugadh / decision taken',
        'cinneadh déanta',
        'em decision',
        'decision grant/part grant/refuse',
        'decision: grant, part grant, refuse',
        'decision (granted, granted in part, refused)',
        'decision: whether granted, part-granted, or refused',
        'decision made: granted/part granted/refused',
        'decision made: whether it was granted in whole or in part, or refused',
        'decision mode',
        'cineál cinneadh/decis ion type',
        'sdueecdision',
        'sdsueecdision',
        'ddecision',
        'udeedcision',
        'stage',
    ],
    'review_status': [
        'ir', 'ir/al', 'al', 'review status',
        # Irish-language synonym (Fingal, DLR PDFs)
        'athbhreithniú',
        'internal review decision', 'ir decision',
        'internal review decision (if applicable)',
    ],
    'related_request': [
        'related file', 'related file/uimhir cháis', 'related request',
    ],
    'request_description': [
        'categories of records',
        'material requested', 'summary for publication',
        'department of social protection (dsp) summary of 2016 foi requests (categories of records sought)',
        'department of employment affairs and social protection (deasp) summary of 2018 foi requests',
        'description', 'request details', 'request', 'summary',
        'summary of request', 'request summary', 'request description',
        'query', 'summary scope', 'summary of scope', 'query/ceist', 'description of request',
        'subject', 'statement of request',
        'foi request summary', 'foi description',
        'foi summary',                  # RTÉ
        'descriptionofrequest',         # Fáilte Ireland PDF with spaces lost
        # additional synonyms derived from columns.csv profiling
        'information requested',
        'nature of request',
        'brief description of request',
        'brief description of record',
        'brief description',
        'sonraí / details',  # Irish/bilingual (Galway)
        'details',
        'description of the request (categories of records sought)',
        # Group C/E — older and PDF variant headers
        'foi request',
        'brief description of the request',
        'summary of the information/records requested',
        'records requested',
        'query re',
        'disclosure log for 2023 description of the request (categories of records sought)',
        # Irish-language and variant headers (Fingal, DLR, Leitrim, Tipperary PDFs)
        'tuairisc ar',
        'tuairisc ar iarrataís / description of',
        'title (summary description)',
        'request detail',
        # Cork CoCo variants
        'subject matter',
        'subject matter of request',
        'subject matter of request (non-personal only)',
        'subject matter of request (non- personal only)',
        # Department of Justice
        'personal records',
        # Clear variants found in the December 2026 review of unmapped headers
        'freedom of information request',
        'description of the request',
        'summary of the request',
        'details of request',
        'details of request received',
        'request as submitted',
        'requests received',
        'records relating to',
        'records requesteda',
        'request for',
        'details requested', 'specific', 'specifics', 'requested material',
        'information sought', 'summaryofrequest',
        'scope of request',
        'synopsis of request',
        'subject of request',
        'description of records',
        'description of record',
        'summary of request in 2018',
        'brief description of request y',
        'brief description of reque',
        'b rief description of request',
        'athchoirme iarratais',
        'summary description of record',
    ],
}

def _normalise(header: str) -> str:
    """Normalize header string for canonical matching."""
    return normalize_header(header)


_LOOKUP: dict[str, str] = {}
for _canonical, _synonyms in _SYNONYMS.items():
    for _synonym in _synonyms:
        _LOOKUP.setdefault(_normalise(_synonym), _canonical)


_ISO_DATETIME_SUFFIX = re.compile(r'\s+\d{4}-\d{2}-\d{2}t\d{2}:\d{2}:\d{2}$')
_YEAR_SUFFIX = re.compile(r'\s+\d{4}\.?$')
# 'Date of Request Quarter 1 - 2016': the quarter the table covers, printed under the heading
_QUARTER_SUFFIX = re.compile(r'\s+quarter \d\b.*$')


def canonicalize_header(header: str | None) -> Optional[str]:
    """Return the canonical key for a header string, or None if unrecognised."""
    if not header or not str(header).strip():
        return None
    norm = _normalise(str(header))
    if norm in _LOOKUP:
        return _LOOKUP[norm]
    # Strip a footnote printed inside the header ('Summary ... of Record *Please be aware ...')
    if '*' in norm:
        return _LOOKUP.get(_normalise(norm.split('*', 1)[0]))
    # Strip the list of options printed after a label ('Requester category (Journalist, ...)')
    # but not a bare 'Date (...)', which does not say which date it is.
    if '(' in norm:
        label = _normalise(norm.split('(', 1)[0])
        if label != 'date' and label in _LOOKUP:
            return _LOOKUP[label]
    quarter_stripped = _QUARTER_SUFFIX.sub('', norm)
    if quarter_stripped != norm and _LOOKUP.get(quarter_stripped) == 'date_received':
        return 'date_received'
    # Strip trailing ISO datetime suffix (e.g. 'Date of Decision 2024-01-31T00:00:00')
    iso_stripped = _ISO_DATETIME_SUFFIX.sub('', norm)
    if iso_stripped != norm:
        return _LOOKUP.get(iso_stripped)
    # Strip trailing year suffix (e.g. 'Our Ref. 2019') — re-normalise in case stripping
    # exposes punctuation that normalize_header would remove (e.g. trailing period)
    year_stripped = _normalise(_YEAR_SUFFIX.sub('', norm))
    if year_stripped != norm:
        return _LOOKUP.get(year_stripped)
    # Bilingual fallback: 'Irish/English Name' — try each part after splitting on '/'.
    # This handles Fingal/DLR PDFs where pdfplumber preserves 'Uimhir/Reference Number'.
    # Only applied after all other lookups fail to avoid false positives.
    if '/' in norm:
        for part in norm.split('/'):
            part = part.strip()
            if part and part in _LOOKUP:
                return _LOOKUP[part]
    return None


def is_repeated_header_row(row: list, threshold: int = 2) -> bool:
    """True if raw cells name 2+ different columns: a header reprinted at a page break.

    One name twice is not enough ('No' | 'No' answers two questions; it does not
    head two reference columns), and a header never holds a full date.
    """
    cells = [str(cell) for cell in row if cell]
    if any(_FULL_DATE_CELL.fullmatch(cell.strip()) for cell in cells):
        return False
    return len({canonicalize_header(cell) for cell in cells} - {None}) >= threshold


def canonicalize_headers(headers: list[str]) -> dict[str, Optional[str]]:
    """Map a list of header strings to canonical keys."""
    return {h: canonicalize_header(h) for h in headers}


def compute_row_id(file_url: str, row_index: int | str) -> str:
    """Deterministic 12-hex-char id for one data row within one disclosure file.

    row_index is the row's absolute position in the file's original `rows`
    list (the same index extract_disclosures_normalize_rows already logs as
    context["row_index"]) — not a post-filtering sequential counter, so a
    row dropped during realignment simply never gets an id rather than
    shifting the ids of every row after it.
    """
    return hashlib.sha1(f"{file_url}:{row_index}".encode("utf-8")).hexdigest()[:12]
