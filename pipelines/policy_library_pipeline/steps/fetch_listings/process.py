#!/usr/bin/env python3
import argparse
from pathlib import Path

from lib.cli_utils import add_common_args
from lib.file_utils import IncrementalWriter, write_status

STEP_NAME = "fetch_listings"
KEY_FIELD = "source_id"


def main():
    parser = argparse.ArgumentParser(description="Fetch official listing pages and cache them, recording per-source errors")
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    writer = IncrementalWriter(output_path, STEP_NAME, key_field=KEY_FIELD, force=args.force)
    count = writer.finalize()
    write_status(step_dir, count)
    print(f"Wrote {count} records to {output_path}")


if __name__ == "__main__":
    main()
