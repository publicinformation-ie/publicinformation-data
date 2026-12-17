"""Registry: every published vocabulary file family is accounted for."""
from pathlib import Path

import pytest

from scripts import build_semantics as bs
from src.lib import vocab_registry as vr

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def schemes():
    return bs.load_schemes(REPO, require_review=False)


def test_every_vocabulary_file_family_is_registered_or_generated(schemes):
    known = set(vr.load_registry_source(REPO)) | {s.id for s in schemes}
    stems = set(vr.family_stems(REPO / "public"))
    assert stems <= known, f"unregistered vocabulary files: {sorted(stems - known)}"
    assert known <= stems, f"registered but no files: {sorted(known - stems)}"


def test_unregistered_family_fails(schemes, tmp_path):
    (tmp_path / "public/vocabularies").mkdir(parents=True)
    (tmp_path / "public/vocabularies/stray.csv").write_text("uri,notation,name,description\n", encoding="utf-8")
    (tmp_path / "reference/semantics").mkdir(parents=True)
    (tmp_path / "reference/semantics/registry.yml").write_text("vocabularies: {}\n", encoding="utf-8")
    with pytest.raises(Exception, match="stray"):
        vr.load_vocabs(tmp_path, [])
