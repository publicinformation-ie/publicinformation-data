"""Build the curated series-level term-aliases.json."""
from __future__ import annotations

import json
import re


def _edition_rank(doc_slug: str, editions: list[dict]) -> tuple:
    by_slug = {e["doc_slug"]: e for e in editions}
    record = by_slug.get(doc_slug) or {}
    date = record.get("published_date")
    if not isinstance(date, str) or not date:
        match = re.search(r"(20\d{2})", doc_slug)
        date = f"{match.group(1)}-01-01" if match else "9999-12-31"
    return (date, doc_slug)


def build_term_aliases(config: dict, editions: list[dict],
                       contract_version: str, series: str = "climate-action-plan") -> dict:
    """Return the deterministic `term-aliases.json` content.

    `editions` are the mapped Plan edition records (`doc_slug`, optional
    `published_date`). Alias order is the curated file order; each alias's
    terms are sorted oldest first by edition `published_date`.
    """
    aliases = []
    for alias in config.get("aliases", []):
        kind = alias["kind"]
        metric_key = alias.get("metric_key")
        if kind == "metric" and not metric_key:
            raise ValueError(f"term alias {alias['key']!r} is metric without metric_key")
        if kind == "term" and metric_key is not None:
            raise ValueError(f"term alias {alias['key']!r} is term with non-null metric_key")
        indexed = list(enumerate(alias["terms"]))
        indexed.sort(key=lambda pair: (_edition_rank(pair[1]["doc_slug"], editions),
                                       pair[0]))
        aliases.append({
            "key": alias["key"],
            "kind": kind,
            "metric_key": metric_key,
            "terms": [
                {"doc_slug": term["doc_slug"], "term": term["term"],
                 "note": term.get("note", "")}
                for _i, term in indexed
            ],
        })
    return {
        "series": series,
        "contract_version": contract_version,
        "reviewed_on": config["reviewed_on"],
        "aliases": aliases,
    }


def render_term_aliases(content: dict) -> bytes:
    return (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
