"""The transport RACI is frozen at 0.17.0: its published files do not change."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FROZEN = json.loads(
    (REPO / "tests/fixtures/transport_raci_frozen.json").read_text(encoding="utf-8")
)
FOLDERS = ("public/latest/transport-raci", "public/v0.17.0/transport-raci")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def test_frozen_files_are_unchanged():
    changed = [p for p, digest in FROZEN.items() if sha256(REPO / p) != digest]
    assert changed == [], "The transport RACI is frozen. See its README."


def test_frozen_set_is_complete():
    for folder in FOLDERS:
        present = {
            p.relative_to(REPO).as_posix()
            for p in (REPO / folder).rglob("*")
            if p.is_file()
        }
        listed = {p for p in FROZEN if p.startswith(folder + "/")}
        assert present == listed, "The transport RACI is frozen. See its README."


def test_readme_says_it_is_frozen():
    for name in ("README.md", "METHODOLOGY.md", "llms.txt"):
        text = (REPO / "public/latest/transport-raci" / name).read_text(encoding="utf-8")
        assert "last open version, 0.17.0" in text, name


def test_llms_index_says_it_is_frozen():
    text = (REPO / "public/llms.txt").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("- [Transport RACI]"))
    assert "last open version, 0.17.0" in line
