#!/usr/bin/env python3
"""Keep every published motion as it is and add motions from new files only.

Motions come from a language model, so extracting a file again gives other
words, and motion numbers follow the record order. Published motions are
therefore the source of truth for the files they came from: this step reads
them from the last commit and lets the pipeline add files, never replace them.
Free and deterministic: no model calls."""
import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

from steps.export_motions.process import HELD_BACK_PATH, load_held_back

STEP_NAME = "keep_published_motions"
PUBLISHED_DIR = "public/motions"
MANIFEST_PATH = "public/latest/motions/manifest.json"

REPEAT_THRESHOLD = 0.7    # word overlap (Jaccard) of draft and signed copies
MIN_COMMITTEE_WORDS = 5
_GARBLED = re.compile("[\x80-\x9f]|â€|Ã.")


def _git(repo_root, *args):
    result = subprocess.run(["git", "-C", str(repo_root), *args], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def _git_json(repo_root, ref, path):
    # --filters gives the real content of a Git LFS file, not its pointer.
    raw = _git(repo_root, "cat-file", "--filters", f"{ref}:{path}")
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"{ref}:{path} is not JSON; run `git lfs pull`") from exc


def load_published(repo_root, ref="HEAD"):
    """Published motions at a commit. The working tree is not used: it may
    hold output of an earlier run that nobody has reviewed."""
    paths = _git(repo_root, "ls-tree", "--name-only", ref, f"{PUBLISHED_DIR}/").decode().split("\n")
    published = []
    for path in sorted(p for p in paths if p.endswith(".json") and not p.endswith("/index.json")):
        published += _git_json(repo_root, ref, path)["motions"]
    total = _git_json(repo_root, ref, MANIFEST_PATH)["total_motions"]
    if len(published) != total:
        raise ValueError(f"{PUBLISHED_DIR} has {len(published)} motions at {ref} "
                         f"but the manifest says {total}")
    return published


def _norm(text):
    return " ".join((text or "").lower().split())


def _plain(text):
    return re.sub(r"\W+", " ", (text or "").lower()).strip()


def _words(motion):
    return set(_plain(motion["motion_text"]).split())


def _split_id(motion_id):
    meeting, number = motion_id.rsplit("/m", 1)
    return meeting, int(number)


def similar(a, b):
    return len(a & b) / max(1, len(a | b)) > REPEAT_THRESHOLD


def _confirmed_in_minutes(motion, plain_text):
    words = _plain(motion["motion_text"]).split()
    return (len(motion["motion_text"].split()) >= MIN_COMMITTEE_WORDS
            and " ".join(words[:6]) in plain_text)


def load_retired_ids(path=HELD_BACK_PATH):
    """Ids of motions that were published and then removed."""
    path = Path(path)
    return list(read_json(path).get("retired_motion_ids", {})) if path.exists() else []


def keep_published(published, canonical, texts, duplicates, held_back, retired_ids=()):
    """Return (records, errors, metadata). `texts` is {file_url: minutes text},
    `duplicates` the notes of dedupe_minutes_files, `held_back` the
    (bodies, file_urls) pair of export_motions, `retired_ids` motion ids that
    are never given to another motion."""
    held_bodies, held_files = held_back
    published_by_file = defaultdict(set)
    published_dates, file_words = set(), defaultdict(list)
    seen, highest, near = defaultdict(set), Counter(), defaultdict(list)
    for m in published:
        meeting, number = _split_id(m["motion_id"])
        published_by_file[m["source_file_url"]].add(_norm(m["motion_text"]))
        seen[meeting].add(_norm(m["motion_text"]))
        highest[meeting] = max(highest[meeting], number)
        near[meeting].append((m["source_file_url"], _words(m)))
        published_dates.add((m["source_file_url"], m["meeting_date"]))
        file_words[m["source_file_url"], m["public_body_id"], m["meeting_date"]].append(_words(m))
    published_meetings = set(highest)
    for motion_id in retired_ids:
        meeting, number = _split_id(motion_id)
        highest[meeting] = max(highest[meeting], number)
    copies = defaultdict(set)  # new upload -> the published files it copies
    for d in duplicates:
        old, kept = d["context"]["file_url"], d["context"]["kept_file_url"]
        if old in published_by_file and kept not in published_by_file:
            copies[kept].add(old)

    plain_texts = {}
    ids = {m["motion_id"] for m in published}
    added, errors, left_out = [], [], Counter()
    pipeline_by_file = defaultdict(set)
    for m in canonical:
        if m["source_file_url"] in published_by_file:
            pipeline_by_file[m["source_file_url"]].add(_norm(m["motion_text"]))
    # Files whose published motions the pipeline still has word for word. Their
    # other motions were left out before, so the checks can be repeated. In a
    # file that was extracted again, they would mostly be new wordings.
    unchanged = {u for u, texts_ in published_by_file.items() if texts_ <= pipeline_by_file.get(u, set())}
    left_in_published = []

    def hold(error_type, message, m):
        left_out[error_type] += 1
        errors.append({
            "error_type": error_type, "error_message": message, "step": STEP_NAME,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "context": {"public_body_id": m["public_body_id"],
                        "file_url": m["source_file_url"],
                        "meeting_date": m["meeting_date"],
                        "motion_text": m["motion_text"]},
        })

    def problem(m):
        """(error_type, message) if a person must check the motion, else None."""
        url = m["source_file_url"]
        if any(_GARBLED.search(m.get(k) or "") for k in ("motion_text", "proposer", "seconder")):
            return "GarbledText", "text has wrongly decoded characters"
        if url not in plain_texts:
            plain_texts[url] = _plain(texts.get(url))
        if m["meeting_type"] == "committee" and not _confirmed_in_minutes(m, plain_texts[url]):
            return ("CommitteeMotionNotConfirmed",
                    f"committee motion not found in the minutes, or under {MIN_COMMITTEE_WORDS} words")
        meeting, _ = _split_id(m["motion_id"])
        if any(similar(_words(m), other) for file, other in near[meeting] if file != url):
            return "RepeatedMotion", "same motion in another copy of the minutes"

    for m in canonical:
        url = m["source_file_url"]
        meeting, _ = _split_id(m["motion_id"])
        held = m["public_body_id"] in held_bodies or url in held_files
        if url in published_by_file:
            # By date, not id: some committee slugs have changed.
            if held:
                continue
            if (url, m["meeting_date"]) not in published_dates:
                hold("UnpublishedMeetingInPublishedFile",
                     "the file is published but has no published motion of this meeting", m)
            elif url in unchanged:
                left_in_published.append(m)
            continue
        if held:
            left_out["HeldBack"] += 1
            continue
        originals = [words for old in copies.get(url, ())
                     for words in file_words.get((old, m["public_body_id"], m["meeting_date"]), [])]
        if originals:
            if any(similar(_words(m), other) for other in originals):
                left_out["CopyOfPublishedDocument"] += 1
            else:
                hold("UnmatchedMotionInCopy",
                     "not found among the published motions of the copied document", m)
            continue
        if _norm(m["motion_text"]) in seen[meeting]:
            left_out["AlreadyPublished"] += 1
            continue
        found = problem(m)
        if found:
            hold(*found, m)
            continue
        near[meeting].append((url, _words(m)))
        if meeting in published_meetings:
            highest[meeting] += 1
            m = {**m, "motion_id": f"{meeting}/m{highest[meeting]:03d}"}
        if m["motion_id"] in ids:
            raise ValueError(f"motion_id used twice: {m['motion_id']}")
        ids.add(m["motion_id"])
        added.append(m)

    # After the additions, so a repeat of an added motion is found too.
    for m in left_in_published:
        meeting, _ = _split_id(m["motion_id"])
        if _norm(m["motion_text"]) in seen[meeting]:
            continue
        own = file_words.get((m["source_file_url"], m["public_body_id"], m["meeting_date"]), [])
        if any(similar(_words(m), other) for other in own):
            continue  # a new wording of a published motion
        found = problem(m)
        if found:
            hold(*found, m)

    return published + added, errors, {
        "published": len(published),
        "added": len(added),
        "left_out": dict(left_out),
        # For information: the published version of these files is kept.
        "published_files_with_different_pipeline_output": sorted(
            u for u, found in pipeline_by_file.items() if found != published_by_file[u]),
    }


def run(input_path, output_path, step_dir, repo_root, ref="HEAD"):
    steps = Path(step_dir).parent
    texts = defaultdict(str)
    for r in read_json(steps / "classify_meeting_scope" / "output.json")["results"]:
        texts[r["file_url"]] += " " + (r.get("text") or "")
    duplicates = read_json(steps / "dedupe_minutes_files" / "output.json")["metadata"]["duplicates"]
    records, errors, meta = keep_published(
        load_published(repo_root, ref), read_json(input_path)["results"],
        texts, duplicates, load_held_back(), load_retired_ids())
    write_json(output_path, {
        "metadata": {"step": STEP_NAME,
                     "completed_at": datetime.now(timezone.utc).isoformat(),
                     "published_ref": _git(repo_root, "rev-parse", ref).decode().strip(),
                     **meta},
        "results": records,
    })
    write_json(Path(step_dir) / "errors.json", errors)
    write_status(step_dir, len(records))
    return meta


def main():
    parser = argparse.ArgumentParser(
        description="Keep published motions and add motions from new files (deterministic)")
    # --public-body has no effect: canonicalize_motions already scoped its own
    # output, and every other body's published motions must stay.
    add_common_args(parser)
    parser.add_argument("--published-ref", default="HEAD",
                        help="commit that holds the published motions (default HEAD)")
    args = parser.parse_args()

    step_dir = Path(__file__).resolve().parent
    try:
        meta = run(args.input, args.output, step_dir, step_dir.parents[3], args.published_ref)
    except Exception as e:
        print(f"Fatal: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"Kept {meta['published']} published motions, added {meta['added']}, "
          f"left out {meta['left_out']}")


if __name__ == "__main__":
    main()
