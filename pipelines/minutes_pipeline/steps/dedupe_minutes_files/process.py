#!/usr/bin/env python3
"""Drop repeated copies of the same minutes document within one body.

Two records are the same document when they share a file URL, have identical
text, or have the same file name and near-identical text. Of each group the
step keeps the latest upload. Free and deterministic: no model calls."""
import argparse
import hashlib
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from lib.cli_utils import add_common_args, filter_by_public_body, merge_replacing_body
from lib.file_utils import read_json, write_json, write_status

STEP_NAME = "dedupe_minutes_files"

MIN_TEXT_CHARS = 200        # shorter texts never match by text
SHINGLE_WORDS = 5           # same-name files are compared on 5-word shingles
SHINGLE_CAP = 3000          # of their first 3000 words
SIMILARITY_THRESHOLD = 0.6  # Jaccard; a real OCR'd re-upload scores ~0.8, distinct meetings ~0.03

_UPLOAD_MONTH = re.compile(r"/((?:19|20)\d\d)-(0[1-9]|1[0-2])/")
_DRUPAL_SUFFIX = re.compile(r"_(\d+)$")


def _basename(url):
    return unquote(urlparse(url).path.rsplit("/", 1)[-1])


def _stem(url):
    stem = re.sub(r"\.[a-z0-9]{2,5}$", "", _basename(url).lower())
    return " ".join(stem.split())


def file_name_key(url):
    """File name without extension and without a Drupal re-upload suffix (_0, _1, ...)."""
    return _DRUPAL_SUFFIX.sub("", _stem(url))


def _norm_text(record):
    return " ".join((record.get("text") or "").split())


def _shingles(record):
    words = re.findall(r"\w+", (record.get("text") or "").lower())[:SHINGLE_CAP]
    n = SHINGLE_WORDS
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def similarity(a, b):
    """Jaccard overlap of word shingles: robust to OCR noise and to repeated passages."""
    sa, sb = _shingles(a), _shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def upload_rank(record, index):
    """Sort key: the larger key is the later (or fuller) copy."""
    url = record.get("file_url") or ""
    m = _UPLOAD_MONTH.search(urlparse(url).path)
    month = f"{m.group(1)}-{m.group(2)}" if m else ""
    s = _DRUPAL_SUFFIX.search(_stem(url))
    suffix = int(s.group(1)) if s else -1
    n_motions = len(record.get("motions") or [])
    return (month, suffix, n_motions, url, index)


class _UnionFind:
    def __init__(self, n):
        self.parent = list(range(n))

    def find(self, i):
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _link_body(records, idxs, uf):
    by_url, by_hash, by_name = {}, {}, {}
    for i in idxs:
        r = records[i]
        url = r.get("file_url")
        if url:
            # One year file gives a record per meeting; those are not copies.
            key = (url, r.get("meeting_part"))
            if key in by_url:
                uf.union(by_url[key], i)
            else:
                by_url[key] = i
        text = _norm_text(r)
        if len(text) >= MIN_TEXT_CHARS:
            h = hashlib.sha1(text.encode()).hexdigest()
            if h in by_hash:
                uf.union(by_hash[h], i)
            else:
                by_hash[h] = i
        if url:
            by_name.setdefault(file_name_key(url), []).append(i)
    for members in by_name.values():
        distinct = [i for i in members if len(_norm_text(records[i])) >= MIN_TEXT_CHARS]
        for a_pos, a in enumerate(distinct):
            for b in distinct[a_pos + 1:]:
                if uf.find(a) == uf.find(b):
                    continue
                if records[a].get("meeting_part") and records[a].get("file_url") == records[b].get("file_url"):
                    continue  # different meetings in one year file
                if similarity(records[a], records[b]) >= SIMILARITY_THRESHOLD:
                    uf.union(a, b)


def dedupe_records(input_records, body_id=None):
    """Return (kept_records, dropped_notes). Kept records keep input order.

    Each note has the errors.json shape (error_type DuplicateDocument) but is
    written to output.json metadata, because a duplicate is not a fault."""
    records = [r for r in input_records
               if body_id is None or str(r.get("public_body_id")) == str(body_id)]
    uf = _UnionFind(len(records))
    by_body = {}
    for i, r in enumerate(records):
        by_body.setdefault(r.get("public_body_id"), []).append(i)
    for idxs in by_body.values():
        _link_body(records, idxs, uf)

    groups = {}
    for i in range(len(records)):
        groups.setdefault(uf.find(i), []).append(i)
    keep = {}
    for members in groups.values():
        best = max(members, key=lambda i: upload_rank(records[i], i))
        for i in members:
            keep[i] = best

    now = datetime.now(timezone.utc).isoformat()
    kept, dropped = [], []
    for i, r in enumerate(records):
        if keep[i] == i:
            kept.append(r)
            continue
        winner = records[keep[i]]
        dropped.append({
            "error_type": "DuplicateDocument",
            "error_message": "another copy of this minutes document is kept",
            "step": STEP_NAME,
            "timestamp": now,
            "context": {
                "public_body_id": r.get("public_body_id"),
                "file_url": r.get("file_url"),
                "kept_file_url": winner.get("file_url"),
                "motions_dropped": len(r.get("motions") or []),
            },
        })
    return kept, dropped


def run(input_path, output_path, step_dir, public_body=None, force=False):
    input_data = filter_by_public_body(read_json(input_path), public_body)
    kept, dropped = dedupe_records(input_data.get("results", []), body_id=public_body)

    output_path = Path(output_path)
    if public_body is not None and not force and output_path.exists():
        existing = read_json(output_path)
        kept = merge_replacing_body(existing.get("results", []), kept, public_body)
        # Other bodies' notes stay with their records; keep_published_motions needs them.
        dropped = [d for d in existing.get("metadata", {}).get("duplicates", [])
                   if d["context"].get("public_body_id") != public_body] + dropped

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "total_records_output": len(kept),
            "duplicates_dropped": len(dropped),
            # Intended drops, not faults: kept out of errors.json so status
            # reports do not count them as pipeline errors.
            "duplicates": dropped,
        },
        "results": kept,
    })
    write_json(Path(step_dir) / "errors.json", [])
    write_status(step_dir, len(kept))
    return len(kept), len(dropped)


def main():
    parser = argparse.ArgumentParser(
        description="Drop repeated copies of the same minutes document (deterministic)")
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    try:
        count, n_dropped = run(args.input, args.output, step_dir,
                               public_body=args.public_body, force=args.force)
    except Exception as e:
        print(f"Fatal: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"Wrote {count} records to {args.output} ({n_dropped} duplicates dropped)")


if __name__ == "__main__":
    main()
