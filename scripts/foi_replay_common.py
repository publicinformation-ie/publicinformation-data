"""Shared parts of the FOI replays: copies of the code to run, and comparisons."""
import io
import json
import shutil
import subprocess
import tarfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PIPELINE = "pipelines/foi_pipeline"
WORKTREE = "worktree"

# Not needed to run a step, and large
_SKIPPED = ("ocr_cache", "eval", "tests", "experiments", "evaluation", "cache")
# Left behind by runs; a replay starts without them
_RUN_FILES = ("errors.json", "dirty_ids.json", "pipeline-status.json", "html_candidates.json")


def _git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout


def make_tree(ref: str, dest: Path) -> Path:
    """A copy of src/ and the FOI pipeline at ``ref``, or of the working tree."""
    if ref == WORKTREE:
        names = _git("ls-files", "-z", "-co", "--exclude-standard", "src", PIPELINE).decode().split("\0")
        for name in filter(None, names):
            if set(Path(name).parts) & set(_SKIPPED) or not (REPO / name).is_file():
                continue
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / name, target)
    else:
        excludes = [f":(exclude,glob){PIPELINE}/**/{name}/**" for name in _SKIPPED]
        data = _git("archive", "--format=tar", ref, "src", PIPELINE, *excludes)
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            tar.extractall(dest, filter="data")
    (dest / ".git").mkdir(parents=True)  # the runner finds the repo root by this
    for name in _RUN_FILES:
        for path in (dest / PIPELINE / "steps").glob(f"*/{name}"):
            path.unlink()
    return dest


def committed(ref: str, step: str) -> bytes:
    """A step's committed output.json."""
    return _git("show", f"{ref}:{PIPELINE}/steps/{step}/output.json")


def diff_files(old: Path, new: Path) -> list[str]:
    """One line for each file that is not byte-identical in the two folders."""
    names = {p.name for p in Path(old).iterdir()} | {p.name for p in Path(new).iterdir()}
    out = []
    for name in sorted(names):
        a, b = Path(old) / name, Path(new) / name
        if not b.exists():
            out.append(f"{name}: only in old")
        elif not a.exists():
            out.append(f"{name}: only in new")
        elif a.read_bytes() != b.read_bytes():
            out.append(f"{name}: changed")
    return out


def diff_records(old: list, new: list, skip_ids: set) -> list:
    """Body ids whose records differ. Order matters within a body, not between bodies."""

    def by_body(records):
        out: dict = {}
        for record in records:
            body = record.get("public_body_id", (record.get("context") or {}).get("public_body_id"))
            out.setdefault(body, []).append(json.dumps(record, sort_keys=True))
        return out

    a, b = by_body(old), by_body(new)
    return sorted((i for i in set(a) | set(b) if i not in skip_ids and a.get(i) != b.get(i)),
                  key=str)
