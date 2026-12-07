#!/usr/bin/env python3
"""Draw the frozen 30-file sample (10 new Meath, 10 existing Meath, 10 other).

Downloads the new Meath minutes from meath.ie into --work-dir; no paid calls.
Run with -I, because it reads downloaded files:
    uv run python -I <this file> --source-pipeline <main pipelines/minutes_pipeline> --work-dir <empty dir>
"""
import argparse
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent), str(HERE.parents[3] / "src")]

SWEEP = HERE.parent / "2026-10-07-motion-model-sweep"
SEED = 20261207
GROUPS = ("new_meath", "existing_meath", "other")
PER_GROUP = 10
CHUNKED_CHARS = 80_000
MIN_OCR_FILES = 3
MAX_PER_BODY = 2  # "other" group only
MEATH_DISTRICTS = ("Ashbourne", "Kells", "Laytown-Bettystown", "Navan", "Ratoath",
                   "Trim", None)  # None is the county council
LENGTH_QUOTA = (3, 4, 3)  # short, medium, long
FIELDS = ("file_url", "public_body_id", "municipal_district", "meeting_date",
          "link_text", "extractor", "text")


def _tuning_urls() -> set:
    tuned = json.loads((SWEEP / "sample.json").read_text())["files"]
    trial = json.loads((SWEEP / "meath_trial.json").read_text())["results"]
    return {f["file_url"] for f in tuned + trial}


def draw(pools: dict[str, list[dict]], seed: int) -> list[dict]:
    """Seeded, order-independent draw. Raises ValueError rather than relax a rule."""
    rng = random.Random(seed)
    seen = _tuning_urls()
    candidates, terciles = {}, {}
    for group in GROUPS:
        pool = []
        for record in sorted(pools[group], key=lambda r: r["file_url"]):
            if record["file_url"] not in seen:
                seen.add(record["file_url"])
                pool.append(record)
        candidates[group] = pool
        ranked = sorted(pool, key=lambda r: (len(r["text"]), r["file_url"]))
        for rank, record in enumerate(ranked):
            terciles[record["file_url"]] = rank * 3 // len(ranked)
    chosen = {group: [] for group in GROUPS}

    def eligible(group):
        picked = chosen[group]
        if len(picked) >= PER_GROUP:
            return []
        urls = {r["file_url"] for r in picked}
        bodies = [r["public_body_id"] for r in picked]
        return [r for r in candidates[group] if r["file_url"] not in urls
                and (group != "other" or bodies.count(r["public_body_id"]) < MAX_PER_BODY)]

    def deficit(group, tercile):
        have = sum(terciles[r["file_url"]] == tercile for r in chosen[group])
        return LENGTH_QUOTA[tercile] - have

    def force(wanted, rule):
        options = [(g, r) for g in GROUPS for r in eligible(g) if wanted(r)]
        if not options:
            raise ValueError(f"cannot meet rule: {rule}")
        group, record = rng.choice(options)
        chosen[group].append(record)

    force(lambda r: len(r["text"]) > CHUNKED_CHARS, "a file over 80,000 characters")
    while sum(r["extractor"] == "tesseract"
              for picked in chosen.values() for r in picked) < MIN_OCR_FILES:
        force(lambda r: r["extractor"] == "tesseract",
              f"at least {MIN_OCR_FILES} tesseract files")

    for district in MEATH_DISTRICTS:
        group = "existing_meath"
        if any(r["municipal_district"] == district for r in chosen[group]):
            continue
        options = [r for r in eligible(group) if r["municipal_district"] == district]
        if not options:
            raise ValueError(f"cannot meet rule: no existing Meath file for {district}")
        best = max(deficit(group, terciles[r["file_url"]]) for r in options)
        chosen[group].append(rng.choice(
            [r for r in options if deficit(group, terciles[r["file_url"]]) == best]))

    for group in GROUPS:
        while len(chosen[group]) < PER_GROUP:
            options = eligible(group)
            open_terciles = [t for t in range(3) if deficit(group, t) > 0
                             and any(terciles[r["file_url"]] == t for r in options)]
            if not open_terciles:
                raise ValueError(f"cannot meet rule: {PER_GROUP} files in {group} "
                                 "within the length and per-council limits")
            tercile = max(open_terciles, key=lambda t: deficit(group, t))
            chosen[group].append(rng.choice(
                [r for r in options if terciles[r["file_url"]] == tercile]))

    return [{"group": group, **{k: r.get(k) for k in FIELDS}}
            for group in GROUPS
            for r in sorted(chosen[group], key=lambda r: r["file_url"])]


def _new_meath_pool(items: list[dict], work: Path) -> list[dict]:
    """Text for the new links, using the pipeline's own transform and OCR code."""
    from steps.ocr_minutes_files.process import _process_one as ocr_one
    from steps.transform_minutes_files.process import _process_one as transform_one

    cache = work / "transform_minutes_files" / "pdf_cache"
    ocr_dir = work / "ocr_minutes_files"
    cache.mkdir(parents=True, exist_ok=True)
    ocr_dir.mkdir(parents=True, exist_ok=True)

    def one(item):
        url, record, error = transform_one(item, cache)
        if error is not None:
            return url, None, error
        return ocr_one(record, ocr_dir)

    pool = []
    with ThreadPoolExecutor(max_workers=2) as executor:
        for url, record, failure in executor.map(one, items):
            if failure is None:
                pool.append(record)
            else:
                print(f"left out: {url}: {failure!r}")
    print(f"new Meath links: {len(pool)} of {len(items)} gave text, "
          f"{len(items) - len(pool)} failed")
    return pool


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-pipeline", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()

    out = HERE / "sample.json"
    if out.exists():
        sys.exit(f"{out} already exists; the sample is frozen")
    held = json.loads((args.source_pipeline / "steps" / "extract_motions" /
                       "output.json").read_text())["results"]
    items = json.loads((HERE / "new_meath_crawl.json").read_text())
    pools = {
        "new_meath": _new_meath_pool(items, args.work_dir),
        "existing_meath": [r for r in held if r["public_body_id"] == 1511],
        "other": [r for r in held if r["public_body_id"] != 1511],
    }
    files = draw(pools, SEED)
    out.write_text(json.dumps({"seed": SEED, "files": files}, indent=1,
                              ensure_ascii=False) + "\n")
    for f in files:
        print(f"{f['group']:15} {f['extractor']:11} {len(f['text']):7} "
              f"{f['public_body_id']} {f['municipal_district']}")
    print(f"wrote {len(files)} files to {out}")


if __name__ == "__main__":
    main()
