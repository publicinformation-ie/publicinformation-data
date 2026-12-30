"""scripts/compare_foi_rows.py: published rows must only ever be added."""
import pytest

from scripts.compare_foi_rows import main
from src.lib import foi_dataset


def row(body, row_id, description="d"):
    return {"public_body_id": body, "row_id": row_id, "request_description": description}


def folder(tmp_path, name, rows):
    path = tmp_path / name
    foi_dataset.write_parts(rows, path)
    return str(path)


def run(tmp_path, old, new):
    return main([folder(tmp_path, "old", old), folder(tmp_path, "new", new)])


BASE = [row(1, "a"), row(2, "b")]


def test_unchanged(tmp_path, capsys):
    assert run(tmp_path, BASE, BASE) == 0
    assert "0 added, 0 changed, 0 removed" in capsys.readouterr().out


def test_added_rows_are_allowed_and_listed_per_file(tmp_path, capsys):
    assert run(tmp_path, BASE, [*BASE, row(3, "c"), row(3, "d")]) == 0
    out = capsys.readouterr().out
    assert "2 added, 0 changed, 0 removed" in out
    assert "3.ndjson: 2 added (new file)" in out


def test_changed_row_fails(tmp_path, capsys):
    assert run(tmp_path, BASE, [row(1, "a", "edited"), row(2, "b")]) == 1
    assert "changed: a" in capsys.readouterr().out


def test_removed_row_fails(tmp_path, capsys):
    assert run(tmp_path, BASE, [row(1, "a")]) == 1
    assert "removed: b" in capsys.readouterr().out


def test_row_moved_to_another_body_is_a_change(tmp_path):
    assert run(tmp_path, BASE, [row(1, "a"), row(1, "b")]) == 1


def test_repeated_row_id_fails(tmp_path, capsys):
    old = folder(tmp_path, "old", BASE)
    new = folder(tmp_path, "new", [*BASE, row(3, "a")])
    assert main([old, new]) == 2
    assert "duplicate row_id a" in capsys.readouterr().err


@pytest.mark.parametrize("missing", [0, 1])
def test_missing_or_empty_folder_fails(tmp_path, missing):
    folders = [folder(tmp_path, "old", BASE), folder(tmp_path, "new", BASE)]
    folders[missing] = str(tmp_path / "nowhere")
    assert main(folders) == 2


def test_compare_allows_only_the_named_added_field(tmp_path, capsys):
    allow = ["--allow-added-field", "log_period"]

    def compare(name, new):
        return main([folder(tmp_path, f"{name}-old", BASE), folder(tmp_path, f"{name}-new", new), *allow])

    gained = {**row(1, "a"), "log_period": "2026"}
    assert compare("alone", [gained, row(2, "b")]) == 0
    assert "1 gained log_period" in capsys.readouterr().out
    assert compare("edited", [{**gained, "request_description": "edited"}, row(2, "b")]) == 1
    assert "changed: a" in capsys.readouterr().out
    assert compare("other", [{**row(1, "a"), "extra": "x"}, row(2, "b")]) == 1


def test_compare_does_not_allow_an_altered_or_lost_field(tmp_path):
    with_period = [{**row(1, "a"), "log_period": "2025"}]
    for name, new in (("altered", [{**row(1, "a"), "log_period": "2026"}]), ("lost", [row(1, "a")])):
        args = [folder(tmp_path, f"{name}-old", with_period), folder(tmp_path, f"{name}-new", new)]
        assert main([*args, "--allow-added-field", "log_period"]) == 1


def test_added_field_fails_without_the_flag(tmp_path):
    assert run(tmp_path, BASE, [{**row(1, "a"), "log_period": "2026"}, row(2, "b")]) == 1
