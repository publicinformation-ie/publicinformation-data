import atexit
import contextlib
import fcntl
import functools
import hashlib
import json
import jsonschema
import os
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from lib.step_journal import (ERRORS_PARTIAL, EVICTED, FINALIZING, FOLDED, RESUMED,
                              Journal, Progress, file_hash, fingerprint,
                              next_stale_path, partial_path, read_errors_since,
                              read_journal, replay, stale_paths, unfolded_errors)

_append_error_locks: dict[str, threading.Lock] = {}
_append_error_locks_meta = threading.Lock()


def _get_append_error_lock(path: str) -> threading.Lock:
    with _append_error_locks_meta:
        if path not in _append_error_locks:
            _append_error_locks[path] = threading.Lock()
        return _append_error_locks[path]


@contextlib.contextmanager
def _errors_file_lock(errors_path: Path):
    """Serialise read-modify-write of errors.json across threads AND processes.

    The thread lock alone is per-process; worker processes (transform
    --processes) would otherwise overwrite each other's appends. The flock is
    taken on a sidecar file because write_json replaces errors.json's inode.
    """
    with _get_append_error_lock(str(errors_path)):
        with open(f"{errors_path}.lock", "a") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file, fcntl.LOCK_UN)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class _Encoded(str):
    """JSON text that is already serialised as write_json would."""


def _encode(data) -> _Encoded:
    return _Encoded(json.dumps(data, indent=2, ensure_ascii=False))


def write_json(path, data):
    path = Path(path)
    fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            if isinstance(data, _Encoded):
                f.write(data)
            else:
                json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, str(path))
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def read_dirty_ids(path) -> set[int]:
    """Read a dirty_ids.json file, validating it is a JSON list of integers.

    Raises ValueError naming the path otherwise, so a corrupt file is never
    silently treated as empty or mis-read (a dict would yield its keys, a list
    of strings would yield IDs that never match)."""
    try:
        data = read_json(path)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid dirty IDs file {path}: not valid JSON ({e})") from e
    if (not isinstance(data, list)
            or not all(isinstance(x, int) and not isinstance(x, bool) for x in data)):
        raise ValueError(f"Invalid dirty IDs file {path}: expected a JSON list of integers")
    return set(data)


def _scope_message(partial: Path, scope: list) -> str:
    body, key = scope
    flags = [f"--public-body {body}"] if body is not None else []
    flags += [f"--doc {key}"] if key is not None else []
    how = f"with {' '.join(flags)}" if flags else "without --public-body/--doc"
    return (f"{partial} is from an interrupted run of a different scope. Finish "
            f"that run first ({how}), or run --force without --public-body/--doc "
            f"to redo everything.")


class IncrementalWriter:
    """Resumable, per-body results writer with dirty-ID propagation.

    Dirty-state rules (per instance). U = upstream dirty IDs (read once in
    __init__ via read_dirty_ids; empty if the file is absent), T =
    {target_public_body} if scoped else empty.

    | Run kind               | Evicted        | Deferred (warned) | Consumed |
    |------------------------|----------------|-------------------|----------|
    | Unscoped, not forced   | U              | none              | U        |
    | Scoped (any force)     | T              | U - T             | U & T    |
    | Unscoped, forced       | none           | none              | none     |

    Caveat: a forced run with target_key set still evicts upstream-dirty keys.

    After finalize(): own dirty file = previous_own | dirty_body_ids | consumed
    (accumulates; written first). Upstream file = U - consumed, rewritten only
    if U was non-empty and the path is not the own dirty file. IDs passed to
    keep_pending() stay in (or are added to) that file. Never removes
    IDs that were not in U. Corrupt dirty files raise ValueError.

    Single-consumer invariant: each dirty_ids.json is drained by exactly one
    consumer (the next step, via upstream_dirty_path). Two readers of one file
    means the first to finalize drains it for both.

    append() adds one line to <output stem>.partial.ndjson, holding its records
    and the dirty and pending IDs added since the last one; output.json is written only by
    finalize(). A later, unforced run with the same input content and scope
    continues that partial file: previous output minus what was evicted or
    removed by the step, plus the journalled records. It does not evict again
    (a changed upstream always means a changed input fingerprint). It needs
    output.json to be as the interrupted run found it, or as its finalize()
    wrote it, in which case that file is the whole result; anything else
    stops the run. An unscoped forced run does not read output.json.

    With a partial file present, --force starts again in the same scope and is
    refused in another; an unscoped --force is always allowed and sets the file
    aside, as does a changed input. A finalize() of an unscoped forced run
    removes those stale files.

    Errors logged while the writer is open are journalled; finalize(),
    discard(), flush_errors() and interpreter exit write them to errors.json.
    """
    def __init__(self, output_path, step_name, key_field="public_body_id",
                 force=False, override_path=None, upstream_dirty_path=None,
                 target_public_body=None, target_key=None, record_completed_at=True,
                 input_path=None):
        # Steps whose output is committed pass False so an unchanged run
        # leaves a byte-identical file (a timestamp would change every run).
        self.record_completed_at = record_completed_at
        self.output_path = Path(output_path)
        self.step_name = step_name
        self.key_field = key_field
        self.results = []
        self.processed_keys = set()
        self.dirty_body_ids = set()
        self._pending_body_ids = set()
        self._force = force
        self._journal: Journal | None = None
        self._override_keys: set = set()

        partial = partial_path(self.output_path)
        input_fingerprint = fingerprint(Path(input_path) if input_path else None)
        scope = [target_public_body, target_key]
        self._unscoped = scope == [None, None]
        # An unscoped forced run starts from nothing; a scoped one keeps the
        # other records of the existing output.
        base_empty = force and self._unscoped
        header, journalled = None, []
        # A partial file to set aside, and why.
        stale_reason = None
        output_hash = file_hash(self.output_path)
        complete = False  # output.json already holds the whole result
        if partial.exists():
            if base_empty:
                stale_reason = "Forced run"
            else:
                header, journalled = read_journal(partial)
                if header["scope"] != scope:
                    raise ValueError(_scope_message(partial, header["scope"]))
                if force:
                    header, journalled = None, []  # same scope: start again
                else:
                    base_empty = header["base"] == "empty"
                    if header["input"] != input_fingerprint:
                        header, journalled = None, []
                        stale_reason = "Input changed since the interrupted run"
        resuming = header is not None
        self.resumed = resuming
        # True if this run descends from an unscoped forced one.
        self._forced = base_empty
        if header is not None:
            self._forced = self._forced or header["forced"]
            last = journalled[-1] if journalled else {}
            complete = output_hash is not None and last.get(FINALIZING) == output_hash
            if not (complete or base_empty or output_hash == header["output"]):
                raise ValueError(
                    f"{self.output_path} has changed or gone since the interrupted "
                    f"run recorded in {partial}. Restore it, or run --force without "
                    f"--public-body/--doc to redo everything."
                )
        if complete:
            base_empty = False

        if not base_empty and self.output_path.exists():
            try:
                existing = read_json(self.output_path)
                self.results = existing.get("results", [])
                self.processed_keys = {r[key_field] for r in self.results if key_field in r}
            except (json.JSONDecodeError, KeyError):
                self.results = []
                self.processed_keys = set()

        self._upstream_dirty_path = Path(upstream_dirty_path) if upstream_dirty_path else None
        self._upstream_dirty_ids: set = set()
        self.deferred_dirty_body_ids: set = set()
        if self._upstream_dirty_path is not None and self._upstream_dirty_path.exists():
            self._upstream_dirty_ids = read_dirty_ids(self._upstream_dirty_path)

        if target_public_body is not None:
            # Scoped run: only the target is reprocessed; other upstream-dirty
            # bodies are deferred (left pending) rather than evicted.
            self.deferred_dirty_body_ids = self._upstream_dirty_ids - {target_public_body}
            # (U ∩ {target} is a subset of the target eviction below.)
            if self.deferred_dirty_body_ids:
                print(
                    f"Scoped: deferred {len(self.deferred_dirty_body_ids)} upstream-dirty "
                    f"body ID(s) (not evicted): "
                    f"{', '.join(str(k) for k in sorted(self.deferred_dirty_body_ids))}"
                )

        # IDs this run takes responsibility for: they are removed from the
        # upstream file and added to our own at finalize(), even if we held
        # no records for them (so a crash after append() still cascades).
        if target_public_body is not None:
            self._consumed_upstream_ids: set = self._upstream_dirty_ids & {target_public_body}
        elif force:
            self._consumed_upstream_ids = set()
        else:
            self._consumed_upstream_ids = set(self._upstream_dirty_ids)

        self._restored_dirty_ids: set = set()
        journal_records = []
        if header is not None:
            # Restore what the interrupted run evicted and took responsibility for.
            self._consumed_upstream_ids = set(header["consumed_body_ids"])
            self._restored_dirty_ids = set(header["dirty_body_ids"])
            self._pending_body_ids = set(header.get("pending_body_ids", ()))
            for entry in journalled:
                self._pending_body_ids.update(entry.get("pending", ()))
            journal_records, late_evictions, replaced, dirty = replay(
                journalled, key_field)
            self._restored_dirty_ids |= late_evictions | dirty
            if complete:
                journal_records = []
            else:
                evicted = set(header["evicted_body_ids"]) | late_evictions
                self.results = [
                    r for r in self.results
                    if r.get("public_body_id") not in evicted
                    and not (key_field in r and r[key_field] in replaced)
                    and not (target_key is not None and r.get(key_field) == target_key)
                ]
                self.processed_keys = {
                    r[key_field] for r in self.results if key_field in r}
        else:
            self._evict_keys({target_public_body} if target_public_body is not None
                             else self._upstream_dirty_ids)
            evicted = set(self.dirty_body_ids)

        if header is None and target_key is not None:
            # Scoped re-run of one key_field value (e.g. --doc): drop that
            # record so it is recomputed, and keep every other record intact.
            # Mirrors _evict_keys but keys on key_field rather than
            # public_body_id, because document_pipeline records have no
            # public_body_id of their own.
            before = len(self.results)
            self.results = [r for r in self.results
                            if r.get(self.key_field) != target_key]
            self.processed_keys.discard(target_key)
            if before != len(self.results):
                print(f"Scoped: evicted {before - len(self.results)} record(s) "
                      f"for {self.key_field}={target_key}")

        if override_path and Path(override_path).exists():
            self._load_overrides(Path(override_path))

        if header is not None:
            # An override added since the interruption beats the journal.
            new_overrides = self._override_keys - set(header["override_keys"])
            journal_records = [r for r in journal_records
                               if r.get(key_field) not in new_overrides]
            self.results.extend(journal_records)
            self.processed_keys.update(
                r[key_field] for r in journal_records if key_field in r)
            print(f"Resuming an interrupted run: {len(journal_records)} "
                  f"record(s) from {partial.name}")

        # Nothing on disk changes until everything above has succeeded.
        if stale_reason:
            stale = next_stale_path(self.output_path)
            os.replace(partial, stale)
            print(f"{stale_reason}: starting again. The interrupted run's records "
                  f"are kept in {stale.name}")
        errors_partial = self.output_path.parent / ERRORS_PARTIAL
        if base_empty and not resuming:
            # An unscoped forced run redoes everything: old errors go.
            errors_partial.unlink(missing_ok=True)
            errors_path = self.output_path.parent / "errors.json"
            if errors_path.exists():
                write_json(errors_path, [])
        elif not resuming:
            # Left by an abandoned run: keep those errors.
            _fold_errors(self.output_path.parent)
            errors_partial.unlink(missing_ok=True)
        if resuming and errors_partial.exists():
            journal = Journal.reopen(errors_partial)
            journal.append([RESUMED])
        else:
            journal = Journal.create(errors_partial, {"version": 1, "step": step_name})
        journal.close()
        self._errors_offset = errors_partial.stat().st_size
        if resuming and not complete:
            self._journal = Journal.reopen(partial)
        else:
            if complete:
                # A new journal against the finished output, or a second
                # interruption would ignore the records added from here on.
                evicted = set()
            self._journal = Journal.create(partial, {
                "version": 1,
                "step": step_name,
                "input": input_fingerprint,
                "output": output_hash,
                "scope": scope,
                "base": "empty" if base_empty else "output",
                "forced": self._forced,
                "evicted_body_ids": sorted(evicted),
                "dirty_body_ids": sorted(self.dirty_body_ids | self._restored_dirty_ids),
                "consumed_body_ids": sorted(self._consumed_upstream_ids),
                "override_keys": sorted(self._override_keys, key=str),
                "pending_body_ids": sorted(self._pending_body_ids),
            })
        # IDs a resume would restore from the journal.
        self._journalled_dirty = set(self._restored_dirty_ids)
        if not (resuming and not complete):
            self._journalled_dirty |= self.dirty_body_ids
        self._journalled_pending = set(self._pending_body_ids)
        self._progress = Progress(sys.stderr)
        self._items_done = 0
        # Keys with records, so append() can tell the step removed them.
        self._held_keys = {r[key_field] for r in self.results if key_field in r}
        # Holds the folder only, so a finished writer can be freed.
        self._exit_hook = functools.partial(
            _flush_at_exit, self.output_path.parent, os.getpid())
        atexit.register(self._exit_hook)

    def _evict_keys(self, body_ids: set):
        """Remove all records whose public_body_id is in body_ids from
        self.results, drop their keys from processed_keys, and mark them
        dirty so finalize() cascades them downstream. Shared by upstream
        dirty propagation and the --public-body target eviction."""
        if not body_ids:
            return
        to_evict = [r for r in self.results if r.get("public_body_id") in body_ids]
        if not to_evict:
            return
        evicted_body_ids = {r["public_body_id"] for r in to_evict if "public_body_id" in r}
        evicted_keys = {r[self.key_field] for r in to_evict if self.key_field in r}
        self.results = [r for r in self.results if r.get("public_body_id") not in body_ids]
        self.processed_keys -= evicted_keys
        self.dirty_body_ids.update(evicted_body_ids)
        if self._journal is not None:
            self._journal.append([{EVICTED: sorted(evicted_body_ids)}])
        print(
            f"Dirty: evicted {len(to_evict)} record(s) for "
            f"{len(evicted_body_ids)} body ID(s): "
            f"{', '.join(str(k) for k in sorted(evicted_body_ids))}"
        )

    def evict_outdated(self, is_outdated):
        """Evict, and mark dirty, cached non-overridden records that
        is_outdated() says no longer match the input, so they are redone or
        dropped.

        Does nothing on a scoped run (only its target may be evicted, which
        __init__ did) or a resumed one (the interrupted run already did, and
        its fresh records must not be redone)."""
        if self.resumed or not self._unscoped:
            return
        self._evict_keys({
            r["public_body_id"] for r in self.results
            if not r.get("overridden")
            and r["public_body_id"] not in self._override_keys
            and is_outdated(r)
        })

    def evict_changed_pages(self, inputs, field="foi_page_url"):
        """evict_outdated() for records whose page differs from the input's,
        or whose body has left the input."""
        pages = {r["public_body_id"]: r.get(field) for r in inputs}
        self.evict_outdated(
            lambda r: r["public_body_id"] not in pages or pages[r["public_body_id"]] != r.get(field))

    def _load_overrides(self, override_path):
        overrides = read_json(override_path)

        item_schema = None
        schema_path = override_path.parent / "output_schema.json"
        if schema_path.exists():
            schema = read_json(schema_path)
            props = schema.get("properties", {})
            for collection_key in ("results", "public_bodies"):
                if collection_key in props and "items" in props[collection_key]:
                    item_schema = props[collection_key]["items"]
                    break

        pre_override_keys = set(self.processed_keys)
        # Track which keys' existing results have been evicted so we don't
        # remove records that a previous override entry already added.
        evicted_keys: set = set()
        # Deduplicate by record content so exact duplicates in override.json
        # are skipped, while different records with the same key_field value
        # (e.g. multiple files for one body) are all loaded.
        seen_records: set = set()
        loaded_ids = []
        for record in overrides:
            key = record.get(self.key_field)
            if key is None:
                continue
            try:
                fingerprint = frozenset(record.items())
            except TypeError:
                fingerprint = id(record)
            if fingerprint in seen_records:
                continue  # exact duplicate in override file — skip
            seen_records.add(fingerprint)
            if item_schema is not None:
                try:
                    jsonschema.validate(record, item_schema)
                except jsonschema.ValidationError as e:
                    raise ValueError(
                        f"Override record {self.key_field}={key} failed schema validation: {e.message}"
                    ) from e
            if key in pre_override_keys and key not in evicted_keys:
                # First override record for this key: remove all existing results
                # and mark dirty if anything changed.
                existing = next((r for r in self.results if r.get(self.key_field) == key), None)
                self.results = [r for r in self.results if r.get(self.key_field) != key]
                if existing != record:
                    body_id = record.get("public_body_id")
                    if body_id is not None:
                        self.dirty_body_ids.add(body_id)
                evicted_keys.add(key)
            self.results.append(record)
            self.processed_keys.add(key)
            self._override_keys.add(key)
            loaded_ids.append(key)

        if loaded_ids:
            print(
                f"Override: {len(loaded_ids)} record(s) loaded from override.json "
                f"[{self.key_field}s: {', '.join(str(k) for k in loaded_ids)}]"
            )

    def is_processed(self, key) -> bool:
        return key in self.processed_keys

    def append(self, items: list):
        assert self._journal is not None
        keys = {item[self.key_field] for item in items if self.key_field in item}
        removed = sorted((keys & self._held_keys) - self.processed_keys, key=str)
        dirty = sorted(self.dirty_body_ids - self._journalled_dirty)
        pending = sorted(self._pending_body_ids - self._journalled_pending)
        entry = {name: value for name, value in (
            ("records", items), ("replaced", removed), ("dirty", dirty),
            ("pending", pending)) if value}
        if entry:
            self._journal.append([entry])
        self._journalled_dirty.update(dirty)
        self._journalled_pending.update(pending)
        self.results.extend(items)
        self.processed_keys |= keys
        self._held_keys |= keys
        self._items_done += 1
        self._report_errors()
        self._progress.items(self._items_done)
        if not self._progress.tty:  # dots would break up the progress line
            print(".", end="", flush=True)

    def _report_errors(self) -> None:
        # Read from the file, so errors from worker processes show too.
        errors, self._errors_offset = read_errors_since(
            self.output_path.parent / ERRORS_PARTIAL, self._errors_offset)
        for error in errors:
            self._progress.error(error)

    def flush_errors(self) -> None:
        """Write the errors so far to errors.json, keeping both partial files
        so the run can resume. For a step about to exit without finalize()."""
        self._report_errors()
        _fold_errors(self.output_path.parent)

    def discard(self) -> None:
        """Write errors.json and drop the partial files, without writing
        output.json."""
        self._close_journals()

    def _close_journals(self) -> None:
        self._report_errors()
        _fold_errors(self.output_path.parent)
        # Removed only once everything is written: until then a rerun resumes.
        assert self._journal is not None
        self._journal.close()
        partial_path(self.output_path).unlink(missing_ok=True)
        (self.output_path.parent / ERRORS_PARTIAL).unlink(missing_ok=True)
        atexit.unregister(self._exit_hook)

    def keep_pending(self, body_id):
        """Leave body_id in the upstream dirty file so the next ordinary run
        processes it again. What this run wrote for it still cascades.

        Call it before the append() of the body's records: that line saves the
        ID too. An ID added after the last append() is lost in a crash, and a
        resumed run would then skip the body as done."""
        self._pending_body_ids.add(body_id)

    def finalize(self) -> int:
        # Single-consumer invariant: each dirty_ids.json is drained by exactly
        # one consumer (the next step, via --input). If two steps read the same
        # upstream file, the first to finalize drains it for both.
        own_path = self.output_path.parent / "dirty_ids.json"
        # Validate before any write so a corrupt file never gets overwritten.
        previous_own = read_dirty_ids(own_path) if own_path.exists() else set()
        previous_own |= self._restored_dirty_ids
        metadata = {"step": self.step_name}
        if self.record_completed_at:
            metadata["completed_at"] = datetime.now(timezone.utc).isoformat()
        assert self._journal is not None
        text = _encode({"metadata": metadata, "results": self.results})
        late = sorted(self._pending_body_ids - self._journalled_pending)
        if late:  # added since the last append()
            self._journal.append([{"pending": late}])
            self._journalled_pending.update(late)
        self._journal.append(
            [{FINALIZING: hashlib.sha256(text.encode("utf-8")).hexdigest()}])
        write_json(self.output_path, text)
        write_json(own_path, sorted(previous_own | self.dirty_body_ids | self._consumed_upstream_ids))
        up = self._upstream_dirty_path
        if (self._upstream_dirty_ids or self._pending_body_ids) and up is not None:
            if up.resolve() == own_path.resolve():
                print("Dirty: upstream file is this step's own file; not consuming")
            else:
                write_json(up, sorted((self._upstream_dirty_ids - self._consumed_upstream_ids)
                                      | self._pending_body_ids))
        if self.deferred_dirty_body_ids:
            ids = sorted(self.deferred_dirty_body_ids)
            print(
                f"WARNING: {self.step_name}: {len(ids)} upstream-dirty body ID(s) "
                f"deferred by this scoped run: {ids}. A later unscoped run may skip "
                f"this step as up to date; drain them with: "
                f"process.py --from {self.step_name} --stop-on-error"
            )
        self._close_journals()
        if self._forced and self._unscoped:  # everything was redone
            for stale in stale_paths(self.output_path):
                stale.unlink(missing_ok=True)
        self._progress.done()
        print()
        return len(self.results)


def sanitize_url_for_logging(url):
    """
    Sanitize URL for safe logging.

    Removes potentially sensitive information while preserving
    enough context for debugging.

    Args:
        url: The URL to sanitize

    Returns:
        str: Sanitized URL string
    """
    if not url or not isinstance(url, str):
        return "[invalid-url]"

    try:
        parsed = urlparse(url)
        if not parsed.netloc:
            return "[invalid-url]"

        # Return domain only (no path, query, or fragment)
        # This prevents leaking sensitive paths or parameters
        domain = parsed.netloc.lower()

        # Truncate long domains
        if len(domain) > 50:
            domain = domain[:47] + "..."

        return domain
    except Exception:
        return "[invalid-url]"


def sanitize_error_context(context):
    """
    Sanitize error context dictionary for safe logging.

    Args:
        context: Dictionary containing error context

    Returns:
        dict: Sanitized context dictionary
    """
    if not isinstance(context, dict):
        return {}

    sanitized = {}
    for key, value in context.items():
        if key.lower() in ('url', 'foi_page_url', 'official_website_url', 'disclosure_page_url'):
            sanitized[key] = sanitize_url_for_logging(value)
        elif key.lower() in ('api_key', 'token', 'password', 'secret'):
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, str) and len(value) > 200:
            sanitized[key] = value[:197] + "..."
        else:
            sanitized[key] = value
    return sanitized


def _sanitize_error(error_dict):
    return {
        'step': error_dict.get('step', 'unknown'),
        'timestamp': error_dict.get('timestamp', datetime.now(timezone.utc).isoformat()),
        'error_type': error_dict.get('error_type', 'UnknownError'),
        'error_message': error_dict.get('error_message', 'No message'),
        'context': sanitize_error_context(error_dict.get('context', {}))
    }


def _read_errors(errors_path):
    try:
        return read_json(errors_path)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _add_errors(step_dir, errors):
    """Journal the errors while a step has errors.partial.ndjson open, else
    rewrite errors.json. The file's presence is the signal, so this works from
    worker processes."""
    errors_path = Path(step_dir) / "errors.json"
    partial = Path(step_dir) / ERRORS_PARTIAL
    with _errors_file_lock(errors_path):
        if partial.exists():
            journal = Journal.reopen(partial)
            journal.append([{"errors": errors}])
            journal.close()
        else:
            write_json(errors_path, _read_errors(errors_path) + errors)


def _fold_errors(step_dir):
    """Add errors.partial.ndjson to errors.json. The caller removes it."""
    errors_path = Path(step_dir) / "errors.json"
    partial = Path(step_dir) / ERRORS_PARTIAL
    if not partial.exists():
        return
    with _errors_file_lock(errors_path):
        journal = Journal.reopen(partial)
        existing = _read_errors(errors_path)
        new = unfolded_errors(read_journal(partial)[1], existing)
        if new:
            # Marked first: if we die after the write, a rerun skips these.
            journal.append([FOLDED])
            write_json(errors_path, existing + new)
        journal.close()


def _flush_at_exit(step_dir, pid):
    """atexit hook of a writer that was neither finalized nor discarded."""
    if os.getpid() != pid:  # a forked child leaves this to its parent
        return
    try:
        _fold_errors(step_dir)
    except OSError:
        pass  # the folder has gone


def append_error(step_dir, error_dict):
    _add_errors(step_dir, [_sanitize_error(error_dict)])


def append_errors(step_dir, error_list, sanitize=True):
    """Batch-append multiple errors in a single read/write cycle. Pass
    sanitize=False to keep each error exactly as given."""
    if not error_list:
        return
    if sanitize:
        error_list = [_sanitize_error(e) for e in error_list]
    _add_errors(step_dir, list(error_list))


def errors_outside_bodies(errors_path, body_ids):
    """Entries of errors.json whose context.public_body_id is not in body_ids.
    A scoped (--public-body) run keeps these and replaces only its own bodies'
    errors. Entries without a public_body_id are dropped; a missing or
    unreadable file yields []."""
    try:
        prior = read_json(errors_path)
    except (OSError, ValueError):
        return []
    if not isinstance(prior, list):
        return []
    kept = []
    for e in prior:
        bid = (e.get("context") or {}).get("public_body_id") if isinstance(e, dict) else None
        if bid is not None and bid not in body_ids:
            kept.append(e)
    return kept


def retained_errors(previous, input_keys, processed_keys, *, document_key="doc_slug"):
    """Previous errors.json records a resumable run must keep.

    A non-forced rerun skips documents already processed. Their previous
    records are kept; the records of documents processed this run are replaced
    by the caller's new entries; records for documents no longer in the input
    are dropped, and run-level records (no document key in `context`) are left
    to be recomputed by the current run.
    """
    input_keys = set(input_keys)
    processed_keys = set(processed_keys)
    kept = []
    for error in previous if isinstance(previous, list) else []:
        if not isinstance(error, dict):
            continue
        context = error.get("context")
        doc_key = context.get(document_key) if isinstance(context, dict) else None
        if doc_key is None:
            continue
        if doc_key in input_keys and doc_key not in processed_keys:
            kept.append(error)
    return kept


def write_status(step_dir, record_count):
    write_json(
        Path(step_dir) / "pipeline-status.json",
        {
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "record_count": record_count,
        },
    )
