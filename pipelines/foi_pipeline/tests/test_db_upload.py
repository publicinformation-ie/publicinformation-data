import json
import pytest
from pathlib import Path
from lib.db_client import DbClient

# Find repo root (location-independent — works before and after directory move)
_HERE = Path(__file__).parent
_REPO_ROOT = _HERE
_prev = None
while not (_REPO_ROOT / ".git").exists():
    if _prev == _REPO_ROOT:
        raise RuntimeError(f"Could not find .git root starting from {_HERE}")
    _prev = _REPO_ROOT
    _REPO_ROOT = _REPO_ROOT.parent
REPO_ROOT = _REPO_ROOT

# --- helpers ---

def make_body(public_body_id=1):
    return {
        "public_body_id": public_body_id,
        "public_body_name": f"Body {public_body_id}",
        "public_body_url": f"https://body{public_body_id}.ie",
        "public_body_category": "Government Department",
        "status": {
            "website_url": {"url": f"https://body{public_body_id}.ie", "status": "success", "verified": False},
            "foi_page": {"url": f"https://body{public_body_id}.ie/foi", "status": "success", "verified": True},
            "foi_email": {"email": f"foi@body{public_body_id}.ie", "status": "success", "verified": False},
            "disclosures_page": {"url": None, "status": "failed", "verified": False},
            "disclosure_files": {"total": 2, "valid": 2, "failed": 0, "status": "success"},
            "foi_requests": {"valid": 5, "errors": 0, "status": "success"},
        },
    }


def make_export_status(bodies=None):
    bodies = bodies or [make_body(1)]
    return {
        "metadata": {"step": "export_status", "completed_at": "2026-05-27T10:00:00+00:00"},
        "public_bodies": bodies,
    }


def make_disclosure_files(public_body_id=1, count=2):
    return {
        "results": [
            {
                "public_body_id": public_body_id,
                "name": f"disclosure page {i}",
                "disclosure_page_url": f"https://body{public_body_id}.ie/disclosures",
                "file_url": f"https://body{public_body_id}.ie/doc{i}.pdf",
                "file_type": "pdf",
            }
            for i in range(count)
        ]
    }


def make_foi_disclosures(public_body_id=1, count=2):
    return {
        "results": [
            {
                "public_body_id": public_body_id,
                "name": f"FOI Request {i}",
                "file_url": f"https://body{public_body_id}.ie/foi{i}.pdf",
                "file_type": "pdf",
                "foi_reference_id": f"REF-{i}",
                "decision_date": f"2026-01-0{i+1}",
                "requester_type": "journalist",
                "decision_status": "granted",
                "review_status": None,
                "related_request": None,
                "request_description": f"Request about topic {i}",
            }
            for i in range(count)
        ]
    }


def make_topics(disclosures_data):
    disclosures = disclosures_data["results"]
    return {
        "metadata": {"step": "generate_topics", "completed_at": "2026-05-27T10:01:00+00:00"},
        "results": [
            {
                "slug": "housing",
                "label": "Housing",
                "keywords": ["housing", "accommodation"],
                "match_count": len(disclosures),
                "disclosures": disclosures,
            }
        ],
    }


def make_cso_body(public_body_id=1001):
    return {
        "public_body_id": public_body_id,
        "name": f"CSO Body {public_body_id}",
        "parent_name": None,
        "parent_id": None,
        "sector": "S13",
        "legal_status": "Non-Commercial State Body",
        "government_department": "Department of Finance",
        "government_department_id": None,
        "nace_code": "84.11",
        "cro": None,
        "data_vintage": 2025,
        "official_website_url": None,
    }


def make_cso_output(bodies=None):
    return {
        "metadata": {"step": "resolve_website_urls", "completed_at": "2026-06-15T10:00:00+00:00"},
        "results": bodies if bodies is not None else [make_cso_body()],
    }


def make_cso_body_normalized(public_body_id=2001):
    return {
        "public_body_id": public_body_id,
        "name": f"CSO Body {public_body_id}",
        "parent_name": None,
        "parent_id": None,
        "sector": "S11",
        "legal_status": "Commercial Financial Corporation under the aegis of Department",
        "government_department": None,
        "government_department_id": None,
        "nace_code": "F4110",
        "cro": None,
        "data_vintage": 2025,
        "official_website_url": None,
        # normalized fields
        "is_commercial": True,
        "is_financial": True,
        "aegis": "Department",
        "legal_entity_type": "Corporation",
        "nace_section": "F",
        "nace_division": "41",
        "nace_group": "411",
        "nace_class": "4110",
        "nace_section_name": "Construction",
        "nace_class_name": "Development of building projects",
    }


@pytest.fixture
def steps_dir(tmp_path):
    """Create a minimal fake steps directory tree."""
    disclosures = make_foi_disclosures(public_body_id=1, count=2)
    step_data = {
        "export_status": make_export_status([make_body(1)]),
        "find_disclosure_files": make_disclosure_files(public_body_id=1, count=2),
        "extract_disclosures_canonicalize": disclosures,
        "extract_disclosures_deduplicate": disclosures,
        "generate_topics": make_topics(disclosures),
    }
    for step_name, data in step_data.items():
        step_dir = tmp_path / step_name
        step_dir.mkdir()
        (step_dir / "output.json").write_text(json.dumps(data), encoding="utf-8")
    return tmp_path


@pytest.fixture
def db():
    from steps.db_upload.process import apply_schema_migrations
    schema_sql = (REPO_ROOT / "public" / "schema.sql").read_text(encoding="utf-8")
    client = DbClient(":memory:")
    client.executescript(schema_sql)
    apply_schema_migrations(client)
    yield client
    client.close()


# Import upload functions after fixtures are defined
from steps.db_upload.process import (
    upload_public_bodies,
    upload_disclosure_files,
    upload_foi_disclosures,
    upload_topics,
    clear_pipeline_tables,
)


def test_upload_cso_bodies_writes_normalized_fields(tmp_path):
    db_path = tmp_path / "test.db"
    schema_sql = (REPO_ROOT / "public" / "schema.sql").read_text(encoding="utf-8")
    db = DbClient(str(db_path), "")
    try:
        db.executescript(schema_sql)
        from steps.db_upload.process import apply_schema_migrations, upload_cso_bodies
        apply_schema_migrations(db)

        cso_path = tmp_path / "cso_output.json"
        cso_path.write_text(json.dumps({
            "results": [make_cso_body_normalized(2001)]
        }))

        n = upload_cso_bodies(db, cso_path, {})
        assert n == 1

        rows = db.execute("SELECT * FROM public_bodies WHERE public_body_id = 2001")
        assert len(rows) == 1
        row = rows[0]
        assert row["is_commercial"] == 1
        assert row["is_financial"] == 1
        assert row["aegis"] == "Department"
        assert row["legal_entity_type"] == "Corporation"
        assert row["nace_section"] == "F"
        assert row["nace_division"] == "41"
        assert row["nace_group"] == "411"
        assert row["nace_class"] == "4110"
        assert row["nace_section_name"] == "Construction"
        assert row["nace_class_name"] == "Development of building projects"
    finally:
        db.close()


def test_upload_public_bodies_writes_normalized_fields_from_cso_lookup(tmp_path):
    db_path = tmp_path / "test.db"
    schema_sql = (REPO_ROOT / "public" / "schema.sql").read_text(encoding="utf-8")
    db = DbClient(str(db_path), "")
    try:
        db.executescript(schema_sql)
        from steps.db_upload.process import apply_schema_migrations, upload_public_bodies
        apply_schema_migrations(db)

        # FOI body whose CSO entry has normalized fields
        foi_body = make_body(public_body_id=1)
        export_data = make_export_status([foi_body])
        steps_dir = tmp_path / "steps"
        (steps_dir / "export_status").mkdir(parents=True)
        (steps_dir / "export_status" / "output.json").write_text(json.dumps(export_data))

        # CSO lookup with normalized fields for body 1
        cso_lookup = {
            1: {
                **make_cso_body_normalized(public_body_id=1),
            }
        }
        n = upload_public_bodies(db, steps_dir, cso_lookup, {})
        assert n == 1

        rows = db.execute("SELECT * FROM public_bodies WHERE public_body_id = 1")
        row = rows[0]
        assert row["is_commercial"] == 1
        assert row["nace_section"] == "F"
        assert row["nace_class_name"] == "Development of building projects"
    finally:
        db.close()


class TestApplySchemaMigrations:
    def test_cso_columns_added_by_migration(self):
        """Verify migrations add the original CSO columns to a database with the old schema."""
        from lib.db_client import DbClient
        from steps.db_upload.process import apply_schema_migrations

        old_schema = """
        CREATE TABLE IF NOT EXISTS public_bodies (
          public_body_id INTEGER PRIMARY KEY,
          public_body_name TEXT NOT NULL,
          public_body_url TEXT NOT NULL,
          public_body_category TEXT NOT NULL,
          pipeline_step TEXT,
          pipeline_completed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS foi_disclosures (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          public_body_id INTEGER NOT NULL,
          name TEXT NOT NULL,
          file_url TEXT NOT NULL,
          file_type TEXT NOT NULL
        );
        """
        db = DbClient(":memory:")
        db.executescript(old_schema)
        apply_schema_migrations(db)

        rows = db.execute("PRAGMA table_info(public_bodies)")
        cols = {r["name"] for r in rows}
        for col in ["parent_id", "parent_name", "sector", "legal_status",
                    "government_department", "government_department_id",
                    "nace_code", "cro", "data_vintage"]:
            assert col in cols, f"Missing column: {col}"
        db.close()

    def test_migrations_idempotent(self, db):
        """Running migrations twice must not raise."""
        from steps.db_upload.process import apply_schema_migrations
        apply_schema_migrations(db)  # first call (columns already in schema.sql)
        apply_schema_migrations(db)  # second call — must silently no-op

    def test_apply_schema_migrations_adds_cso_normalized_columns(self):
        """The 10 new normalized CSO columns must be added by apply_schema_migrations."""
        from pathlib import Path
        import tempfile
        from lib.db_client import DbClient
        from steps.db_upload.process import apply_schema_migrations

        with tempfile.TemporaryDirectory() as tmp_path_str:
            tmp_path = Path(tmp_path_str)
            db_path = tmp_path / "test.db"
            schema_sql = (REPO_ROOT / "public" / "schema.sql").read_text(encoding="utf-8")
            db = DbClient(str(db_path), "")
            try:
                db.executescript(schema_sql)
                apply_schema_migrations(db)
                # Verify each new column exists by querying table_info
                cols = {row["name"] for row in db.execute("PRAGMA table_info(public_bodies)")}
                for col in [
                    "is_commercial", "is_financial", "aegis", "legal_entity_type",
                    "nace_section", "nace_division", "nace_group", "nace_class",
                    "nace_section_name", "nace_class_name",
                ]:
                    assert col in cols, f"Missing column: {col}"
            finally:
                db.close()

    def test_slug_column_added_by_migration(self):
        from pathlib import Path
        import tempfile
        from lib.db_client import DbClient
        from steps.db_upload.process import apply_schema_migrations

        with tempfile.TemporaryDirectory() as tmp_path_str:
            tmp_path = Path(tmp_path_str)
            db_path = tmp_path / "test.db"
            schema_sql = (REPO_ROOT / "public" / "schema.sql").read_text(encoding="utf-8")
            db = DbClient(str(db_path), "")
            try:
                db.executescript(schema_sql)
                apply_schema_migrations(db)
                cols = {row["name"] for row in db.execute("PRAGMA table_info(public_bodies)")}
                assert "slug" in cols
            finally:
                db.close()


class TestClearPipelineTables:
    def test_deletes_all_pipeline_rows(self, db, steps_dir):
        upload_public_bodies(db, steps_dir, {}, {})
        upload_disclosure_files(db, steps_dir)
        _, id_map = upload_foi_disclosures(db, steps_dir)
        upload_topics(db, steps_dir, id_map)

        clear_pipeline_tables(db)

        for table in ["public_bodies", "disclosure_files", "foi_disclosures", "topics", "topic_keywords", "topic_disclosures"]:
            rows = db.execute(f"SELECT count(*) as n FROM {table}")
            assert rows[0]["n"] == 0, f"{table} not cleared"


class TestUploadPublicBodies:
    def test_inserts_bodies(self, db, steps_dir):
        n = upload_public_bodies(db, steps_dir, {}, {})
        assert n == 1
        rows = db.execute("SELECT * FROM public_bodies WHERE public_body_id = 1")
        assert len(rows) == 1
        row = rows[0]
        assert row["public_body_name"] == "Body 1"
        assert row["website_url_status"] == "success"
        assert row["foi_page_verified"] == 1
        assert row["disclosures_page_url"] is None
        assert row["disclosure_files_total"] == 2
        assert row["pipeline_step"] == "export_status"

    def test_multiple_bodies(self, db, tmp_path):
        data = make_export_status([make_body(1), make_body(2)])
        (tmp_path / "export_status").mkdir()
        (tmp_path / "export_status" / "output.json").write_text(json.dumps(data))
        n = upload_public_bodies(db, tmp_path, {}, {})
        assert n == 2

    def test_null_public_body_url_coerced_to_empty_string(self, db, tmp_path):
        body = make_body(1)
        body["public_body_url"] = None
        data = make_export_status([body])
        (tmp_path / "export_status").mkdir()
        (tmp_path / "export_status" / "output.json").write_text(json.dumps(data))
        upload_public_bodies(db, tmp_path, {}, {})
        rows = db.execute("SELECT public_body_url FROM public_bodies WHERE public_body_id = 1")
        assert rows[0]["public_body_url"] == ""


class TestUploadDisclosureFiles:
    def test_inserts_files(self, db, steps_dir):
        db.execute(
            "INSERT INTO public_bodies (public_body_id, public_body_name, public_body_url, public_body_category) VALUES (?,?,?,?)",
            [1, "Body 1", "https://body1.ie", "Government Department"],
        )
        n = upload_disclosure_files(db, steps_dir)
        assert n == 2
        rows = db.execute("SELECT * FROM disclosure_files ORDER BY document_url")
        assert rows[0]["document_url"] == "https://body1.ie/doc0.pdf"
        assert rows[0]["source_page_url"] == "https://body1.ie/disclosures"
        assert rows[0]["date_added"] is None


class TestUploadFoiDisclosures:
    def test_inserts_disclosures(self, db, steps_dir):
        db.execute(
            "INSERT INTO public_bodies (public_body_id, public_body_name, public_body_url, public_body_category) VALUES (?,?,?,?)",
            [1, "Body 1", "https://body1.ie", "Government Department"],
        )
        n, id_map = upload_foi_disclosures(db, steps_dir)
        assert n == 2
        assert len(id_map) == 2
        rows = db.execute("SELECT * FROM foi_disclosures ORDER BY id")
        assert rows[0]["name"] == "FOI Request 0"
        assert rows[0]["foi_reference_id"] == "REF-0"
        assert rows[0]["review_status"] is None

    def test_id_map_keys(self, db, steps_dir):
        db.execute(
            "INSERT INTO public_bodies (public_body_id, public_body_name, public_body_url, public_body_category) VALUES (?,?,?,?)",
            [1, "Body 1", "https://body1.ie", "Government Department"],
        )
        _, id_map = upload_foi_disclosures(db, steps_dir)
        assert (1, "https://body1.ie/foi0.pdf", "REF-0") in id_map
        assert (1, "https://body1.ie/foi1.pdf", "REF-1") in id_map


class TestUploadTopics:
    def test_inserts_topics_and_keywords(self, db, steps_dir):
        db.execute(
            "INSERT INTO public_bodies (public_body_id, public_body_name, public_body_url, public_body_category) VALUES (?,?,?,?)",
            [1, "Body 1", "https://body1.ie", "Government Department"],
        )
        _, id_map = upload_foi_disclosures(db, steps_dir)
        n = upload_topics(db, steps_dir, id_map)
        assert n == 1

        topics = db.execute("SELECT * FROM topics")
        assert topics[0]["slug"] == "housing"
        assert topics[0]["match_count"] == 2

        kws = db.execute("SELECT keyword FROM topic_keywords ORDER BY keyword")
        assert [r["keyword"] for r in kws] == ["accommodation", "housing"]

        tds = db.execute("SELECT * FROM topic_disclosures")
        assert len(tds) == 2

    def test_skips_missing_disclosures(self, db, steps_dir):
        db.execute(
            "INSERT INTO public_bodies (public_body_id, public_body_name, public_body_url, public_body_category) VALUES (?,?,?,?)",
            [1, "Body 1", "https://body1.ie", "Government Department"],
        )
        upload_topics(db, steps_dir, {})  # empty id_map — no topic_disclosures
        tds = db.execute("SELECT * FROM topic_disclosures")
        assert len(tds) == 0


class TestUploadCsoBodies:
    def test_inserts_cso_bodies(self, db, tmp_path):
        from steps.db_upload.process import upload_cso_bodies
        cso_path = tmp_path / "cso_output.json"
        cso_path.write_text(json.dumps(make_cso_output([make_cso_body(1001)])))

        n = upload_cso_bodies(db, cso_path, {})

        assert n == 1
        rows = db.execute("SELECT * FROM public_bodies WHERE public_body_id = 1001")
        assert len(rows) == 1
        row = rows[0]
        assert row["public_body_name"] == "CSO Body 1001"
        assert row["sector"] == "S13"
        assert row["legal_status"] == "Non-Commercial State Body"
        assert row["nace_code"] == "84.11"
        assert row["data_vintage"] == 2025
        assert row["foi_requests_status"] == "not_attempted"
        assert row["foi_requests_valid"] == 0
        assert row["website_url"] is None

    def test_cso_body_with_website_url(self, db, tmp_path):
        from steps.db_upload.process import upload_cso_bodies
        body = make_cso_body(1002)
        body["official_website_url"] = "https://example.ie"
        cso_path = tmp_path / "cso_output.json"
        cso_path.write_text(json.dumps(make_cso_output([body])))

        upload_cso_bodies(db, cso_path, {})

        rows = db.execute("SELECT website_url FROM public_bodies WHERE public_body_id = 1002")
        assert rows[0]["website_url"] == "https://example.ie"

    def test_multiple_cso_bodies(self, db, tmp_path):
        from steps.db_upload.process import upload_cso_bodies
        bodies = [make_cso_body(1001), make_cso_body(1002), make_cso_body(1003)]
        cso_path = tmp_path / "cso_output.json"
        cso_path.write_text(json.dumps(make_cso_output(bodies)))

        n = upload_cso_bodies(db, cso_path, {})

        assert n == 3
        rows = db.execute("SELECT COUNT(*) as c FROM public_bodies")
        assert rows[0]["c"] == 3

    def test_two_phase_foi_overlays_cso(self, db, tmp_path):
        """Phase 2 INSERT OR REPLACE overwrites Phase 1 for overlapping IDs,
        and must not drop the seeded slug in the process."""
        from steps.db_upload.process import upload_cso_bodies, upload_public_bodies

        slug_seed = {1: "permanent-body-one"}

        # Phase 1: insert CSO body with id=1
        cso_path = tmp_path / "cso_output.json"
        cso_path.write_text(json.dumps(make_cso_output([make_cso_body(1)])))
        upload_cso_bodies(db, cso_path, slug_seed)
        phase1_row = db.execute("SELECT * FROM public_bodies WHERE public_body_id = 1")[0]
        assert phase1_row["foi_page_status"] == "not_attempted"
        assert phase1_row["slug"] == "permanent-body-one"

        # Phase 2: FOI overlay with same id=1
        (tmp_path / "export_status").mkdir()
        (tmp_path / "export_status" / "output.json").write_text(
            json.dumps(make_export_status([make_body(1)]))
        )
        upload_public_bodies(db, tmp_path, {}, slug_seed)

        # FOI data must overwrite; still only 1 row (not 2)
        all_rows = db.execute("SELECT * FROM public_bodies")
        assert len(all_rows) == 1
        row = all_rows[0]
        assert row["foi_page_status"] == "success"
        assert row["website_url_status"] == "success"
        assert row["foi_page_verified"] == 1
        assert row["slug"] == "permanent-body-one"  # REPLACE must not null the seeded slug

    def test_two_phase_non_overlapping_bodies_preserved(self, db, tmp_path):
        """CSO-only bodies (not in FOI) survive after Phase 2."""
        from steps.db_upload.process import upload_cso_bodies, upload_public_bodies

        # Phase 1: two CSO bodies, ids 1001 and 1002
        bodies = [make_cso_body(1001), make_cso_body(1002)]
        cso_path = tmp_path / "cso_output.json"
        cso_path.write_text(json.dumps(make_cso_output(bodies)))
        upload_cso_bodies(db, cso_path, {})

        # Phase 2: FOI body with id=999 (different from CSO bodies)
        (tmp_path / "export_status").mkdir()
        (tmp_path / "export_status" / "output.json").write_text(
            json.dumps(make_export_status([make_body(999)]))
        )
        upload_public_bodies(db, tmp_path, {}, {})

        rows = db.execute("SELECT COUNT(*) as c FROM public_bodies")
        assert rows[0]["c"] == 3  # 2 CSO-only + 1 FOI


class TestSlugColumn:
    def test_seeded_id_gets_exact_seed_slug(self, db, tmp_path):
        from steps.db_upload.process import upload_cso_bodies
        cso_path = tmp_path / "cso_output.json"
        body = make_cso_body(1001)
        body["name"] = "A Completely Different Name Now"
        cso_path.write_text(json.dumps(make_cso_output([body])))

        upload_cso_bodies(db, cso_path, {1001: "original-permanent-slug"})

        row = db.execute("SELECT slug FROM public_bodies WHERE public_body_id = 1001")[0]
        assert row["slug"] == "original-permanent-slug"

    def test_unseeded_id_gets_generated_slug(self, db, tmp_path):
        from steps.db_upload.process import upload_cso_bodies
        cso_path = tmp_path / "cso_output.json"
        body = make_cso_body(1001)
        body["name"] = "New Body Ltd"
        cso_path.write_text(json.dumps(make_cso_output([body])))

        upload_cso_bodies(db, cso_path, {})

        row = db.execute("SELECT slug FROM public_bodies WHERE public_body_id = 1001")[0]
        assert row["slug"] == "new-body-ltd"

    def test_foi_body_slug_uses_seed(self, db, steps_dir):
        from steps.db_upload.process import upload_public_bodies
        upload_public_bodies(db, steps_dir, {}, {1: "seeded-foi-body"})
        row = db.execute("SELECT slug FROM public_bodies WHERE public_body_id = 1")[0]
        assert row["slug"] == "seeded-foi-body"

    def test_no_row_ends_up_with_null_or_empty_slug(self, db, steps_dir):
        from steps.db_upload.process import upload_public_bodies
        upload_public_bodies(db, steps_dir, {}, {})
        rows = db.execute("SELECT slug FROM public_bodies")
        assert all(r["slug"] for r in rows)


import sys as _sys
import steps.db_upload.process as _proc


def test_public_body_scoped_skips_and_exits_clean(tmp_path, monkeypatch):
    # db_upload inserts are not idempotent -- scoped run must skip
    out = tmp_path / "output.json"
    monkeypatch.setattr(_proc, "__file__", str(tmp_path / "process.py"))
    _sys.argv = ["process.py", "--input", "unused", "--output", str(out),
                 "--public-body", "1002"]
    with pytest.raises(SystemExit) as exc:
        _proc.main()
    assert exc.value.code == 0  # clean exit (not an error)
    assert not out.exists()  # no output written


def test_db_upload_stores_log_period(db, tmp_path):
    data = make_foi_disclosures()
    data["results"][0]["decision_date"] = None
    data["results"][0]["log_period"] = "2026-Q1"
    step = tmp_path / "extract_disclosures_deduplicate"
    step.mkdir()
    (step / "output.json").write_text(json.dumps(data), encoding="utf-8")
    db.execute(
        "INSERT INTO public_bodies (public_body_id, public_body_name, public_body_url, public_body_category) VALUES (?,?,?,?)",
        [1, "Body 1", "https://body1.ie", "Government Department"],
    )
    upload_foi_disclosures(db, tmp_path)
    rows = db.execute("SELECT log_period FROM foi_disclosures ORDER BY id")
    assert [r["log_period"] for r in rows] == ["2026-Q1", None]


def test_migration_adds_log_period_to_existing_table():
    from steps.db_upload.process import apply_schema_migrations
    client = DbClient(":memory:")
    client.executescript(
        "CREATE TABLE public_bodies (public_body_id INTEGER PRIMARY KEY);"
        "CREATE TABLE foi_disclosures (id INTEGER PRIMARY KEY);"
    )
    apply_schema_migrations(client)
    assert "log_period" in {r["name"] for r in client.execute("PRAGMA table_info(foi_disclosures)")}
    client.close()
