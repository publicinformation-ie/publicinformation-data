"""Tests for the COFOG level 4 extension naming pattern."""
from __future__ import annotations

import pytest

from src.lib.cofog_l4 import (
    EXTENSION_PREFIX,
    TRANSPORT_SUBJECT,
    check_subject,
    extension_namespace,
    term_uri,
)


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


def test_the_raci_generator_computes_the_same_term_uris() -> None:
    from scripts.build_transport_raci import l4_uri
    from src.lib.transport_raci import load_master
    from src.lib.transport_raci.model import MASTER_DIR

    master = load_master(MASTER_DIR)
    assert len(master.groupings) == 31
    for grouping in master.groupings:
        expected = (
            "https://data.publicinformation.ie/ns/cofog-1999-x-transport"
            f"#{grouping.l4_code}")
        assert l4_uri(grouping) == expected, grouping.grouping_id
