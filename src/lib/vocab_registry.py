"""Facts about every published vocabulary, derived from files and sources.

Scheme-generated vocabularies come from `reference/semantics/schemes/*.yml`;
all others are listed in `reference/semantics/registry.yml` for stewardship,
licence and status only. Everything else (distribution links, resolver page,
concept count, definition presence, version) is read from `public/`.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from src.lib.vocabulary_publish import BASE, Scheme, SchemeError, fold

REGISTRY_PATH = "reference/semantics/registry.yml"
DISTRIBUTIONS = (("json", ".json"), ("csv", ".csv"), ("csvw", ".csv-metadata.json"), ("ttl", ".ttl"), ("md", ".md"))
STATUSES = ("draft", "active", "deprecated")
GAP_NO_SKOS = "no SKOS serialisation"
GAP_NO_RESOLVER = "no resolver page"
GAP_NO_CATALOGUE = "no catalogue record"
GAP_NO_DEFINITIONS = "some concepts have no definition"


@dataclass
class VocabConcept:
    uri: str
    notation: str
    name: str
    description: str
    labels: set[str] = field(default_factory=set)  # case-folded labels that resolve to this concept


@dataclass
class Vocab:
    id: str
    scheme_uri: str
    title: str
    version: str | None
    license: str
    steward: str
    status: str
    generated: bool
    concepts: list[VocabConcept]
    scope_note: str = ""

    def resolve(self, value: str) -> VocabConcept | None:
        key = fold(value)
        for c in self.concepts:
            if value == c.uri or key in c.labels:
                return c
        return None

    def by_notation(self, notation: str) -> VocabConcept | None:
        return next((c for c in self.concepts if c.notation == notation), None)


def family_stems(public: Path) -> list[str]:
    """Vocabulary file families under public/vocabularies/ (one per .csv)."""
    return sorted(p.stem for p in (public / "vocabularies").glob("*.csv"))


def _ttl_version(text: str) -> str | None:
    m = re.search(r'owl:versionInfo\s+"([^"]+)"', text)
    return m.group(1) if m else None


def _read_csv_concepts(path: Path) -> list[VocabConcept]:
    out = []
    with path.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            labels = {fold(row["notation"]), fold(row["name"])}
            out.append(VocabConcept(row["uri"], row["notation"], row["name"], row.get("description", ""), labels))
    return out


def load_registry_source(repo: Path) -> dict[str, dict[str, Any]]:
    path = repo / REGISTRY_PATH
    if not path.exists():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    vocabs = raw.get("vocabularies") or {}
    for vid, entry in vocabs.items():
        for key in ("scheme_uri", "title", "license", "steward", "status"):
            if not entry.get(key):
                raise SchemeError(f"registry.yml: vocabulary '{vid}' is missing '{key}'")
        if entry["status"] not in STATUSES:
            raise SchemeError(f"registry.yml: vocabulary '{vid}' status '{entry['status']}' not in {list(STATUSES)}")
    return vocabs


def _dataset_version(public: Path, dataset: str) -> str | None:
    path = public / "catalog" / f"dataset-{dataset}.ttl"
    return _ttl_version(path.read_text(encoding="utf-8")) if path.exists() else None


def load_vocabs(repo: Path, schemes: list[Scheme]) -> dict[str, Vocab]:
    """Every vocabulary, keyed by id. Fails when a file family has no source or a source has no files."""
    public = repo / "public"
    source = load_registry_source(repo)
    by_scheme = {s.id: s for s in schemes}
    overlap = sorted(set(source) & set(by_scheme))
    if overlap:
        raise SchemeError(f"registry.yml lists generated scheme(s): {', '.join(overlap)}")
    stems = set(family_stems(public)) | set(by_scheme)
    unregistered = sorted(stems - set(source) - set(by_scheme))
    if unregistered:
        raise SchemeError("vocabulary file family has no registry entry or scheme source: " + ", ".join(unregistered))
    vocabs: dict[str, Vocab] = {}
    for sid, s in by_scheme.items():
        concepts = [VocabConcept(s.concept_uri(c.notation), c.notation, c.label, c.definition,
                                 {fold(c.notation), fold(c.label), *(fold(x) for x in c.alt_labels + c.hidden_labels)})
                    for c in s.concepts]
        vocabs[sid] = Vocab(sid, s.uri, s.title, s.version, s.license, s.steward, s.status, True, concepts, s.scope_note.strip())
    for vid, entry in sorted(source.items()):
        csv_path = public / "vocabularies" / f"{vid}.csv"
        if not csv_path.exists():
            raise SchemeError(f"registry.yml lists '{vid}' but public/vocabularies/{vid}.csv does not exist")
        ttl = public / "vocabularies" / f"{vid}.ttl"
        version = _ttl_version(ttl.read_text(encoding="utf-8")) if ttl.exists() else None
        if version is None and entry.get("version_from"):
            version = _dataset_version(public, entry["version_from"]["dataset"])
        vocabs[vid] = Vocab(vid, entry["scheme_uri"], entry["title"], version, entry["license"], entry["steward"],
                            entry["status"], False, _read_csv_concepts(csv_path))
    return dict(sorted(vocabs.items()))


def concept_ref(vocabs: dict[str, Vocab], ref: str) -> tuple[Vocab, VocabConcept]:
    """Resolve '<vocab id>:<notation>' to its vocabulary and concept; raises on a dangling reference."""
    vid, _, notation = ref.partition(":")
    vocab = vocabs.get(vid)
    if vocab is None:
        raise SchemeError(f"target '{ref}': no registered vocabulary '{vid}'")
    concept = vocab.by_notation(notation)
    if concept is None:
        raise SchemeError(f"target '{ref}': vocabulary '{vid}' has no concept '{notation}'")
    return vocab, concept


def _catalogued(public: Path, vid: str) -> bool:
    if (public / "catalog" / f"dataset-{vid}.ttl").exists():
        return True
    needle = f"vocabularies/{vid}."
    return any(needle in p.read_text(encoding="utf-8") for p in (public / "catalog").glob("*.ttl"))


def build_registry(repo: Path, vocabs: dict[str, Vocab], bindings: list[dict[str, Any]]) -> dict[str, Any]:
    """The registry.json document: facts computed from files, plus stewardship from the sources."""
    public = repo / "public"
    entries = []
    for vid, v in vocabs.items():
        files = {k: (public / "vocabularies" / f"{vid}{ext}").exists() for k, ext in DISTRIBUTIONS}
        ns_slug = v.scheme_uri.rsplit("/", 1)[-1]
        resolver_url = f"{BASE}/ns/{ns_slug}/" if (public / "ns" / ns_slug / "index.html").exists() else None
        bound = sorted({(b["dataset"], b["field"], b["match_level"]) for b in bindings
                        if b["target"] and b["target"]["vocabulary"] == vid})
        defined = all(c.description.strip() for c in v.concepts)
        gaps = []
        if not files["ttl"]:
            gaps.append(GAP_NO_SKOS)
        if resolver_url is None:
            gaps.append(GAP_NO_RESOLVER)
        if not _catalogued(public, vid):
            gaps.append(GAP_NO_CATALOGUE)
        if not defined:
            gaps.append(GAP_NO_DEFINITIONS)
        entries.append({
            "id": vid, "uri": v.scheme_uri, "title": v.title, "version": v.version, "license": v.license,
            "steward": v.steward, "status": v.status,
            "distributions": {k: (f"{BASE}/vocabularies/{vid}{ext}" if files[k] else None) for k, ext in DISTRIBUTIONS},
            "resolver": resolver_url, "concept_count": len(v.concepts), "all_concepts_defined": defined,
            "bound_fields": [{"dataset": d, "field": f, "match_level": m} for d, f, m in bound],
            "known_gaps": gaps,
        })
    return {"schema_version": 1, "vocabularies": entries}
