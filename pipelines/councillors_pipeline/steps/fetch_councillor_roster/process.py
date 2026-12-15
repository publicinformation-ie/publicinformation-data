#!/usr/bin/env python3
"""Fetch the current councillor roster from contactyourtd.ie.

For each local authority: fetch the council page, then each LEA page.
One raw record per councillor. Emails and phone numbers are never stored.

Fail closed: a count or name mismatch writes an error and skips that LEA.
A council unmapped in `council_map.json`, a mapped authority the site does
not list, or an index page with no council links is fatal.

Councillor names come from contactyourtd.ie, an independent, manually
maintained aggregator that is not an official source. Its list may lag
resignations and co-options. Treat each suggestion as a lead to confirm,
not as proof.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args, merge_replacing_body
from lib.file_utils import append_error, read_json, write_json, write_status
from lib.http_utils import fetch

from steps.fetch_councillor_roster.parsing import (
    RosterLayoutChanged,
    parse_council_page,
    parse_index,
    parse_lea_page,
)

STEP_NAME = "fetch_councillor_roster"
BASE = "https://www.contactyourtd.ie"
SOURCE = "contactyourtd.ie"


class CouncilMapError(Exception):
    """council_map.json does not cover the site index or our authorities."""


class RosterFetchFailed(Exception):
    """The index page itself could not be fetched (fatal: without it no
    council can be trusted to have been seen at all)."""


def _error(error_type: str, message: str, **context) -> dict:
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def load_council_map(path: Path) -> dict[str, str]:
    """contactyourtd council slug -> our authority slug."""
    data = read_json(path)
    return {str(k): str(v) for k, v in data.items()}


def check_council_map(council_map: dict[str, str], index_slugs: list[str],
                      authority_slugs: set[str]) -> None:
    missing = [s for s in index_slugs if s not in council_map]
    unmapped = sorted(authority_slugs - set(council_map.values()))
    if missing or unmapped:
        parts = []
        if missing:
            parts.append(
                "councils on the index missing from council_map.json: "
                + ", ".join(missing))
        if unmapped:
            parts.append(
                "authorities with no council_map.json entry: "
                + ", ".join(unmapped))
        raise CouncilMapError("; ".join(parts))


def fetch_html(url: str) -> str:
    response = fetch("GET", url)
    response.raise_for_status()
    return response.text


def run(input_data: dict, council_map: dict[str, str], fetcher=fetch_html,
        public_body: int | None = None) -> tuple[list[dict], list[dict]]:
    """Return (raw records, errors); never writes files.

    `CouncilMapError`, `RosterLayoutChanged` and `RosterFetchFailed`
    (index page only) propagate (fatal).
    """
    authorities = input_data.get("results") or input_data.get("public_bodies") or []
    authority_slugs = {a["slug"] for a in authorities}
    fetched_at = datetime.now(timezone.utc).isoformat()

    records: list[dict] = []
    errors: list[dict] = []

    index_url = f"{BASE}/councillors"
    try:
        index_html = fetcher(index_url)
    except Exception as exc:
        raise RosterFetchFailed(
            f"could not fetch {index_url}: {exc}") from exc

    index_slugs = parse_index(index_html)  # RosterLayoutChanged propagates
    check_council_map(council_map, index_slugs, authority_slugs)  # fatal

    council_by_authority = {v: k for k, v in council_map.items()}
    selected = [a for a in authorities
                if public_body is None or a["public_body_id"] == public_body]

    for auth in selected:
        authority_slug = auth["slug"]
        council_slug = council_by_authority[authority_slug]
        council_url = f"{BASE}/councillors/council/{council_slug}"
        ctx = {"authority_slug": authority_slug,
               "public_body_id": auth["public_body_id"],
               "council_slug": council_slug}
        try:
            council_html = fetcher(council_url)
        except Exception as exc:
            errors.append(_error("PageFetchFailed",
                                 f"could not fetch {council_url}: {exc}",
                                 url=council_url, **ctx))
            continue

        page = parse_council_page(council_html)
        if not page["leas"]:
            errors.append(_error(
                "NoLeasFound",
                f"council page {council_url} lists no LEA pages", **ctx))
            continue
        last_update = page["last_update"]
        if last_update is None:
            errors.append(_error(
                "LastUpdateMissing",
                f"council page {council_url} has no parseable Last update date",
                **ctx))

        for lea in page["leas"]:
            lea_url = (f"{BASE}/councillors/district/"
                       f"{lea.get('kind', 'lea')}/{lea['lea_slug']}")
            lea_ctx = {**ctx, "lea_name": lea["lea_name"],
                       "lea_slug": lea["lea_slug"]}
            try:
                lea_html = fetcher(lea_url)
            except Exception as exc:
                errors.append(_error("PageFetchFailed",
                                     f"could not fetch {lea_url}: {exc}",
                                     url=lea_url, **lea_ctx))
                continue

            parsed = parse_lea_page(lea_html)
            csv_rows, cards = parsed["csv_rows"], parsed["cards"]
            if not (len(csv_rows) == len(cards) == lea["count"]):
                errors.append(_error(
                    "LeaCountMismatch",
                    f"LEA {lea['lea_slug']}: csv_rows={len(csv_rows)} "
                    f"cards={len(cards)} expected={lea['count']}",
                    csv_rows=len(csv_rows), cards=len(cards),
                    expected=lea["count"], **lea_ctx))
                continue
            if not csv_rows:
                errors.append(_error(
                    "EmptyRoster",
                    f"LEA {lea['lea_slug']} has no CSV rows", **lea_ctx))
                continue

            mismatch = None
            for pos, (row, card) in enumerate(zip(csv_rows, cards)):
                csv_name = f"{row['first_name']} {row['last_name']}"
                if csv_name != card["name"]:
                    mismatch = (pos, csv_name, card["name"])
                    break
            if mismatch is not None:
                pos, csv_name, card_name = mismatch
                errors.append(_error(
                    "CsvCardNameMismatch",
                    f"LEA {lea['lea_slug']} position {pos}: "
                    f"csv name {csv_name!r} != card name {card_name!r}",
                    position=pos, csv_name=csv_name, card_name=card_name,
                    **lea_ctx))
                continue

            for row, card in zip(csv_rows, cards):
                if card["party_code"] is None:
                    errors.append(_error(
                        "PartyCodeMissing",
                        f"no party badge for {card['name']!r} "
                        f"in LEA {lea['lea_slug']}",
                        name=card["name"], **lea_ctx))
                records.append({
                    "authority_slug": authority_slug,
                    "public_body_id": auth["public_body_id"],
                    "council_slug": council_slug,
                    "lea_name": lea["lea_name"],
                    "lea_slug": lea["lea_slug"],
                    "first_name": row["first_name"],
                    "last_name": row["last_name"],
                    "party_code": card["party_code"],
                    "source_url": lea_url,
                    "council_last_update": last_update,
                    "fetched_at": fetched_at,
                })
    return records, errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output)
    errors_path = step_dir / "errors.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(errors_path, [])

    input_data = read_json(args.input)
    council_map = load_council_map(step_dir / "council_map.json")
    try:
        records, errors = run(input_data, council_map, fetcher=fetch_html,
                              public_body=args.public_body)
    except (CouncilMapError, RosterLayoutChanged, RosterFetchFailed) as exc:
        etype = ("PageFetchFailed" if isinstance(exc, RosterFetchFailed)
                 else type(exc).__name__)
        append_error(step_dir, _error(etype, str(exc),
                                      public_body_id=args.public_body))
        print(f"Fatal: {etype}: {exc}", file=sys.stderr)
        sys.exit(1)

    for entry in errors:
        append_error(step_dir, entry)

    # Fail closed: never overwrite a good output with an empty/partial one.
    # A scoped run whose council page failed (or produced no records) keeps
    # the existing output untouched; a full run with no records at all is
    # a site/layout change, not a roster.
    body_failed = args.public_body is not None and any(
        e["error_type"] in ("PageFetchFailed", "NoLeasFound")
        and e["context"].get("public_body_id") == args.public_body
        for e in errors)
    if not records or body_failed:
        print("Fatal: refusing to write an empty or fetch-failed roster "
              f"({len(records)} record(s), {len(errors)} error(s))",
              file=sys.stderr)
        sys.exit(1)

    results = records
    if args.public_body is not None and output_path.exists():
        existing = read_json(output_path).get("results", [])
        results = merge_replacing_body(existing, records, args.public_body)

    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "source": SOURCE,
            "official": False,
        },
        "results": results,
    })
    write_status(step_dir, len(results))
    print(f"Wrote {len(results)} councillor record(s) to {output_path}; "
          f"{len(errors)} error(s)")


if __name__ == "__main__":
    main()
