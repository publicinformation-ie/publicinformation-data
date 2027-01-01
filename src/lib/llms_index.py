"""The generated `public/llms.txt`: one entry point for LLM agents (llms.txt Markdown format)."""
from __future__ import annotations

import json
import re
from pathlib import Path

HOST = "https://data.publicinformation.ie/"
LINK = re.compile(r"\]\(([^)\s]+)\)")

SUMMARY = (
    "PublicInformation.ie publishes open data about Irish public bodies: FOI disclosure logs, council motions, "
    "SPC meetings, active-travel allocations, public body actions, staff numbers and transport responsibilities. "
    "Read these four rules before you analyse any dataset."
)
RULES = [
    ("Coverage is partial.", "Most datasets cover only the bodies and years that were found and processed. "
     "Check the `coverage` block of each dataset in [status.json]({host}status.json) before you read a count as a national total."),
    ("Absence is not zero.", "A blank, a held row or a withheld row is not a zero or a \"no\". "
     "Read the [missingness vocabulary]({host}vocabularies/missingness.md) and exclude those states from rates."),
    ("The same field name can mean different things.", "A `status` in motions is not a `status` in actions. "
     "Read the [glossary]({host}vocabularies/glossary.md) before you compare or pool fields across datasets."),
    ("Compute figures with the published definitions.", "Use the formulas, filters and caveats in "
     "[metrics.json]({host}semantics/metrics.json) so a figure can be checked against one documented method."),
]


def _exists(repo: Path, rel: str) -> bool:
    return (repo / "public" / rel).is_file()


def build_llms(repo: Path, bound: set[str], measured: set[str]) -> str:
    """`bound` and `measured` are the dataset ids that have bindings and metrics (from the documents being generated)."""
    public = repo / "public"
    datasets = json.loads((public / "status.json").read_text(encoding="utf-8"))["datasets"]
    lines = ["# PublicInformation.ie open data", "", f"> {SUMMARY}", ""]
    for i, (head, body) in enumerate(RULES, 1):
        lines.append(f"{i}. {head} {body.format(host=HOST)}")
    lines += ["", "## Start here", "",
              f"- [status.json]({HOST}status.json): freshness, size, pipeline state, errors, coverage and known limitations of every dataset",
              f"- [Vocabulary registry]({HOST}vocabularies/registry.json): every published vocabulary, its steward, status and known gaps",
              f"- [Glossary]({HOST}vocabularies/glossary.md): every term with its definition and URI, and fields whose meaning differs between datasets",
              f"- [Bindings]({HOST}semantics/bindings.json): which dataset fields and values map to which vocabulary concept, with match level and caveat",
              f"- [Metric definitions]({HOST}semantics/metrics.json): declarative formulas with worked examples",
              "", "## Datasets", ""]
    for d in datasets:
        i = d["id"]
        parts = []
        for label, rel, cond in (
            ("schema", f"schemas/{i}.schema.json", True),
            ("catalogue record", f"catalog/dataset-{i}.ttl", True),
            ("bindings", "semantics/bindings.json", i in bound),
            ("metrics", "semantics/metrics.json", i in measured),
            ("error summary", f"status-errors/{i}.json", bool(d["errors"].get("summary_url"))),
        ):
            if cond and (rel.startswith("semantics/") or _exists(repo, rel)):
                parts.append(f"[{label}]({HOST}{rel})")
        readme = f"latest/{i}/README.md"
        head = f"[{d['title']}]({HOST}{readme})" if _exists(repo, readme) else d["title"]
        line = f"- {head}: `{i}`" + (". " + ", ".join(parts) if parts else "")
        frozen = [k["title"] for k in d.get("known_limitations", []) if k["title"].startswith("Frozen dataset.")]
        lines.append(". ".join([line, *frozen]))
    lines += ["", "## Vocabularies", "",
              f"- [Vocabulary registry]({HOST}vocabularies/registry.json): lists every vocabulary with links to its Turtle, JSON, CSV and resolver page", ""]
    return "\n".join(lines)


def broken_links(repo: Path, text: str) -> list[str]:
    """Links in the index that match no file in public/."""
    out = []
    for url in LINK.findall(text):
        rel = url[len(HOST):] if url.startswith(HOST) else url
        if "://" in rel:
            continue
        if not (repo / "public" / rel).is_file():
            out.append(url)
    return out
