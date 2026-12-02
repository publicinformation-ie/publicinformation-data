"""CI guard: the committed public/status.json must match the files in public/."""
from pathlib import Path

from scripts.build_status import main, verify_status, write_status
from tests.test_build_status import NOW, SINGLE, add_file, tmp_repo, write_spec  # noqa: F401

REPO = Path(__file__).resolve().parents[1]


def test_published_status_matches_public_files():
    problems = verify_status(REPO)
    assert problems == [], (
        "public/status.json is stale; run: uv run python scripts/build_status.py\n" + "\n".join(problems)
    )


def test_verify_status_clean_after_write(tmp_repo):
    write_status(tmp_repo, NOW)
    assert verify_status(tmp_repo) == []


def test_verify_status_flags_added_file(tmp_repo):
    write_status(tmp_repo, NOW)
    add_file(tmp_repo, "latest/ds/extra.csv", "x\n")
    problems = verify_status(tmp_repo)
    assert len(problems) == 1 and "ds" in problems[0]


def test_verify_status_flags_changed_file(tmp_repo):
    write_status(tmp_repo, NOW)
    add_file(tmp_repo, "latest/ds/ds.csv", "id,d\n1,2026-11-08\n")
    assert len(verify_status(tmp_repo)) == 1


def test_verify_status_flags_missing_and_extra_dataset(tmp_repo):
    write_status(tmp_repo, NOW)
    add_file(tmp_repo, "latest/other/o.csv")
    write_spec(tmp_repo, SINGLE.replace("id: ds", "id: other").replace("latest/ds/", "latest/other/"))
    problems = verify_status(tmp_repo)
    assert any("other: missing" in p for p in problems) and any("ds: in status.json" in p for p in problems)


def test_verify_status_flags_absent_file(tmp_path):
    write_spec(tmp_path, SINGLE)
    assert verify_status(tmp_path) == ["public/status.json does not exist"]


def test_check_flag_returns_1_when_stale(tmp_repo, monkeypatch, capsys):
    from scripts import build_status as bs
    write_status(tmp_repo, NOW)
    add_file(tmp_repo, "latest/ds/extra.csv", "x\n")
    monkeypatch.setattr(bs, "REPO_ROOT", tmp_repo)
    assert main(["--check"]) == 1 and "ds" in capsys.readouterr().err
