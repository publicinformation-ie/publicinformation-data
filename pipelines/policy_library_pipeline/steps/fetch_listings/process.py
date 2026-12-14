#!/usr/bin/env python3
import argparse
import hashlib
import sys
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

from lib.cli_utils import add_common_args
from lib.file_utils import read_json, write_json, write_status

from domain_model import normalize_url

STEP_NAME = "fetch_listings"
USER_AGENT = (
    "Mozilla/5.0 (compatible; PublicInformationPolicyLibrary/0.1; "
    "+https://data.publicinformation.ie)"
)
TIMEOUT_SECONDS = 30


def _error(error_type, message, context):
    return {
        "step": STEP_NAME,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "error_type": error_type,
        "error_message": message,
        "context": context,
    }


def default_fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.read()


def fetch_sources(sources: list, cache_dir, fetch_fn=None, accessed_on=None) -> tuple:
    """Fetch every source listing URL and cache its HTML.

    A failing source records a FetchFailed error and continues with other
    sources; it never aborts the run.
    """
    fetch_fn = fetch_fn or default_fetch
    accessed_on = accessed_on or date.today().isoformat()
    cache_dir = Path(cache_dir)
    results, errors = [], []

    for source in sources:
        listing_url = source["listing_url"]
        url_hash = hashlib.sha256(
            normalize_url(listing_url).encode("utf-8")).hexdigest()
        row = {
            **source,
            "fetch_ok": False,
            "cache_path": None,
            "url_hash": url_hash,
            "accessed_on": accessed_on,
            "error": None,
        }
        try:
            body = fetch_fn(listing_url)
            text = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else str(body)
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_path = cache_dir / f"{source['source_id']}.html"
            cache_path.write_text(text, encoding="utf-8")
            row["fetch_ok"] = True
            row["cache_path"] = f"cache/{source['source_id']}.html"
        except Exception as e:
            message = f"{type(e).__name__}: {e}"
            row["error"] = message
            errors.append(_error(
                "FetchFailed",
                f"Fetch failed for source {source['source_id']!r}: {message}",
                {
                    "source_id": source["source_id"],
                    "listing_url": listing_url,
                    "error": message,
                },
            ))
        results.append(row)
    return results, errors


def main():
    parser = argparse.ArgumentParser(
        description="Fetch official listing pages and cache them, recording per-source errors"
    )
    add_common_args(parser)
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    output_path = Path(args.output) if args.output else step_dir / "output.json"

    try:
        input_data = read_json(args.input)
    except Exception as e:
        print(f"Fatal: could not read input: {e}", file=sys.stderr)
        sys.exit(1)

    if "sources" in input_data:
        sources = input_data.get("sources", [])
        seed_candidates = input_data.get("results", [])
    else:
        sources = input_data.get("results", [])
        seed_candidates = []

    results, errors = fetch_sources(sources, step_dir / "cache")
    write_json(output_path, {
        "metadata": {
            "step": STEP_NAME,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
        "results": results,
        "seed_candidates": seed_candidates,
    })
    write_json(step_dir / "errors.json", errors)
    write_status(step_dir, len(results))
    print(f"Wrote {len(results)} fetch records to {output_path} ({len(errors)} errors)")


if __name__ == "__main__":
    main()
