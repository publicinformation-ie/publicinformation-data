"""Tests for the COFOG level 4 extension naming pattern."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from src.lib.cofog_l4 import (
    EXTENSION_PREFIX,
    TRANSPORT_SUBJECT,
    check_subject,
    extension_namespace,
    term_uri,
)

REPO = Path(__file__).resolve().parents[1]
GROUPINGS = REPO / "reference" / "cofog-l4" / "transport_groupings.csv"
PUBLISHED = REPO / "public" / "vocabularies" / "cofog-1999-x-transport.json"


def test_namespace_shape() -> None:
    assert extension_namespace("transport") == (
        "https://data.publicinformation.ie/ns/cofog-1999-x-transport")
    assert EXTENSION_PREFIX == "cofog-1999-x-"


def test_dotted_term_uri() -> None:
    assert term_uri(TRANSPORT_SUBJECT, "04.5.1.1") == (
        "https://data.publicinformation.ie/ns/cofog-1999-x-transport#04.5.1.1")


def test_unanchored_term_uri() -> None:
    assert term_uri("transport", "x-none").endswith("#x-none")


@pytest.mark.parametrize("subject", ["451", "Transport", "x transport",
                                     "transport_", "-transport", ""])
def test_refused_subjects(subject: str) -> None:
    with pytest.raises(ValueError):
        check_subject(subject)


@pytest.mark.parametrize("subject", ["transport", "active-travel", "road-2"])
def test_accepted_subjects(subject: str) -> None:
    assert check_subject(subject) == subject


def test_a_coded_subject_is_refused_by_the_uri_helpers() -> None:
    with pytest.raises(ValueError, match="COFOG code"):
        term_uri("451", "04.5.1.1")


def test_every_grouping_is_a_published_term() -> None:
    with GROUPINGS.open(encoding="utf-8", newline="") as handle:
        groupings = list(csv.DictReader(handle))
    assert len(groupings) == 31
    payload = json.loads(PUBLISHED.read_text(encoding="utf-8"))
    published = {concept["uri"] for concept in payload["concepts"]}
    for grouping in groupings:
        uri = term_uri(TRANSPORT_SUBJECT, grouping["l4_code"])
        assert uri in published, grouping["grouping_id"]
