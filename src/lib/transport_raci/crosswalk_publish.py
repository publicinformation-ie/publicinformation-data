"""Table rows, JSON and Markdown for the published stage crosswalk.

Every form is ordered by framework, then by the term's place in that framework,
then by link order in the source table. Nothing here names a framework: adding
one means adding rows to the crosswalk tables.
"""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ..public_links import PUBLIC_BASE_URL
from .crosswalk import Crosswalk, CrosswalkLink, ExternalTerm, Framework
from .model import Stage

CROSSWALK_FIELDS = [
    "crosswalk_id", "framework_id", "framework", "edition", "term_id", "term",
    "term_kind", "comparison", "stage_id", "stage", "stage_uri", "source_ref",
    "note",
]
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
NO_EQUIVALENT = "no equivalent"
INTRODUCTION = (
    "Use this page to find our word for a term you know from another framework.")
NOTICE = (
    "The links are analysis by PublicInformation.ie. They compare types of "
    "work. They do not say who is responsible; the matrix answers that.")
# Their term against ours.
COMPARISON_MEANINGS = {
    "same": "The two cover the same thing",
    "wider": "Their term covers more than ours",
    "narrower": "Their term covers less than ours",
    "overlaps": "Each covers something the other does not",
    "none": "We have no equivalent",
}
REVERSE_HEADING = "From our stages to theirs"


def _stage_uri(stage_id: str) -> str:
    return f"{PUBLIC_BASE_URL}/ns/transport-stage#{stage_id}"


def _entries(crosswalk: Crosswalk) -> Iterator[
        tuple[Framework, ExternalTerm, CrosswalkLink]]:
    for framework in crosswalk.frameworks:
        for term in crosswalk.terms_for(framework.framework_id):
            for link in crosswalk.links_for(framework.framework_id, term.term_id):
                yield framework, term, link


def crosswalk_rows(
        crosswalk: Crosswalk, stages: list[Stage]) -> list[list[object]]:
    names = {stage.stage_id: stage.public_name for stage in stages}
    return [
        [f"{framework.framework_id}.{term.term_id}~{link.stage_id or 'none'}",
         framework.framework_id, framework.name, framework.edition,
         term.term_id, term.label, term.kind, link.comparison, link.stage_id,
         names[link.stage_id] if link.stage_id else "",
         _stage_uri(link.stage_id) if link.stage_id else "",
         term.source_ref, link.note]
        for framework, term, link in _entries(crosswalk)
    ]


def crosswalk_json(
        crosswalk: Crosswalk, stages: list[Stage], version: str) -> dict[str, Any]:
    names = {stage.stage_id: stage.public_name for stage in stages}

    def link_object(link: CrosswalkLink) -> dict[str, Any]:
        stage_id = link.stage_id or None
        return {
            "stage_id": stage_id,
            "stage": names[stage_id] if stage_id else None,
            "stage_uri": _stage_uri(stage_id) if stage_id else None,
            "comparison": link.comparison,
            "note": link.note,
        }

    return {
        "dataset": "transport-raci",
        "version": version,
        "license": LICENSE,
        "notice": NOTICE,
        "comparisons": COMPARISON_MEANINGS,
        "frameworks": [
            {
                "framework_id": framework.framework_id,
                "name": framework.name,
                "edition": framework.edition,
                "publisher": framework.publisher,
                "url": framework.url,
                "scope_note": framework.scope_note,
                "checked_on": framework.checked_on,
                "terms": [
                    {
                        "term_id": term.term_id,
                        "label": term.label,
                        "kind": term.kind,
                        "source_ref": term.source_ref,
                        "links": [
                            link_object(link) for link in crosswalk.links_for(
                                framework.framework_id, term.term_id)],
                    }
                    for term in crosswalk.terms_for(framework.framework_id)],
            }
            for framework in crosswalk.frameworks
        ],
    }


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    def line(cells: list[str]) -> str:
        return "| " + " | ".join(cell.replace("|", r"\|") for cell in cells) + " |"

    return [line(header), "|" + "---|" * len(header), *map(line, rows)]


def crosswalk_markdown(crosswalk: Crosswalk, stages: list[Stage]) -> str:
    ordered = sorted(stages, key=lambda stage: stage.sort_order)
    stage_labels = {
        stage.stage_id: f"{stage.stage_id} {stage.public_name}"
        for stage in ordered}
    data = f"{PUBLIC_BASE_URL}/latest/transport-raci/stage-crosswalk"
    lines = [
        "# Stage crosswalk", "", INTRODUCTION, "", NOTICE, "",
        f"The same links are published as [CSV]({data}.csv) and "
        f"[JSON]({data}.json). Our stages are defined in the "
        f"[stage vocabulary]({PUBLIC_BASE_URL}/vocabularies/transport-stage.md).",
        "", "## How to read the comparison", "",
        *_table(["Word", "Meaning"],
                [[word, meaning]
                 for word, meaning in COMPARISON_MEANINGS.items()]),
        "",
    ]
    for framework in crosswalk.frameworks:
        rows = []
        for term in crosswalk.terms_for(framework.framework_id):
            for link in crosswalk.links_for(framework.framework_id, term.term_id):
                rows.append([
                    term.label,
                    stage_labels.get(link.stage_id, NO_EQUIVALENT),
                    link.comparison, link.note])
        lines += [
            f"## If you use the {framework.name}", "",
            f"Edition: {framework.edition}. Publisher: {framework.publisher}. "
            f"[Source]({framework.url}), checked {framework.checked_on}.",
            "", framework.scope_note, "",
            *_table(["Your term", "Our stage", "How they compare", "Note"], rows),
            "",
        ]

    reverse = []
    for stage in ordered:
        cells = [stage_labels[stage.stage_id]]
        for framework in crosswalk.frameworks:
            matches = [
                term.label
                for term in crosswalk.terms_for(framework.framework_id)
                if any(link.stage_id == stage.stage_id
                       for link in crosswalk.links_for(
                           framework.framework_id, term.term_id))]
            cells.append("; ".join(matches) or NO_EQUIVALENT)
        reverse.append(cells)
    lines += [
        f"## {REVERSE_HEADING}", "",
        "Each of our stages, with the terms that match it in each framework. "
        "The tables above say how each one compares.", "",
        *_table(["Our stage",
                 *[framework.name for framework in crosswalk.frameworks]],
                reverse),
        "",
    ]
    return "\n".join(lines)
