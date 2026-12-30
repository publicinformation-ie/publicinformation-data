"""Remove personal email addresses from published and committed data.

Only SHA-256 hashes are listed, so this file does not hold the addresses. To
redact another one, add the hash of the lower-case address, then run
``uv run python scripts/redact_emails.py``.
"""

import hashlib
import re

PLACEHOLDER = "[email removed]"

PERSONAL_EMAIL_HASHES = frozenset({
    "c23ff0221ab06f4abed68a66ac4b61538b905762090d9fd15e77e3ddc99b410f",
    "117c74d6f3af7aa292ae94c8e698231228da9a1223073bc41f2127bc92f4e3b2",
    "4a00fc445a55fd12a13d05e636fa3aba8cc6ca591be3d516af1c0b00efaf8c30",
    "a0e3f9eae73a1f2708faaeb7cd249236722852ecbcdcf19a2ef1a00da322ef36",
    "a9fbea9c594ef0a9477daf68ff6e3a726e94088da9c208790338e3865add1ef4",
    "191d229419d0ecd0572c28bb21772b290e95ded3b56d6ca17cfead03d373f75f",
    "2a08a005c1d58c8b3a54c187906b6d8b5b0d404c59898f3babc9752c468f5422",
    "32d17c94256eb967021b58db0ed26d193baab689e1d25af47f77e835f41eb3b2",
    "3395ddec5600ce0d893695ebe04ef6c0fe17e53fe7dd697d395c572b193d9ada",
    "3e508b430f4c63308354f90964af35bb24c34a64571841e0f622a5d50a5ec8fb",
    "43d7265dfde47137a8a913e7b3f2f1d254b1e8bda46239884135239c2c28f47d",
    "455c459b013335355a9b7d3cb8c66e35cd86843100a221223ec8c7bb636136e8",
    "5026214ece2e08e6ef85d5c780dc52ffa61276c37dd59001d337cfa6ba6b1065",
    "54c5cf23bd935da93d3bca66e40bf52561b688bb26cdf4398cfdcd999bd4d879",
    "5a4669ba334bc46508018f71bcb5c8217e93e98e91a5f75ed25dc4b0c84dd306",
    "64bb0ad68f824193b965d28bcbbfff95bd08abeeaa81e99fa71ef84133ae7827",
    "83b9390784fea4b9519304abc17bace6988151241adc4038fd87f72f14fe4069",
    "9c6f8be719c2537f6008db121fb3b8ad2b8d1364c38b3d0b641fe2743187843c",
    "a2f010e68246ec615c763d6cf670f0ec22abc7d8b084c0f8ea902351e1174ad7",
    "abe0c6285ed7d53d3db0723971228a9cea65bfdc8617bdc4de974f4be4cda5f0",
    "af6c4ddc0e3e48b68d25e5ce2c04a040988974d4b6111bc613a05bfe04a1130d",
    "afb92b748376e332323d8ca3a0c62fb462880f1841895990ca1fef19203c73ec",
    "b010f32dee1de9a2be1d5f2c50ec254b79824af008a4a64d5d24165aa554e083",
    "bad712c52e1fa6e6bcb4083410d480b37f3879f1bd8657dbcd59111e64670e38",
    "d47ac12a538e9bbbe37fda3addc6254d60da159893daeb7584c92a273fe53248",
    "d8f392e051d3f3798b3b6344f5662d71a8034b45a9e35fe5631c6252a519f1ac",
    "dfeb7cba4f4f7c055f9fa96f99014a6369158ff6d1d4b3a598cbbb9b539c212a",
    "e77ce8be38126e6c4f5217468b3d72d139faa8086973b1ef1002cc9b15fbfd64",
    "f6b41ae8330c16fb0652a19e370f7dce17d49218701eb92311ded4a2c20075f8",
    "b9587f2521f245a9beb9cc5400328487eede2d5b1d468b4702d3bcc53209af8f",
})

ADDRESS_PLACEHOLDER = "[address removed]"

PERSONAL_ADDRESS_HASHES = frozenset({
    "18f558eb5c13213a0da4a94cc567067b57bc6bbdddcc7f41e016aa724d4aa9dc",
})

# PDF extraction splits addresses with spaces and newlines; in JSON and CSV
# source a newline can also be the two characters backslash-n.
_GAP = r"(?:\s|\\n)*"
_EMAIL = re.compile(
    rf"([A-Za-z0-9._%+'-]+){_GAP}@{_GAP}"
    rf"([A-Za-z0-9-]+(?:{_GAP}\.[A-Za-z0-9-]+)+)")
# Glued text makes matches overlap ("by@x.iefromjo@y.ie"), so each "@" is
# looked at on its own.
_LOCAL = re.compile(rf"([A-Za-z0-9._%+'-]+){_GAP}(?=@)")
_DOMAIN = re.compile(
    rf"@{_GAP}([A-Za-z0-9-]+(?:{_GAP}\.[A-Za-z0-9-]+)+)")


def _listed_span(local: str, domain: str) -> tuple[int, int] | None:
    """Where a listed address starts in ``local`` and ends in ``domain``."""
    # Extraction can glue words to either side ("toname@x.ie", "x.ieor"), so try
    # every ending of the local part, every start of the domain, and every
    # shortening of its last label.
    dots = [m.start() for m in re.finditer(r"\.", domain)]
    ends = list(range(len(domain), dots[-1] + 2, -1)) + dots[1:][::-1]
    for start in range(len(local)):
        for end in ends:
            address = local[start:] + "@" + re.sub(_GAP, "", domain[:end])
            if hashlib.sha256(address.lower().encode()).hexdigest() in PERSONAL_EMAIL_HASHES:
                return start, end
    return None


def _redact_listed_emails(text: str) -> str:
    out, done = [], 0
    for local in _LOCAL.finditer(text):
        domain = _DOMAIN.match(text, local.end())
        if not domain:
            continue
        span = _listed_span(local[1], domain[1])
        if span and local.start(1) + span[0] >= done:
            out += [text[done:local.start(1) + span[0]], PLACEHOLDER]
            done = domain.start(1) + span[1]
    return "".join(out) + text[done:]


# "<number> Sli <name>, <area>, <town>"
_HOME_ADDRESS = re.compile(
    rf"\d+{_GAP}Sli{_GAP}[A-Za-z]+,{_GAP}[A-Za-z]+,{_GAP}[A-Za-z]+")


def _redact_address(match: re.Match) -> str:
    address = " ".join(re.sub(r"\\n", " ", match[0]).split())
    if hashlib.sha256(address.lower().encode()).hexdigest() in PERSONAL_ADDRESS_HASHES:
        return ADDRESS_PLACEHOLDER
    return match[0]


DETAILS_PLACEHOLDER = "[personal details removed]"
NAME_PLACEHOLDER = "[name removed]"
PHONE_PLACEHOLDER = "[phone number removed]"

# Requesters who wrote their own name ("I, <first> <last>, wish to ...") or mobile
# number in the request. Hashes of the lower-case name and of the digits.
REQUESTER_NAME_HASHES = frozenset({
    "6b46a64db44902d7ab2be8e3dbe60a805f509ba51514e513543b0dc7793a3960",
    "ea57ddaa6366d3e9e83b2f3857a04268cbb8ef5d2bd8f5def58d843caba8c0f6",
})
REQUESTER_PHONE_HASHES = frozenset({
    "c6f63638fa0d698b7182096a23f4c2e7a7e2fc11755b230867e83879869c3cee",
})
_SELF_NAMED = re.compile(rf"\b(I,?{_GAP})([A-Z][a-z]+{_GAP}[A-Z][a-z]+)\b")
_MOBILE = re.compile(rf"\b08\d(?:-|{_GAP})\d{{3}}(?:-|{_GAP})\d{{4}}\b")
# The contact block of an Irish-language request form: surname, first name, address, phone.
_IRISH_FORM = re.compile(
    rf"(Sloinne:{_GAP}).{{1,300}}?Uimhir{_GAP}fhóin:{_GAP}(?:\d{_GAP}){{9}}\d", re.DOTALL)


def _redact_self_named(match: re.Match) -> str:
    name = " ".join(re.sub(r"\\n", " ", match[2]).split()).lower()
    listed = hashlib.sha256(name.encode()).hexdigest() in REQUESTER_NAME_HASHES
    return match[1] + NAME_PLACEHOLDER if listed else match[0]


def _redact_mobile(match: re.Match) -> str:
    digits = re.sub(r"\D", "", match[0])
    listed = hashlib.sha256(digits.encode()).hexdigest() in REQUESTER_PHONE_HASHES
    return PHONE_PLACEHOLDER if listed else match[0]


def redact_emails(text: str) -> str:
    """Replace every listed email, home address, requester name or phone number, and the
    contact block of an Irish-language request form, with a placeholder."""
    if "Sloinne:" in text:
        text = _IRISH_FORM.sub(lambda m: m[1] + DETAILS_PLACEHOLDER, text)
    text = _MOBILE.sub(_redact_mobile, _SELF_NAMED.sub(_redact_self_named, text))
    if "Sli" in text:
        text = _HOME_ADDRESS.sub(_redact_address, text)
    if "@" not in text:
        return text
    return _redact_listed_emails(text)
