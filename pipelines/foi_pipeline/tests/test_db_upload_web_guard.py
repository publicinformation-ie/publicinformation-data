"""db_upload must not write to a database that publicinformation-web manages.

These tests run main() on temporary SQLite files. The remote cases replace
requests.post, so nothing here uses the network.
"""
import json
import shutil
import sqlite3
import sys
from unittest.mock import Mock

import pytest

import steps.db_upload.process as db_upload
from tests.test_db_upload import (
    REPO_ROOT,
    make_body,
    make_cso_output,
    make_disclosure_files,
    make_export_status,
    make_foi_disclosures,
    make_topics,
)

TABLES = ("public_bodies", "disclosure_files", "foi_disclosures",
          "topics", "topic_keywords", "topic_disclosures")

FILL_ALL_SIX_TABLES = """
INSERT INTO public_bodies (public_body_id, public_body_name, public_body_url, public_body_category)
  VALUES (77, 'Live Body', 'https://live.ie', 'Agency');
INSERT INTO disclosure_files (id, public_body_id, document_url, source_page_url, file_type)
  VALUES (5, 77, 'https://live.ie/log.pdf', 'https://live.ie/foi', 'pdf');
INSERT INTO foi_disclosures (id, public_body_id, name, file_url, file_type)
  VALUES (9, 77, 'Live request', 'https://live.ie/log.pdf', 'pdf');
INSERT INTO topics (slug, label, match_count) VALUES ('live', 'Live', 1);
INSERT INTO topic_keywords (topic_slug, keyword) VALUES ('live', 'word');
INSERT INTO topic_disclosures (topic_slug, foi_disclosure_id) VALUES ('live', 9);
"""


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A minimal repo tree holding every file main() reads."""
    root = tmp_path / "repo"
    steps = root / "pipelines" / "foi_pipeline" / "steps"
    disclosures = make_foi_disclosures()
    outputs = {
        steps / "export_status": make_export_status([make_body(1)]),
        steps / "find_disclosure_files": make_disclosure_files(),
        steps / "extract_disclosures_deduplicate": disclosures,
        steps / "generate_topics": make_topics(disclosures),
        root / "pipelines" / "cso_pipeline" / "steps" / "resolve_website_urls": make_cso_output(),
    }
    for directory, data in outputs.items():
        directory.mkdir(parents=True)
        (directory / "output.json").write_text(json.dumps(data), encoding="utf-8")
    (steps / "db_upload").mkdir()
    (root / "public").mkdir()
    shutil.copy(REPO_ROOT / "public" / "schema.sql", root / "public" / "schema.sql")
    monkeypatch.setattr(db_upload, "__file__", str(steps / "db_upload" / "process.py"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_AUTH_TOKEN", raising=False)
    return root


@pytest.fixture
def run(repo, monkeypatch):
    def _run(url, force=True):
        monkeypatch.setenv("DATABASE_URL", url)
        argv = ["process.py", "--input", "unused", "--output", str(output_path(repo))]
        monkeypatch.setattr(sys, "argv", argv + (["--force"] if force else []))
        db_upload.main()
    return _run


def output_path(repo):
    return repo / "pipelines" / "foi_pipeline" / "steps" / "db_upload" / "output.json"


def make_db(path, *, page_id):
    conn = sqlite3.connect(path)
    conn.executescript((REPO_ROOT / "public" / "schema.sql").read_text(encoding="utf-8"))
    if page_id:
        conn.execute("ALTER TABLE foi_disclosures ADD COLUMN page_id TEXT")
    conn.executescript(FILL_ALL_SIX_TABLES)
    if page_id:
        conn.execute("UPDATE foi_disclosures SET page_id = 'abc123'")
    conn.commit()
    conn.close()


def dump(path):
    """The whole database as SQL: every table definition and every row."""
    conn = sqlite3.connect(path)
    try:
        return list(conn.iterdump())
    finally:
        conn.close()


def counts(path):
    conn = sqlite3.connect(path)
    try:
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    finally:
        conn.close()


UPLOADED = {"public_bodies": 2, "disclosure_files": 2, "foi_disclosures": 2,
            "topics": 1, "topic_keywords": 2, "topic_disclosures": 2}


# --- a database the web repo manages ---

@pytest.mark.parametrize("force", [True, False])
def test_refuses_web_managed_database_and_changes_nothing(repo, run, tmp_path, force):
    path = tmp_path / "web.db"
    make_db(path, page_id=True)
    before = dump(path)
    assert set(counts(path).values()) == {1}  # all six tables hold a row to lose

    with pytest.raises(SystemExit) as exc:
        run(f"file:{path}", force=force)

    assert exc.value.code not in (0, None)
    assert dump(path) == before
    assert not output_path(repo).exists()  # a refused step must stay stale


def test_refusal_says_who_owns_the_database_and_how_to_update_it(run, tmp_path):
    path = tmp_path / "web.db"
    make_db(path, page_id=True)
    with pytest.raises(SystemExit) as exc:
        run(f"file:{path}")
    message = str(exc.value.code)
    assert "publicinformation-web" in message
    assert "bash scripts/deploy-local.sh" in message
    assert "publish" in message.lower()


# --- databases db_upload may still fill ---

def test_replaces_rows_in_database_without_page_id(repo, run, tmp_path):
    path = tmp_path / "local.db"
    make_db(path, page_id=False)
    run(f"file:{path}")
    assert counts(path) == UPLOADED
    assert not any("Live request" in line for line in dump(path))
    assert output_path(repo).exists()


def test_fills_empty_new_database(repo, run, tmp_path):
    path = tmp_path / "new.db"
    run(f"file:{path}")
    assert counts(path) == UPLOADED
    assert output_path(repo).exists()


# --- the check itself fails ---

def test_unreadable_database_is_left_alone(repo, run, tmp_path):
    path = tmp_path / "broken.db"
    path.write_bytes(b"this is not a SQLite database" * 100)
    before = path.read_bytes()
    with pytest.raises(SystemExit) as exc:
        run(f"file:{path}")
    assert "nothing was written" in str(exc.value.code).lower()
    assert path.read_bytes() == before
    assert not output_path(repo).exists()


def libsql_rows(cols, rows):
    """A libSQL HTTP v2 reply to one SELECT."""
    reply = Mock()
    reply.json.return_value = {"results": [{"type": "ok", "response": {"result": {
        "cols": [{"name": c} for c in cols],
        "rows": [[{"type": "text", "value": v} for v in row] for row in rows],
    }}}]}
    return reply


def sent_sql(post):
    return [r["stmt"]["sql"] for call in post.call_args_list for r in call.kwargs["json"]["requests"]]


def assert_only_reads(post):
    assert sent_sql(post)
    assert all(sql.startswith(("SELECT", "PRAGMA")) for sql in sent_sql(post))


def permission_error():
    reply = Mock()
    reply.raise_for_status.side_effect = RuntimeError("401 Unauthorized")
    return reply


@pytest.mark.parametrize("replies", [
    pytest.param([ConnectionError("no route to host")], id="network"),
    pytest.param([permission_error()], id="permission"),
    pytest.param([libsql_rows(["name"], [["foi_disclosures"]]), ConnectionError("dropped")],
                 id="second-query-fails"),
    pytest.param([libsql_rows(["name"], [["foi_disclosures"]]), libsql_rows(["name"], [])],
                 id="table-exists-but-no-columns-reported"),
])
def test_failed_remote_check_sends_no_write(repo, run, monkeypatch, replies):
    # Any request after the listed replies succeeds, so a write would be recorded.
    pending = list(replies)

    def answer(*args, **kwargs):
        reply = pending.pop(0) if pending else libsql_rows([], [])
        if isinstance(reply, Exception):
            raise reply
        return reply

    post = Mock(side_effect=answer)
    monkeypatch.setattr("lib.db_client.requests.post", post)
    with pytest.raises(SystemExit) as exc:
        run("libsql://example.invalid")
    assert "nothing was written" in str(exc.value.code).lower()
    assert_only_reads(post)
    assert not output_path(repo).exists()


def test_refuses_remote_web_managed_database_without_sending_a_write(run, monkeypatch):
    post = Mock(side_effect=[
        libsql_rows(["name"], [["foi_disclosures"]]),
        libsql_rows(["name"], [["id"], ["page_id"]]),
    ])
    monkeypatch.setattr("lib.db_client.requests.post", post)
    with pytest.raises(SystemExit) as exc:
        run("libsql://example.invalid")
    assert "publicinformation-web" in str(exc.value.code)
    assert_only_reads(post)
