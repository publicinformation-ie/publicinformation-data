"""Remove personal email addresses from published and committed data.

Only keyed fingerprints are listed (see redaction_key.py), so this file does not
hold the addresses. To redact another one, add the fingerprint of the lower-case
address, then run
``uv run python scripts/redact_emails.py``.
"""

import re

from .redaction_key import fingerprint

PLACEHOLDER = "[email removed]"

PERSONAL_EMAIL_FINGERPRINTS = frozenset({
    "4b09456d7e2286ae48e4450409a0d4d225fd9b38ff4e40d76cacdfb69ec1d196",
    "3612cd123d2236e193134a91c559a666f99f88a119a43c1e2500a2684403e9e9",
    "3ad0c36dba9f51bcecbea04a0a0b59b5e1a4f4659acea71f54ae484c0a8538b4",
    "75f6a6473e4c4d9cf1cd78741e2d86dc2c7fba42a377282fed056b17c2e031ca",
    "41c872877698f510875c437d09e645f4ed109c701026fca5d340b6e8dfa63fcf",
    "4a2a97bcc54fd09ed9df3158c7fdba55056b1ba69cee6bfeb5bd7966fec51226",
    "ec474a2a025242eb8c69f0f7301a67612639a6293eaffaa3284c9c8735278af7",
    "57db7a667676876113794d0b9814ebe9126da1dc5627b89b4800343c93a6b145",
    "2a24a4ecfc0df913f7518717d0ae5b0b145ae6aceb973cdb0595409ee39fb0f2",
    "48a0e29a49033ec5cf9bd7bb3a723ecb32e300eb026a3ff30b1ebfab549b9de9",
    "4a20b26c6a4a1fef3d722019976a24a2be28e2cfb9c5b9b065bc478dba1bd8fa",
    "d867fcf6c2bf16c54f8de73a2a42ee9cb6ae2411bfde8bd64b892721ec38edac",
    "f7d958b6fa4829d7ee4e9046037df9532db3a9348187b10129527bb6a1012ad3",
    "ef1d05557a52dd189a0eb46fd2620834e8097d196d537954deb99b9b23702fac",
    "2e1226065b4e4799e12829662c0ca326dd2afc92c2a77ebdad1181cc05c2f89f",
    "b0b098ab33be7ebce66ffab0e30427d7adc8931d6e3fcf89e5cd881cb890534a",
    "78b7fe2e23403422ebe00e671f02ed74b7aa00e7dd0ef9fdc56c5b9aad0ad325",
    "e161281f0d7593ce8c6282b425c1d80909fdeb81ad08c468b13e81f75df32920",
    "5ec3a8e201991aacb319e2c8f0d14cb868ff07398437d501b3231a8a1bbbd72e",
    "320769cf03e93ca06cef66e60724da65e3590ff242b3ad3aa9c975e2fbe5a8fb",
    "bba2d1b2db6c71a3e668d03a95d6856200d0dbec0f86f14083984a1852e5a93b",
    "30b56074a07bde270ead86dc654e4b5a29ab591bd7b5e0c21994287db648f0b9",
    "26d482435a3d93002d0325c7d4ba8b143cf5fb005c9d8b35c7bb6f3fbceabbfd",
    "bfac851d2704c8c9a8a0fc753b8afd85fc9ad075678778dd8f534f2f8a223f26",
    "f72fd981ef6dd5bee3f2bafc8ed6a27491f627f4c350316ce2f620c9a2bb9340",
    "efac851d3195dcb57267088f4891e661ad41ab6567849b64c451c1adcda1988c",
    "825853a91b9d7a396eed6f7af4af68c3252bcb9ef9733953d0411e1427d38839",
    "da64bd1277c1387f74dd2cc15b55d9970fa40bb3a9206e209b48fbd5c46c6958",
    "dfe6935984666b896375172710bd5ba4031f2774f934e23265c011fdd4604640",
    "64c6d29e5f93a013a19d1000bcdf442d2a8e23b0395972aa1f1b32fb8f4a07b7",
})

ADDRESS_PLACEHOLDER = "[address removed]"

PERSONAL_ADDRESS_FINGERPRINTS = frozenset({
    "73bdaeaeef608b7fe9844ef6f74c118c559a86753c3e57f0773e673ab8f0ecb3",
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
            if fingerprint(address.lower()) in PERSONAL_EMAIL_FINGERPRINTS:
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
    if fingerprint(address.lower()) in PERSONAL_ADDRESS_FINGERPRINTS:
        return ADDRESS_PLACEHOLDER
    return match[0]


DETAILS_PLACEHOLDER = "[personal details removed]"
NAME_PLACEHOLDER = "[name removed]"
PHONE_PLACEHOLDER = "[phone number removed]"

# Requesters who wrote their own name ("I, <first> <last>, wish to ...") or mobile
# number in the request. Fingerprints of the lower-case name and of the digits.
REQUESTER_NAME_FINGERPRINTS = frozenset({
    "93be3e147700c886bf636b3aeb4d73da633873d8d85b2a5ba2ace33af625da1e",
    "0254800b75076de6dbd3c194267219a0b9457953b7f7ac2dee2249ee6720d050",
})
REQUESTER_PHONE_FINGERPRINTS = frozenset({
    "268c2831c0724962cfe4666beb10488b6f16f3c80532ce8736574e3e868b01b2",
})
_SELF_NAMED = re.compile(rf"\b(I,?{_GAP})([A-Z][a-z]+{_GAP}[A-Z][a-z]+)\b")
_MOBILE = re.compile(rf"\b08\d(?:-|{_GAP})\d{{3}}(?:-|{_GAP})\d{{4}}\b")
# The contact block of an Irish-language request form: surname, first name, address, phone.
_IRISH_FORM = re.compile(
    rf"(Sloinne:{_GAP}).{{1,300}}?Uimhir{_GAP}fhóin:{_GAP}(?:\d{_GAP}){{9}}\d", re.DOTALL)


def _redact_self_named(match: re.Match) -> str:
    name = " ".join(re.sub(r"\\n", " ", match[2]).split()).lower()
    listed = fingerprint(name) in REQUESTER_NAME_FINGERPRINTS
    return match[1] + NAME_PLACEHOLDER if listed else match[0]


def _redact_mobile(match: re.Match) -> str:
    digits = re.sub(r"\D", "", match[0])
    listed = fingerprint(digits) in REQUESTER_PHONE_FINGERPRINTS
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
