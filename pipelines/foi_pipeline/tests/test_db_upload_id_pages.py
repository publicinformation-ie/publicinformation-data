"""The new row ids are read back in pages: one response with all of them is too large."""
import sqlite3

import pytest

from steps.db_upload.process import read_disclosure_ids


class FakeDb:
    """Fails like the server when a response has too many rows."""

    def __init__(self, count, max_rows):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            "CREATE TABLE foi_disclosures (id INTEGER PRIMARY KEY, public_body_id, file_url, foi_reference_id)"
        )
        self.conn.executemany(
            "INSERT INTO foi_disclosures VALUES (?, 1, 'u', ?)",
            [(i, f"R{i}") for i in range(1, count + 1)],
        )
        self.max_rows = max_rows

    def execute(self, sql, params=None):
        rows = [dict(r) for r in self.conn.execute(sql, params or [])]
        if len(rows) > self.max_rows:
            raise RuntimeError("libSQL error: Response is too large")
        return rows


@pytest.mark.parametrize("count", [0, 9, 10, 11, 20, 25])
def test_reads_every_id_in_pages(count):
    ids = read_disclosure_ids(FakeDb(count, 10), 0, page_size=10)
    assert ids == {(1, "u", f"R{i}"): i for i in range(1, count + 1)}


def test_skips_rows_from_before_the_upload():
    assert set(read_disclosure_ids(FakeDb(25, 10), 20, page_size=10).values()) == set(range(21, 26))
