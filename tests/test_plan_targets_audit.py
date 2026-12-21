"""Read-only audit of published Plan target/KPI tables and glossaries."""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO_ROOT / "scripts")]

import audit_plan_targets_glossary as audit  # noqa: E402

BASELINE = REPO_ROOT / "docs" / "analysis" / "2026-12-plan-targets-glossary-baseline.md"


def test_the_committed_baseline_matches_the_published_plan_corpus():
    assert BASELINE.is_file()
    text = audit.render_baseline()
    assert BASELINE.read_text(encoding="utf-8") == text


def test_baseline_names_the_review_tables_and_examples():
    text = BASELINE.read_text(encoding="utf-8")
    for name in ("Table 14.5", "Table 14.6", "Table 15.5", "280,0006"):
        assert name in text
    for slug in ("climate-action-plan-2024", "climate-action-plan-2025",
                 "climate-action-plan-2026-2027"):
        assert f"`{slug}`" in text
    assert "Glossary of Acronyms" in text
    # CAP26/27 target/KPI candidates are explicitly listed.
    assert "CAP26/27 target/KPI tables:" in text
    assert "chapter-5-electricity p43" in text
    assert "chapter-9-agriculture-and-the-marine p85" in text


def test_every_scanned_table_is_classified_candidate_or_skipped_with_reason():
    editions = audit.published_plan_editions()
    assert [e.slug for e in editions] == [
        "climate-action-plan-2024", "climate-action-plan-2025",
        "climate-action-plan-2026-2027"]
    for edition in editions:
        tables = audit.classify_tables(edition)
        assert tables, f"no tables scanned for {edition.slug}"
        for table in tables:
            assert table["classification"] in {"candidate", "skipped"}
            assert table["reason"]
    # All three reviewed CAP24 table captions are candidates.
    cap24 = [t for edition in editions if edition.slug == "climate-action-plan-2024"
             for t in audit.classify_tables(edition)]
    candidates = [t["caption"] for t in cap24 if t["classification"] == "candidate"]
    for caption in ("Table 14.5", "Table 14.6", "Table 15.5"):
        assert any(c.startswith(caption) for c in candidates)


def test_missing_archive_names_the_build_script(tmp_path):
    with pytest.raises(FileNotFoundError) as exc:
        audit._bundle_section_html("missing-doc", "sections/ch/s.html", tmp_path)
    message = str(exc.value)
    assert "missing-doc" in message
    assert "scripts/build_document_bundles.py" in message
