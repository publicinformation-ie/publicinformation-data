"""Loader for policy_areas.yml: the one policy area of each policy with a document.

The areas themselves are the `policy-area` vocabulary in
reference/semantics/schemes/. Like documents.py, any bad value is
process-fatal: the area is published with every document of the policy.
"""
import csv
from pathlib import Path

import yaml

from lib import vocabulary_publish
from lib.vocabulary_publish import cofog_uri, load_scheme
from policies import load_policies

# Found from src/lib, not from this file: tests run a copy of the pipeline
# directory outside the repository.
REPO_ROOT = Path(vocabulary_publish.__file__).resolve().parents[2]
AREAS_PATH = Path(__file__).parent / "policy_areas.yml"
SCHEME_PATH = REPO_ROOT / "reference" / "semantics" / "schemes" / "policy-area.yml"
COFOG_PATH = REPO_ROOT / "public" / "vocabularies" / "cofog-1999.csv"


def load_vocabulary(scheme_path=SCHEME_PATH, cofog_path=COFOG_PATH) -> dict:
    """notation -> {notation, label, uri, status, replaced_by, cofog}.

    `cofog` carries each mapped code's official title from the published
    COFOG vocabulary (needs `git lfs pull`)."""
    with Path(cofog_path).open(encoding="utf-8", newline="") as handle:
        titles = {row["notation"]: row["name"] for row in csv.DictReader(handle)
                  if row.get("notation")}
    scheme = load_scheme(Path(scheme_path), cofog_codes=set(titles))
    return {c.notation: {
        "notation": c.notation,
        "label": c.label,
        "uri": scheme.concept_uri(c.notation),
        "status": c.status,
        "replaced_by": list(c.replaced_by),
        "cofog": [{"notation": code, "label": titles[code], "uri": cofog_uri(code)}
                  for code in c.cofog],
    } for c in scheme.concepts}


class _UniqueKeyLoader(yaml.SafeLoader):
    """A repeated key is an error: PyYAML would silently keep the last one."""


def _unique_mapping(loader, node):
    keys = [loader.construct_object(key) for key, _ in node.value]
    repeated = sorted({str(k) for k in keys if keys.count(k) > 1})
    if repeated:
        raise ValueError(f"policy_areas: policy listed twice: {', '.join(repeated)}")
    return loader.construct_mapping(node)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def load_policy_areas(path=AREAS_PATH, *, vocabulary: dict | None = None,
                      policy_ids: set | None = None) -> dict:
    """policy_id -> active area notation."""
    vocabulary = load_vocabulary() if vocabulary is None else vocabulary
    if policy_ids is None:
        policy_ids = {p["policy_id"] for p in load_policies()}
    data = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    if not isinstance(data, dict) or not data:
        raise ValueError(f"{path} must be a non-empty mapping of policy_id: area")
    for policy_id, area in data.items():
        where = f"{path} policy {policy_id!r}"
        if policy_id not in policy_ids:
            raise ValueError(f"{where} is not a policy_id in any input_plans_<domain>.md inventory")
        concept = vocabulary.get(area) if isinstance(area, str) else None
        if concept is None:
            raise ValueError(f"{where} has unknown area {area!r}")
        if concept["status"] != "active":
            successors = ", ".join(concept["replaced_by"]) or "none named"
            raise ValueError(
                f"{where} has area {area!r}, which is {concept['status']} "
                f"(deprecated areas cannot be assigned); successors: {successors}")
    return data
