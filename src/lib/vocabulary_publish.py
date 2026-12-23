"""Shared publication of project-owned SKOS schemes from one reviewed YAML source.

A scheme source (`reference/semantics/schemes/<id>.yml`) is validated fail closed
and rendered into the same distributions the COFOG vocabulary has:

    vocabularies/<id>.ttl                SKOS Turtle
    vocabularies/<id>.json               scheme metadata and concepts
    vocabularies/<id>.csv                uri,notation,name,description first
    vocabularies/<id>.csv-metadata.json  CSVW metadata
    vocabularies/<id>.md                 Markdown page
    ns/<id>/index.html                   resolver page (one element id per notation)
    catalog/dataset-<id>.ttl             DCAT-AP record

Output is deterministic: no timestamps except `dct:modified`, which `publish`
changes only when some other byte of the scheme's output changes.

Only new schemes use this module. The COFOG, RACI and SPC generators are not
migrated here.
"""
from __future__ import annotations

import csv
import html
import io
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

BASE = "https://data.publicinformation.ie"
NS_BASE = f"{BASE}/ns"
STATUSES = ("draft", "active", "deprecated")
SCHEME_REQUIRED = ("id", "title", "scope_note", "license", "steward", "version", "issued", "status", "changelog")
CONCEPT_REQUIRED = ("notation", "label", "definition", "status")
NOTATION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
SCHEME_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MODIFIED_RE = re.compile(r'(dct:modified ")(\d{4}-\d{2}-\d{2})(")')
CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


class SchemeError(Exception):
    """A scheme source cannot be published."""


@dataclass
class Concept:
    notation: str
    label: str
    definition: str
    status: str
    scope_note: str = ""
    alt_labels: list[str] = field(default_factory=list)
    hidden_labels: list[str] = field(default_factory=list)
    label_ga: str | None = None
    label_ga_verified_by: str | None = None
    related: list[str] = field(default_factory=list)
    replaced_by: list[str] = field(default_factory=list)
    cofog: list[str] = field(default_factory=list)
    absence_verified: bool | None = None


@dataclass
class Scheme:
    id: str
    title: str
    scope_note: str
    license: str
    steward: str
    version: str
    issued: str
    status: str
    changelog: list[dict[str, str]]
    concepts: list[Concept]
    reviewed_by: str | None = None
    reviewed_on: str | None = None
    source_file: str = ""

    @property
    def uri(self) -> str:
        return f"{NS_BASE}/{self.id}"

    def concept_uri(self, notation: str) -> str:
        return f"{self.uri}#{notation}"

    @property
    def has_cofog(self) -> bool:
        return any(c.cofog for c in self.concepts)

    @property
    def has_absence_flag(self) -> bool:
        return any(c.absence_verified is not None for c in self.concepts)


def fold(label: str) -> str:
    """Case-fold and collapse whitespace, the equivalence used for label uniqueness."""
    return " ".join(label.casefold().split())


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def cofog_uri(code: str) -> str:
    return f"{NS_BASE}/cofog#{code}"


def _successors(value: Any) -> list[str]:
    """`replaced_by` is one notation, or a list when a concept is split."""
    items = value if isinstance(value, list) else [value]
    return [_text(x) for x in items if _text(x)]


def parse_scheme(raw: Any, *, source: str = "<scheme>", hidden_labels: dict[str, list[str]] | None = None,
                 require_review: bool = True, cofog_codes: set[str] | None = None) -> Scheme:
    """Validate a loaded YAML mapping and return a Scheme. `hidden_labels` adds
    code-derived aliases per notation (they take part in the uniqueness check).
    `cofog_codes` is the published COFOG 1999 notations a concept may map to;
    `cofog_mapping: required` on the scheme demands one on every active concept."""
    if not isinstance(raw, dict):
        raise SchemeError(f"{source}: scheme source must be a mapping")
    scheme_raw = raw.get("scheme")
    if not isinstance(scheme_raw, dict):
        raise SchemeError(f"{source}: missing 'scheme' metadata block")
    sid = _text(scheme_raw.get("id")) or source
    for key in SCHEME_REQUIRED:
        value = scheme_raw.get(key)
        if value in (None, "", []) or (isinstance(value, str) and not value.strip()):
            raise SchemeError(f"scheme '{sid}': missing required field '{key}'")
    if not SCHEME_ID_RE.fullmatch(sid):
        raise SchemeError(f"scheme '{sid}': id must be lowercase letters, digits and hyphens")
    if scheme_raw["status"] not in STATUSES:
        raise SchemeError(f"scheme '{sid}': status '{scheme_raw['status']}' not in {list(STATUSES)}")
    changelog = scheme_raw["changelog"]
    if not isinstance(changelog, list) or not all(isinstance(e, dict) and e.get("version") and e.get("note") for e in changelog):
        raise SchemeError(f"scheme '{sid}': changelog entries need 'version' and 'note'")
    review = raw.get("review") or {}
    reviewed_by, reviewed_on = _text(review.get("reviewed_by")) or None, _text(str(review.get("reviewed_on") or "")) or None
    if require_review and not (reviewed_by and reviewed_on):
        raise SchemeError(f"scheme '{sid}': no review record (review.reviewed_by / reviewed_on); refusing to publish")
    concepts_raw = raw.get("concepts")
    if not isinstance(concepts_raw, list) or not concepts_raw:
        raise SchemeError(f"scheme '{sid}': no concepts")
    extra_hidden = hidden_labels or {}
    concepts: list[Concept] = []
    notations: set[str] = set()
    owners: dict[str, tuple[str, str]] = {}  # folded label -> (notation, label)
    for c in concepts_raw:
        if not isinstance(c, dict):
            raise SchemeError(f"scheme '{sid}': concept entries must be mappings")
        name = _text(c.get("notation")) or "<no notation>"
        for key in CONCEPT_REQUIRED:
            if not _text(c.get(key)):
                raise SchemeError(f"scheme '{sid}': concept '{name}' has empty or missing '{key}'")
        if not NOTATION_RE.fullmatch(name):
            raise SchemeError(f"scheme '{sid}': concept notation '{name}' has unsupported characters")
        if name in notations:
            raise SchemeError(f"scheme '{sid}': duplicate notation '{name}'")
        notations.add(name)
        if c["status"] not in STATUSES:
            raise SchemeError(f"scheme '{sid}': concept '{name}' status '{c['status']}' not in {list(STATUSES)}")
        if c.get("label_ga") and not _text(c.get("label_ga_verified_by")):
            raise SchemeError(f"scheme '{sid}': concept '{name}' has an Irish label with no recorded verifier")
        concept = Concept(
            notation=name, label=_text(c["label"]), definition=_text(c["definition"]), status=c["status"],
            scope_note=_text(c.get("scope_note")),
            alt_labels=[_text(x) for x in c.get("alt_labels") or []],
            hidden_labels=[_text(x) for x in c.get("hidden_labels") or []] + list(extra_hidden.get(name, [])),
            label_ga=_text(c.get("label_ga")) or None, label_ga_verified_by=_text(c.get("label_ga_verified_by")) or None,
            related=list(c.get("related") or []), replaced_by=_successors(c.get("replaced_by")),
            cofog=[_text(x) or str(x) for x in c.get("cofog") or []],
            absence_verified=c.get("absence_verified"),
        )
        for code in concept.cofog:
            if code not in (cofog_codes or set()):
                raise SchemeError(f"scheme '{sid}': concept '{name}' maps to '{code}', "
                                  "which is not in the published COFOG 1999 vocabulary")
        if scheme_raw.get("cofog_mapping") == "required" and concept.status == "active" and not concept.cofog:
            raise SchemeError(f"scheme '{sid}': concept '{name}' is active but has no COFOG code")
        if concept.absence_verified is not None and not isinstance(concept.absence_verified, bool):
            raise SchemeError(f"scheme '{sid}': concept '{name}' absence_verified must be true or false")
        for text in (concept.label, concept.definition, concept.scope_note, *concept.alt_labels, *concept.hidden_labels):
            if CONTROL_RE.search(text):
                raise SchemeError(f"scheme '{sid}': concept '{name}' contains a control character")
        seen_here: set[str] = set()
        for lab in (concept.label, *concept.alt_labels, *concept.hidden_labels):
            key = fold(lab)
            if not key:
                raise SchemeError(f"scheme '{sid}': concept '{name}' has an empty label")
            if key in seen_here:
                continue  # a repeat on the same concept is harmless; _dedupe_hidden drops it
            seen_here.add(key)
            if key in owners and owners[key][0] != name:
                raise SchemeError(
                    f"scheme '{sid}': label '{lab}' is claimed by both '{owners[key][0]}' and '{name}'")
            owners[key] = (name, lab)
        concept.hidden_labels = _dedupe_hidden(concept)
        concepts.append(concept)
    for concept in concepts:
        for ref in concept.related + concept.replaced_by:
            if ref not in notations:
                raise SchemeError(f"scheme '{sid}': concept '{concept.notation}' links to unknown concept '{ref}'")
    return Scheme(
        id=sid, title=_text(scheme_raw["title"]), scope_note=_text(scheme_raw["scope_note"]),
        license=_text(scheme_raw["license"]), steward=_text(scheme_raw["steward"]),
        version=str(scheme_raw["version"]), issued=str(scheme_raw["issued"]), status=scheme_raw["status"],
        changelog=[{"version": str(e["version"]), "date": str(e.get("date", "")), "note": str(e["note"])} for e in changelog],
        concepts=concepts, reviewed_by=reviewed_by, reviewed_on=reviewed_on, source_file=source,
    )


def _dedupe_hidden(concept: Concept) -> list[str]:
    """Drop hidden labels that repeat the preferred or an alternative label, and
    case-fold duplicates among themselves (first spelling wins)."""
    taken = {fold(concept.label), *(fold(a) for a in concept.alt_labels)}
    out: list[str] = []
    for lab in concept.hidden_labels:
        key = fold(lab)
        if key in taken:
            continue
        taken.add(key)
        out.append(lab)
    return sorted(out, key=lambda s: (fold(s), s))


def load_scheme(path: Path, *, hidden_labels: dict[str, list[str]] | None = None, require_review: bool = True,
                cofog_codes: set[str] | None = None) -> Scheme:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise SchemeError(f"{path.name}: invalid YAML: {exc}") from exc
    return parse_scheme(raw, source=path.name, hidden_labels=hidden_labels, require_review=require_review,
                        cofog_codes=cofog_codes)


# --- deprecate, never delete -------------------------------------------------

def committed_concept_uris(scheme: Scheme, ttl_text: str | None) -> set[str]:
    if not ttl_text:
        return set()
    pattern = re.compile(rf"<({re.escape(scheme.uri)}#[^>]+)>\s+a skos:Concept")
    return set(pattern.findall(ttl_text))


def check_no_deleted_concepts(scheme: Scheme, ttl_text: str | None) -> None:
    present = {scheme.concept_uri(c.notation) for c in scheme.concepts}
    missing = sorted(committed_concept_uris(scheme, ttl_text) - present)
    if missing:
        raise SchemeError(
            f"scheme '{scheme.id}': concept(s) {', '.join(missing)} are in the committed .ttl but not in the source; "
            "deprecate the concept (status: deprecated, replaced_by if any) instead of deleting it")


# --- writers -------------------------------------------------------------------

def _lit(value: str, lang: str | None = "en") -> str:
    esc = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    return f'"{esc}"@{lang}' if lang else f'"{esc}"'


def render_ttl(scheme: Scheme) -> str:
    out = [
        "@prefix dct: <http://purl.org/dc/terms/> .",
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .",
        "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .",
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
        "@prefix pi: <https://data.publicinformation.ie/ns/terms#> .",
        "",
        f"<{scheme.uri}>",
        "    a skos:ConceptScheme ;",
        f"    dct:title {_lit(scheme.title)} ;",
        f"    skos:scopeNote {_lit(scheme.scope_note)} ;",
        f"    dct:license <{scheme.license}> ;",
        f"    dct:creator {_lit(scheme.steward, None)} ;",
        f'    dct:issued "{scheme.issued}"^^xsd:date ;',
        f"    owl:versionInfo {_lit(scheme.version, None)} ;",
        f"    pi:status {_lit(scheme.status, None)} ;",
        "    skos:hasTopConcept " + ", ".join(f"<{scheme.concept_uri(c.notation)}>" for c in scheme.concepts) + " .",
    ]
    for c in scheme.concepts:
        lines = [
            "", f"<{scheme.concept_uri(c.notation)}>", "    a skos:Concept ;",
            f"    skos:notation {_lit(c.notation, None)} ;",
            f"    skos:prefLabel {_lit(c.label)} ;",
        ]
        if c.label_ga:
            lines.append(f"    skos:prefLabel {_lit(c.label_ga, 'ga')} ;")
        lines.append(f"    skos:definition {_lit(c.definition)} ;")
        if c.scope_note:
            lines.append(f"    skos:scopeNote {_lit(c.scope_note)} ;")
        lines += [f"    skos:altLabel {_lit(a)} ;" for a in c.alt_labels]
        lines += [f"    skos:hiddenLabel {_lit(h, None)} ;" for h in c.hidden_labels]
        lines += [f"    skos:related <{scheme.concept_uri(r)}> ;" for r in c.related]
        lines += [f"    skos:relatedMatch <{cofog_uri(code)}> ;" for code in c.cofog]
        lines += [f"    dct:isReplacedBy <{scheme.concept_uri(r)}> ;" for r in c.replaced_by]
        if c.status == "deprecated":
            lines.append("    owl:deprecated true ;")
        if c.absence_verified is not None:
            lines.append(f"    pi:absenceVerified {'true' if c.absence_verified else 'false'} ;")
        lines.append(f"    pi:status {_lit(c.status, None)} ;")
        lines.append(f"    skos:inScheme <{scheme.uri}> .")
        out += lines
    return "\n".join(out) + "\n"


def csv_columns(scheme: Scheme) -> list[str]:
    return (["uri", "notation", "name", "description"] + (["absence_verified"] if scheme.has_absence_flag else [])
            + (["cofog"] if scheme.has_cofog else []))


def render_csv(scheme: Scheme) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(csv_columns(scheme))
    for c in scheme.concepts:
        row = [scheme.concept_uri(c.notation), c.notation, c.label, c.definition]
        if scheme.has_absence_flag:
            row.append("" if c.absence_verified is None else str(c.absence_verified).lower())
        if scheme.has_cofog:
            row.append(" ".join(c.cofog))
        w.writerow(row)
    return buf.getvalue()


def render_csvw(scheme: Scheme) -> str:
    cols = [
        {"name": "uri", "titles": "URI", "datatype": "uri", "description": "Persistent URI for this term"},
        {"name": "notation", "titles": "Notation", "datatype": "string", "description": "Short notation used in the dataset"},
        {"name": "name", "titles": "Name", "datatype": "string", "description": "Human-readable name"},
        {"name": "description", "titles": "Description", "datatype": "string", "description": "Meaning of the term"},
    ]
    if scheme.has_absence_flag:
        cols.append({"name": "absence_verified", "titles": "Absence verified", "datatype": "boolean",
                     "description": "True when the source was checked and the value is truly absent or not applicable"})
    if scheme.has_cofog:
        cols.append({"name": "cofog", "titles": "COFOG 1999", "datatype": "string", "separator": " ",
                     "description": "Related COFOG 1999 codes"})
    doc = {"@context": "http://www.w3.org/ns/csvw", "url": f"{scheme.id}.csv",
           "tableSchema": {"columns": cols, "primaryKey": "uri", "aboutUrl": "{uri}"}}
    return json.dumps(doc, indent=2) + "\n"


def render_json(scheme: Scheme) -> str:
    concepts = []
    for c in scheme.concepts:
        d: dict[str, Any] = {"uri": scheme.concept_uri(c.notation), "notation": c.notation, "name": c.label,
                             "description": c.definition, "scope_note": c.scope_note or None, "status": c.status,
                             "alt_labels": c.alt_labels, "hidden_labels": c.hidden_labels}
        if c.label_ga:
            d["name_ga"] = c.label_ga
            d["name_ga_verified_by"] = c.label_ga_verified_by
        if c.related:
            d["related"] = [scheme.concept_uri(r) for r in c.related]
        if c.replaced_by:
            successors = [scheme.concept_uri(r) for r in c.replaced_by]
            d["replaced_by"] = successors[0] if len(successors) == 1 else successors
        if c.cofog:
            d["cofog"] = [cofog_uri(code) for code in c.cofog]
        if c.absence_verified is not None:
            d["absence_verified"] = c.absence_verified
        concepts.append(d)
    doc = {
        "scheme": {"id": scheme.id, "title": scheme.title, "uri": scheme.uri, "namespace": f"{scheme.uri}#",
                   "version": scheme.version, "status": scheme.status, "license": scheme.license,
                   "steward": scheme.steward, "issued": scheme.issued, "scope_note": scheme.scope_note,
                   "reviewed_by": scheme.reviewed_by, "reviewed_on": scheme.reviewed_on,
                   "changelog": scheme.changelog},
        "concepts": concepts,
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def _md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_md(scheme: Scheme) -> str:
    sid = scheme.id
    lines = [
        f"# {scheme.title}", "",
        f"This vocabulary holds {len(scheme.concepts)} terms. It is generated from "
        f"`reference/semantics/schemes/{sid}.yml` and is not edited by hand.", "",
        scheme.scope_note, "",
        f"- Version: {scheme.version} ({scheme.status}); steward: {scheme.steward}",
        f"- Namespace: `{scheme.uri}#`",
        f"- JSON: [{sid}.json]({sid}.json)",
        f"- CSV: [{sid}.csv]({sid}.csv) (CSVW metadata: [{sid}.csv-metadata.json]({sid}.csv-metadata.json))",
        f"- SKOS Turtle: [{sid}.ttl]({sid}.ttl)",
        f"- Resolver page: [/ns/{sid}/]({scheme.uri})", "",
        f"A term URI has the form `{scheme.uri}#<notation>`, for example `{scheme.concept_uri(scheme.concepts[0].notation)}`.",
        "",
    ]
    for c in scheme.concepts:
        lines += [f"## `{c.notation}`: {c.label}", "", c.definition, ""]
        if c.scope_note:
            lines += [f"Scope: {c.scope_note}", ""]
        if c.cofog:
            lines += ["COFOG 1999: " + ", ".join(f"[{code}]({cofog_uri(code)})" for code in c.cofog), ""]
        if c.replaced_by:
            lines += ["Replaced by: " + ", ".join(f"`{r}`" for r in c.replaced_by), ""]
        if c.absence_verified is not None:
            lines += [f"Absence verified: {'yes' if c.absence_verified else 'no'}", ""]
        if c.status != "active":
            lines += [f"Status: {c.status}", ""]
    return "\n".join(lines).rstrip("\n") + "\n"


def render_html(scheme: Scheme) -> str:
    e = html.escape
    sid, title = scheme.id, e(scheme.title)
    parts = [
        '<!DOCTYPE html>', '<html lang="en">', '<head>', '<meta charset="utf-8">',
        f"<title>{title} — PublicInformation.ie</title>",
        f'<link rel="alternate" type="application/json" title="{title} (JSON)" href="../../vocabularies/{sid}.json">',
        f'<link rel="alternate" type="text/csv" title="{title} (CSV)" href="../../vocabularies/{sid}.csv">',
        f'<link rel="describedby" type="application/ld+json" title="{title} (CSVW metadata)" href="../../vocabularies/{sid}.csv-metadata.json">',
        f'<link rel="alternate" type="text/turtle" title="{title} (Turtle)" href="../../vocabularies/{sid}.ttl">',
        "<style>",
        '  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;',
        "         max-width: 64rem; margin: 2rem auto; padding: 0 1rem; color: #1a1a1a; line-height: 1.6; }",
        "  a { color: #0645ad; text-decoration: none; }",
        "  section.concept { border-top: 1px solid #ddd; padding-top: 0.5rem; }",
        "  section.concept:target { background: #fffbe0; }",
        "  code { background: #f2f2f2; padding: 0.1em 0.35em; border-radius: 3px; }",
        "</style>", "</head>", "<body>",
        f"<h1>{title}</h1>",
        f'<p class="lead">{e(scheme.scope_note)}</p>',
        f"<p>Version {e(scheme.version)} ({e(scheme.status)}); steward: {e(scheme.steward)}; "
        f"{len(scheme.concepts)} terms. Every term has the URI <code>{e(scheme.uri)}#&lt;notation&gt;</code>.</p>",
        "<h2>Downloads</h2>", "<ul>",
        f'  <li><a href="../../vocabularies/{sid}.json">JSON</a></li>',
        f'  <li><a href="../../vocabularies/{sid}.csv">CSV</a> (<a href="../../vocabularies/{sid}.csv-metadata.json">CSVW metadata</a>)</li>',
        f'  <li><a href="../../vocabularies/{sid}.ttl">Turtle (SKOS)</a></li>',
        f'  <li><a href="../../vocabularies/{sid}.md">Markdown</a></li>',
        "</ul>", "<h2>Terms</h2>",
    ]
    for c in scheme.concepts:
        parts += [f'<section class="concept" id="{e(c.notation)}">', f"<h3>{e(c.label)} <code>{e(c.notation)}</code></h3>",
                  f"<p>{e(c.definition)}</p>"]
        if c.scope_note:
            parts.append(f"<p><strong>Scope:</strong> {e(c.scope_note)}</p>")
        if c.cofog:
            parts.append("<p><strong>COFOG 1999:</strong> " + ", ".join(
                f'<a href="{e(cofog_uri(code))}">{e(code)}</a>' for code in c.cofog) + "</p>")
        if c.replaced_by:
            parts.append("<p><strong>Replaced by:</strong> " + ", ".join(
                f'<a href="#{e(r)}">{e(r)}</a>' for r in c.replaced_by) + "</p>")
        if c.absence_verified is not None:
            parts.append(f"<p><strong>Absence verified:</strong> {'yes' if c.absence_verified else 'no'}</p>")
        parts.append(f"<p><strong>Status:</strong> {e(c.status)}</p>")
        parts.append("</section>")
    parts += ["</body>", "</html>"]
    return "\n".join(parts) + "\n"


DCAT_PREFIXES = """@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix vcard: <http://www.w3.org/2006/vcard/ns#> .
"""


def render_dcat(scheme: Scheme, *, modified: str, bound_datasets: list[str]) -> str:
    ds = f"{BASE}/dataset/{scheme.id}"
    dists = [
        ("JSON", "json", f"{BASE}/vocabularies/{scheme.id}.json", "application/json", None),
        ("CSV", "CSV", f"{BASE}/vocabularies/{scheme.id}.csv", "text/csv", f"{BASE}/vocabularies/{scheme.id}.csv-metadata.json"),
        ("Turtle", "TTL", f"{BASE}/vocabularies/{scheme.id}.ttl", "text/turtle", None),
    ]
    blocks = []
    for label, ft, url, media, csvw in dists:
        lines = ["a dcat:Distribution ;", f"dct:title {_lit(f'{scheme.title} ({label})')} ;",
                 f"dct:format <http://publications.europa.eu/resource/authority/file-type/{ft.upper()}> ;",
                 f"dcat:accessURL <{url}> ;", f"dcat:downloadURL <{url}> ;"]
        if csvw:
            lines += ["dct:conformsTo <http://www.w3.org/ns/csvw> ;", f"dct:conformsTo <{csvw}> ;"]
        if media == "text/turtle":
            lines.append("dct:conformsTo <http://www.w3.org/2004/02/skos/core#> ;")
        lines += [f"dct:license <{scheme.license}> ;", f'dcat:mediaType "{media}" ;']
        blocks.append("[\n        " + "\n        ".join(lines) + "\n    ]")
    rel = "".join(f"    dct:relation <{BASE}/dataset/{d}> ;\n" for d in sorted(bound_datasets))
    return (
        DCAT_PREFIXES + "\n"
        f"<{ds}>\n    a dcat:Dataset ;\n"
        f"    dct:title {_lit(scheme.title)} ;\n"
        f"    dct:description {_lit(scheme.scope_note)} ;\n"
        f"    dct:publisher <https://www.publicinformation.ie/> ;\n"
        f"    dct:creator <https://www.publicinformation.ie/> ;\n"
        f'    dct:issued "{scheme.issued}"^^xsd:date ;\n'
        f'    dct:modified "{modified}"^^xsd:date ;\n'
        f"    owl:versionInfo {_lit(scheme.version, None)} ;\n"
        f"    dct:language <http://publications.europa.eu/resource/authority/language/ENG> ;\n"
        f"    dct:license <{scheme.license}> ;\n"
        f"    dct:conformsTo <http://www.w3.org/2004/02/skos/core#> ;\n"
        f"{rel}"
        f'    dcat:keyword "vocabulary", "SKOS", "open data"@en ;\n'
        f"    dcat:theme <http://data.europa.eu/m8g/GOVERNMENT> ;\n"
        "    dcat:contactPoint [\n        a vcard:Organization ;\n        vcard:fn \"PublicInformation.ie\" ;\n"
        "        vcard:hasEmail <mailto:dave@publicinformation.ie> ;\n    ] ;\n"
        "    dcat:distribution " + " , ".join(blocks) + " .\n"
    )


def render_scheme(scheme: Scheme, *, bound_datasets: list[str] | None = None, modified: str = "1970-01-01") -> dict[str, bytes]:
    """All files for one scheme, keyed by path relative to public/."""
    sid = scheme.id
    files = {
        f"vocabularies/{sid}.ttl": render_ttl(scheme),
        f"vocabularies/{sid}.json": render_json(scheme),
        f"vocabularies/{sid}.csv": render_csv(scheme),
        f"vocabularies/{sid}.csv-metadata.json": render_csvw(scheme),
        f"vocabularies/{sid}.md": render_md(scheme),
        f"ns/{sid}/index.html": render_html(scheme),
        f"catalog/dataset-{sid}.ttl": render_dcat(scheme, modified=modified, bound_datasets=bound_datasets or []),
    }
    return {k: v.encode("utf-8") for k, v in files.items()}


# --- publish (idempotent) ------------------------------------------------------

def _normalise_modified(data: bytes) -> bytes:
    return MODIFIED_RE.sub(r"\g<1>0000-00-00\g<3>", data.decode("utf-8")).encode("utf-8")


def differing_files(public: Path, rendered: dict[str, bytes]) -> list[str]:
    """Relative paths whose committed bytes differ from `rendered`, ignoring dct:modified."""
    out = []
    for rel, data in sorted(rendered.items()):
        path = public / rel
        if not path.exists():
            out.append(rel)
            continue
        have = path.read_bytes()
        if rel.startswith("catalog/"):
            if _normalise_modified(have) != _normalise_modified(data):
                out.append(rel)
        elif have != data:
            out.append(rel)
    return out


def publish(public: Path, scheme: Scheme, *, bound_datasets: list[str] | None = None, today: date | None = None) -> bool:
    """Write a scheme's files; `dct:modified` changes only when another byte does.
    Returns True when anything was written."""
    today_s = (today or date.today()).isoformat()
    ttl = public / f"vocabularies/{scheme.id}.ttl"
    check_no_deleted_concepts(scheme, ttl.read_text(encoding="utf-8") if ttl.exists() else None)
    rendered = render_scheme(scheme, bound_datasets=bound_datasets, modified=today_s)
    if not differing_files(public, rendered):
        return False
    for rel, data in rendered.items():
        path = public / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return True
