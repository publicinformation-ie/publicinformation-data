#!/usr/bin/env python3
"""Discovery replay: do old and new code find the same files and page hashes?

First save the pages (plain GETs, no paid calls) into a folder that is not
committed, then replay old and new fingerprint_disclosure_pages and
find_disclosure_files on those bytes in temporary directories. Bodies that
html_logs.json says to extract are left out of the comparison. Exit 0 when the
rest are identical, 1 when not, 2 when a page was never saved.

    uv run python scripts/replay_foi_discovery.py --pages DIR --save
    uv run python scripts/replay_foi_discovery.py --pages DIR
    uv run python scripts/replay_foi_discovery.py --pages DIR --html-logs other_list.json --save

``--save`` fetches only pages the folder does not have yet.
"""
import argparse
import base64
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts import foi_replay_common as common  # noqa: E402

_STEPS = ("fingerprint_disclosure_pages", "find_disclosure_files")


class CachedPages:
    """Stands in for lib.http_utils.fetch: answers from a folder of saved pages.

    With ``real`` set, a page that is not saved is fetched and saved, errors
    included; without it, it is recorded as a miss.
    """

    def __init__(self, folder, real):
        self.folder, self.real = Path(folder), real
        self.folder.mkdir(parents=True, exist_ok=True)

    def __call__(self, method, url, **kwargs):
        path = self.folder / f"{hashlib.sha256(f'{method} {url}'.encode()).hexdigest()}.json"
        if not path.exists():
            if self.real is None:
                path.with_suffix(".miss").write_text(f"{method} {url}")
                raise LookupError(f"page not saved: {url}")
            try:
                r = self.real(method, url, **kwargs)
                saved = {"url": r.url, "status_code": r.status_code, "encoding": r.encoding,
                         "headers": dict(r.headers), "text": r.text,
                         "content": base64.b64encode(r.content).decode()}
            except Exception as error:
                saved = {"error": type(error).__name__, "message": str(error)}
            partial = path.with_suffix(f".{os.getpid()}.{id(saved)}.tmp")
            partial.write_text(json.dumps(saved), encoding="utf-8")
            os.replace(partial, path)
        saved = json.loads(path.read_text(encoding="utf-8"))
        if "error" in saved:
            raise type(saved["error"], (Exception,), {})(saved["message"])
        return _Saved(saved)

    def misses(self):
        return sorted(p.read_text() for p in self.folder.glob("*.miss"))


class _Saved:
    def __init__(self, saved):
        self.url, self.status_code, self.encoding = saved["url"], saved["status_code"], saved["encoding"]
        self.headers, self.text = saved["headers"], saved["text"]
        self.content = base64.b64decode(saved["content"])
        self.ok = self.status_code < 400


def _run_step(tree: str, pages: str, mode: str, *args: str):
    """In a child process: run one step of ``tree`` with fetch replaced."""
    pipeline = Path(tree) / common.PIPELINE
    sys.path[:0] = [str(pipeline), str(Path(tree) / "src")]
    import lib.http_utils

    lib.http_utils.fetch = CachedPages(pages, lib.http_utils.fetch if mode == "save" else None)
    script = str(pipeline / "steps" / args[0] / "process.py")
    sys.argv = [script, *args[1:]]
    runpy.run_path(script, run_name="__main__")


def replay(ref: str, source: bytes, work: Path, pages: Path, mode: str, html_logs: Path | None) -> dict:
    """{step: {"results": [...], "errors": [...]}} for the code at ``ref``."""
    tree = common.make_tree(ref, work / "tree")
    steps = tree / common.PIPELINE / "steps"
    if html_logs:
        shutil.copyfile(html_logs, steps / "find_disclosure_files" / "html_logs.json")
    for step in _STEPS:
        (steps / step / "output.json").unlink(missing_ok=True)
    previous = steps / "find_disclosure_pages" / "output.json"
    previous.write_bytes(source)

    out = {}
    with open(work / "run.log", "w") as log:
        for step in _STEPS:
            output = steps / step / "output.json"
            result = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--run-step", str(tree), str(pages), mode,
                 step, "--input", str(previous), "--output", str(output), "--force"],
                stdout=log, stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError(f"{step} failed for {ref}; see {work / 'run.log'}")
            errors = [{k: v for k, v in e.items() if k != "timestamp"}
                      for e in json.loads((steps / step / "errors.json").read_text())]
            out[step] = {"results": json.loads(output.read_text())["results"],
                         "errors": sorted(errors, key=lambda e: json.dumps(e, sort_keys=True))}
            previous = output
    return out


def _listed(tree: Path) -> set[int]:
    path = tree / common.PIPELINE / "steps" / "find_disclosure_files" / "html_logs.json"
    entries = json.loads(path.read_text()) if path.exists() else {}
    return {int(k) for k, v in entries.items() if v.get("action") == "extract"}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--run-step"]:
        return _run_step(*argv[1:])

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pages", type=Path, required=True, help="folder of saved pages (do not commit)")
    parser.add_argument("--save", action="store_true", help="fetch and save the pages that are missing")
    parser.add_argument("--old", default="origin/main", help="git ref of the old code")
    parser.add_argument("--new", default=common.WORKTREE, help="git ref of the new code, or 'worktree'")
    parser.add_argument("--input-ref", default="HEAD", help="git ref of the committed list of disclosure pages")
    parser.add_argument("--html-logs", type=Path, help="use this html_logs.json for the new code")
    parser.add_argument("--work", type=Path, help="keep the run in this new or empty folder")
    args = parser.parse_args(argv)

    pages = args.pages.resolve()
    source = common.committed(args.input_ref, "find_disclosure_pages")
    print(f"Input: {len(json.loads(source)['results'])} disclosure pages from {args.input_ref}")
    pages.mkdir(parents=True, exist_ok=True)
    for miss in pages.glob("*.miss"):
        miss.unlink()

    with tempfile.TemporaryDirectory() as tmp:
        work = args.work or Path(tmp)
        sides = {}
        for side, ref in (("old", args.old), ("new", args.new)):
            (work / side).mkdir(parents=True)
            sides[side] = replay(ref, source, work / side, pages, "save" if args.save else "replay",
                                 args.html_logs.resolve() if args.html_logs and side == "new" else None)
            counts = ", ".join(f"{step}: {len(v['results'])} records, {len(v['errors'])} errors"
                               for step, v in sides[side].items())
            print(f"{side} ({ref}): {counts}")
        skip = _listed(work / "new" / "tree")

    if CachedPages(pages, None).misses():
        print("Pages not saved (run with --save):\n  " + "\n  ".join(CachedPages(pages, None).misses()))
        return 2
    total = 0
    for step in _STEPS:
        for kind in ("results", "errors"):
            bodies = common.diff_records(sides["old"][step][kind], sides["new"][step][kind], skip)
            total += len(bodies)
            if bodies:
                print(f"{step} {kind} differ for bodies: {bodies}")
    print(f"{total} difference(s); {len(skip)} listed bodies left out")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
