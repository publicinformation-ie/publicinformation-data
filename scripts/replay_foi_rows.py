#!/usr/bin/env python3
"""Row replay: do old and new code publish the same rows from the same input?

Takes the committed transform_disclosure_files output, runs
assess_table_structure to extract_disclosures_deduplicate with two versions of
the code in temporary directories, writes the per-body files each would
publish, and compares them byte for byte. Nothing in the checkout is written.
No network and no paid calls. Exit 0 when identical, 1 when not.

    uv run python scripts/replay_foi_rows.py                      # origin/main against the working tree
    uv run python scripts/replay_foi_rows.py --new origin/main    # old against old
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts import foi_replay_common as common  # noqa: E402

_STEPS = ("assess_table_structure", "normalize_disclosure_cells", "filter_phantom_rows",
          "extract_disclosures_detect_header_row", "extract_disclosures_normalize_header",
          "extract_disclosures_split_combined_columns", "extract_disclosures_normalize_rows",
          "extract_disclosures_canonicalize", "extract_disclosures_canonicalize_rows",
          "extract_disclosures_deduplicate")

_WRITE_PARTS = """
import json, sys
from lib.foi_dataset import write_parts
with open(sys.argv[1], encoding="utf-8") as f:
    rows = json.load(f)["results"]
write_parts(rows, sys.argv[2])
print(len(rows))
"""


def replay(ref: str, source: bytes, work: Path) -> tuple[Path, int]:
    """(folder of per-body files, row count) for the code at ``ref``."""
    tree = common.make_tree(ref, work / "tree")
    steps = tree / common.PIPELINE / "steps"
    for step in _STEPS:
        (steps / step / "output.json").unlink(missing_ok=True)
    (steps / "transform_disclosure_files" / "output.json").write_bytes(source)

    # As the pipeline runner sets it: some steps import 'steps.<name>...'
    env = {**os.environ, "PYTHONPATH": f"{tree / common.PIPELINE}{os.pathsep}{tree / 'src'}"}
    with open(work / "run.log", "w") as log:
        previous = steps / "transform_disclosure_files" / "output.json"
        for step in _STEPS:
            output = steps / step / "output.json"
            result = subprocess.run(
                [sys.executable, str(steps / step / "process.py"),
                 "--input", str(previous), "--output", str(output), "--force"],
                env=env, stdout=log, stderr=subprocess.STDOUT)
            if result.returncode or not output.exists():
                raise RuntimeError(f"{step} failed for {ref}; see {work / 'run.log'}")
            previous = output

    out = work / "bodies"
    written = subprocess.run(
        [sys.executable, "-c", _WRITE_PARTS, str(steps / _STEPS[-1] / "output.json"), str(out)],
        env=env, check=True, capture_output=True, text=True)
    return out, int(written.stdout)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--old", default="origin/main", help="git ref of the old code")
    parser.add_argument("--new", default=common.WORKTREE, help="git ref of the new code, or 'worktree'")
    parser.add_argument("--input-ref", default="HEAD", help="git ref of the committed input, used for both sides")
    parser.add_argument("--work", type=Path, help="keep the run in this new or empty folder")
    args = parser.parse_args(argv)

    source = common.committed(args.input_ref, "transform_disclosure_files")
    print(f"Input: {len(json.loads(source)['results'])} transform records from {args.input_ref}")
    with tempfile.TemporaryDirectory() as tmp:
        work = args.work or Path(tmp)
        sides = {}
        for side, ref in (("old", args.old), ("new", args.new)):
            (work / side).mkdir(parents=True)
            sides[side] = replay(ref, source, work / side)
            print(f"{side} ({ref}): {len(list(sides[side][0].iterdir()))} per-body files, "
                  f"{sides[side][1]} rows")
        differences = common.diff_files(sides["old"][0], sides["new"][0])
    for line in differences:
        print(line)
    print(f"{len(differences)} per-body file(s) differ")
    return 1 if differences else 0


if __name__ == "__main__":
    sys.exit(main())
