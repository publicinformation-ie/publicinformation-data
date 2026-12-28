"""Append-only partial files and progress output for a running pipeline step.

A journal is NDJSON: a header object, then one object per line. Each append is
flushed to the operating system, so it survives a killed process (it is not
forced to disk). A last line without a newline is half-written and is ignored.
Journals can hold unredacted source text: they are gitignored, and their
contents are never printed.
"""
import json
import os
import tempfile
import time
from collections import Counter
from pathlib import Path

ERROR_PRINT_LIMIT = 5
ERRORS_PARTIAL = "errors.partial.ndjson"
# Control lines in the errors journal; every other line is an error.
RESUMED = {"__resumed__": True}
FOLDED = {"__folded__": True}
# Control lines in an output journal; every other line is a record.
EVICTED = "__evicted_body_ids__"  # bodies evicted after construction
REPLACED = "__replaced_keys__"    # keys the step removed, then appended again
FINALIZING = {"__finalizing__": True}  # output.json is about to be written


def partial_path(output_path: Path) -> Path:
    output_path = Path(output_path)
    return output_path.with_name(f"{output_path.stem}.partial.ndjson")


def fingerprint(path: Path | None) -> list[int] | None:
    """[size, mtime_ns] of a file. None for no path, a missing file or a
    directory (whose mtime changes when a step creates a file in it)."""
    if path is None or not Path(path).is_file():
        return None
    stat = Path(path).stat()
    return [stat.st_size, stat.st_mtime_ns]


def _lines(records: list[dict]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)


def _drop_incomplete_line(path: Path) -> None:
    with open(path, "rb+") as f:
        if f.seek(0, os.SEEK_END) == 0:
            return
        f.seek(-1, os.SEEK_END)
        if f.read(1) == b"\n":
            return
        f.seek(0)
        f.truncate(f.read().rfind(b"\n") + 1)


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._file = open(self.path, "a", encoding="utf-8", newline="")

    @classmethod
    def create(cls, path: Path, header: dict) -> "Journal":
        """Start a new journal, replacing any at path. The header is written
        atomically so a journal never exists without one."""
        path = Path(path)
        fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(_lines([header]))
        os.replace(tmp_path, path)
        return cls(path)

    @classmethod
    def reopen(cls, path: Path) -> "Journal":
        _drop_incomplete_line(Path(path))
        return cls(path)

    def append(self, records: list[dict]) -> None:
        if records:
            self._file.write(_lines(records))
            self._file.flush()

    def close(self) -> None:
        self._file.close()


def read_journal(path: Path) -> tuple[dict, list[dict]]:
    """(header, records). Raises ValueError naming the path and line number
    for any unreadable complete line."""
    # Split on "\n" only: U+2028 is legal inside a JSON string.
    lines = Path(path).read_bytes().split(b"\n")[:-1]
    parsed = []
    for number, line in enumerate(lines, 1):
        try:
            value = json.loads(line.decode("utf-8"))
            if not isinstance(value, dict):
                raise ValueError
        except ValueError:
            raise ValueError(f"Unreadable journal {path}: line {number}") from None
        parsed.append(value)
    if not parsed:
        raise ValueError(f"Unreadable journal {path}: line 1")
    return parsed[0], parsed[1:]


def replay(entries: list[dict], key_field: str) -> tuple[list[dict], set, set]:
    """(records, evicted body IDs, replaced keys) of an output journal. A
    control line also drops the records journalled before it."""
    records: list[dict] = []
    bodies: set = set()
    keys: set = set()
    for entry in entries:
        if EVICTED in entry:
            gone = set(entry[EVICTED])
            bodies |= gone
            records = [r for r in records if r.get("public_body_id") not in gone]
        elif REPLACED in entry:
            gone = set(entry[REPLACED])
            keys |= gone
            records = [r for r in records
                       if not (key_field in r and r[key_field] in gone)]
        elif entry != FINALIZING:
            records.append(entry)
    return records, bodies, keys


def _key(error: dict, ignore: tuple = ()) -> str:
    return json.dumps({k: v for k, v in error.items() if k not in ignore},
                      sort_keys=True, ensure_ascii=False)


def unfolded_errors(entries: list[dict], existing: list) -> list[dict]:
    """The journalled errors that still need adding to errors.json.

    After a resume, an error repeating one journalled before it (same apart
    from the timestamp) is dropped: the item was redone. If a previous
    finalize() got as far as writing errors.json, the errors it wrote are
    skipped."""
    kept: list[dict] = []
    before_fold = 0
    all_kept: Counter = Counter()
    repeatable: Counter = Counter()
    for entry in entries:
        if entry == FOLDED:
            before_fold = len(kept)
        elif entry == RESUMED:
            repeatable = Counter(all_kept)
        else:
            key = _key(entry, ignore=("timestamp",))
            if repeatable[key]:
                repeatable[key] -= 1
                continue
            kept.append(entry)
            all_kept[key] += 1
    written = Counter(_key(e) for e in existing if isinstance(e, dict))
    remaining = []
    for error in kept[:before_fold]:
        key = _key(error)
        if written[key]:
            written[key] -= 1
        else:
            remaining.append(error)
    return remaining + kept[before_fold:]


def read_errors_since(path: Path, offset: int) -> tuple[list[dict], int]:
    """Errors in complete lines after offset, and the new offset."""
    if not Path(path).exists():
        return [], offset
    with open(path, "rb") as f:
        f.seek(offset)
        chunk = f.read()
    end = chunk.rfind(b"\n") + 1
    entries = [json.loads(line) for line in chunk[:end].split(b"\n")[:-1]]
    return [e for e in entries if e not in (RESUMED, FOLDED)], offset + end


class Progress:
    """Items done and errors so far, on one stream. Updated in place in a
    terminal, every `interval` seconds otherwise. Error context is never
    printed."""

    def __init__(self, stream, interval: float = 10.0):
        self.stream = stream
        self.interval = interval
        self.tty = stream.isatty()
        self._items = 0
        self._errors = 0
        self._by_type: Counter = Counter()
        self._last = time.monotonic()

    def _status(self) -> str:
        return f"{self._items} item(s) done, {self._errors} error(s)"

    def _show(self) -> None:
        if self.tty:
            self.stream.write(f"\r\x1b[K{self._status()}")
        elif time.monotonic() - self._last >= self.interval:
            self.stream.write(self._status() + "\n")
            self._last = time.monotonic()
        self.stream.flush()

    def items(self, n: int) -> None:
        """n is the total done so far."""
        self._items = n
        self._show()

    def error(self, error: dict) -> None:
        self._errors += 1
        kind = str(error.get("error_type"))
        self._by_type[kind] += 1
        seen = self._by_type[kind]
        if seen > ERROR_PRINT_LIMIT + 1:
            return
        if seen > ERROR_PRINT_LIMIT:
            line = f"{kind}: more in errors.partial.ndjson, then errors.json"
        else:
            message = " ".join(str(error.get("error_message")).split())
            line = f"{kind}: {message[:200]}"
        clear = "\r\x1b[K" if self.tty else ""
        self.stream.write(f"{clear}{line}\n")
        self._show()

    def done(self) -> None:
        if not (self._items or self._errors):
            return
        clear = "\r\x1b[K" if self.tty else ""
        self.stream.write(f"{clear}{self._status()}\n")
        self.stream.flush()
