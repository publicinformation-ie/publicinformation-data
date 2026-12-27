#!/usr/bin/env python3
"""Remove personal details from tracked files.

Listed email and home addresses go from every file (see src/lib/redact_emails.py), and
any JSON string or CSV cell holding a PPS number or date of birth (see src/lib/redact_personal.py).

Run from the repository root. ``--check`` only lists the files and exits 1.
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.lib.redact_emails import redact_emails  # noqa: E402
from src.lib.redact_personal import redact_personal_csv, redact_personal_json  # noqa: E402


def main(argv: list[str]) -> int:
    check = "--check" in argv
    names = subprocess.run(["git", "ls-files", "-z"], capture_output=True,
                           text=True, check=True).stdout.split("\0")
    changed = []
    for name in filter(None, names):
        path = Path(name)
        if not path.is_file():
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        redacted = redact_emails(text)
        if path.suffix in (".json", ".ndjson", ".jsonld"):
            edges = '"|' if path.parent.name == "ocr_cache" else '"'
            redacted = redact_personal_json(redacted, edges)
        elif path.suffix == ".csv":
            redacted = redact_personal_csv(redacted)
        if redacted != text:
            changed.append(name)
            if not check:
                path.write_bytes(redacted.encode("utf-8"))
    for name in changed:
        print(name)
    print(f"{len(changed)} files {'hold personal details' if check else 'redacted'}")
    return 1 if check and changed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
