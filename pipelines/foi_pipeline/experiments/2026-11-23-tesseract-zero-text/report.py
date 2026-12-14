#!/usr/bin/env python3
"""Score every reconstruction variant and push it through the real downstream steps.

For each zero-text file this compares:

  current          what transform_disclosure_files produced today
  tesseract_ruled  Tesseract words assigned to a grid found from raster rules
  tesseract_gutter Tesseract words assigned to document-wide whitespace columns
  tesseract_lines  one cell per visual line (character-quality ceiling)
  mistral_cache    the paid Mistral OCR already cached for this file, if any

Two measurements per variant:

  structure   `lib.table_structure.score_table` + `passes` — the same label-free
              scorer and thresholds `assess_table_structure` gates on
  downstream  the real detect_header -> normalize -> canonicalize ->
              canonicalize_rows -> deduplicate chain (the pattern from
              experiments/2026-07-15-local-ocr-comparison/pipeline_eval.py),
              counting records produced and errors raised

Plus a token-overlap check between Tesseract's text and Mistral's rows for files
where both exist: a label-free way to ask whether Tesseract reads the same words.

Writes `findings.json` and prints a summary. Read-only: no network, no
paid calls, no writes outside this experiment folder.

Run from foi_pipeline/:
    uv run --with pymupdf --with pytesseract --with pillow --with numpy python \
      experiments/2026-11-23-tesseract-zero-text/report.py \
      --steps-dir /path/to/main/checkout/pipelines/foi_pipeline/steps
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

_HERE = Path(__file__).parent
_FOI_PIPELINE = _HERE.parents[1]
_REPO_ROOT = _FOI_PIPELINE.parents[1]
sys.path.insert(0, str(_FOI_PIPELINE))
sys.path.insert(0, str(_REPO_ROOT / "src"))

from lib.file_utils import IncrementalWriter  # noqa: E402
from lib.table_structure import (  # noqa: E402
    DEFAULT_THRESHOLDS, StructureScore, failed_checks, passes, score_table,
)

from steps.extract_disclosures_canonicalize.process import (  # noqa: E402
    _load_column_mappings, load_column_swaps, process as canonicalize_process,
)
from steps.extract_disclosures_canonicalize_rows.process import (  # noqa: E402
    process_records as canonicalize_rows_process,
)
from steps.extract_disclosures_deduplicate.process import deduplicate_records  # noqa: E402
from steps.extract_disclosures_detect_header_row.process import (  # noqa: E402
    process as detect_header_process,
)
from steps.normalize_disclosure_cells.process import process as normalize_process  # noqa: E402

_VARIANTS = ("tesseract_ruled", "tesseract_gutter", "tesseract_lines")
_SCRATCH = _HERE / "results" / "scratch"
_REAL_CANONICALIZE_DIR = _FOI_PIPELINE / "steps/extract_disclosures_canonicalize"
_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
# Fields whose population decides whether a record carries information or is
# just a skeleton. Record count alone hides hollow rows.
_QUALITY_FIELDS = ("foi_reference_id", "date_received", "requester_type",
                   "request_description", "decision_status", "decision_date")


def _structure(rows: list[list]) -> dict:
    score = score_table(rows)
    return {
        "n_rows": score.n_rows,
        "modal_width": score.modal_width,
        "width_uniformity": round(score.width_uniformity, 3),
        "fragment_share": round(score.fragment_share, 3),
        "column_type_purity": round(score.column_type_purity, 3),
        "cross_cell_split_rate": round(score.cross_cell_split_rate, 3),
        "role_contamination": (None if score.role_contamination is None
                               else round(score.role_contamination, 3)),
        "composite": round(score.composite, 3),
        "passes": passes(score, DEFAULT_THRESHOLDS),
        "failed_checks": failed_checks(score, DEFAULT_THRESHOLDS),
    }


def _run_downstream(items: list[dict], variant: str) -> dict:
    """Feed records through the real downstream steps; return counts."""
    root = _SCRATCH / variant
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)

    step_dir = root / "1_detect_header_row"
    step_dir.mkdir()
    out = step_dir / "output.json"
    writer = IncrementalWriter(out, "extract_disclosures_detect_header_row",
                               key_field="file_url")
    detect_header_process({"results": items}, step_dir, writer, verbose=False)
    writer.finalize()
    header_data = json.loads(out.read_text())

    step_dir = root / "2_normalize"
    step_dir.mkdir()
    out = step_dir / "output.json"
    writer = IncrementalWriter(out, "normalize_disclosure_cells", key_field="file_url")
    normalize_process(header_data, step_dir, writer, force=False, verbose=False)
    writer.finalize()
    normalized = json.loads(out.read_text())

    canon_results: list = []
    canon_errors: list = []
    canonicalize_process(
        normalized, canon_results, canon_errors,
        column_swaps=load_column_swaps(_REAL_CANONICALIZE_DIR),
        column_mappings=_load_column_mappings(_REAL_CANONICALIZE_DIR),
        verbose=False,
    )

    rows_results: list = []
    rows_errors: list = []
    canonicalize_rows_process({"results": canon_results}, rows_results, rows_errors,
                              verbose=False)

    dedup_results, duplicates_removed, _null_ids = deduplicate_records(rows_results)

    errors_by_type: dict[str, int] = {}
    for e in canon_errors + rows_errors:
        key = e.get("error_type") or "unknown"
        errors_by_type[key] = errors_by_type.get(key, 0) + 1

    field_counts = {
        field: sum(1 for r in dedup_results if r.get(field) not in (None, ""))
        for field in _QUALITY_FIELDS
    }
    return {
        "field_counts": field_counts,
        "mean_fields_per_record": (
            round(sum(field_counts.values()) / len(dedup_results), 2)
            if dedup_results else 0.0),
        "canonicalized_records": len(canon_results),
        "canonicalize_errors": len(canon_errors),
        "decision_status_errors": len(rows_errors),
        "errors_by_type": errors_by_type,
        "after_dedup": len(dedup_results),
        "duplicates_removed": duplicates_removed,
    }


def _trim_title_rows(rows: list[list]) -> list[list]:
    """Drop leading title/caption rows so the header is rows[0].

    Several disclosure logs put a document title and a date range above the
    table. `extract_disclosures_detect_header_row` takes the first row with two
    non-empty cells, which is the title, so nothing maps to a canonical column.
    Diagnostic only, applied identically to every variant: it separates "the
    OCR rows are unusable" from "a shared downstream header step gives up".
    """
    for idx, row in enumerate(rows):
        if sum(1 for cell in row if cell not in (None, "")) >= 3:
            return rows[idx:]
    return rows


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def _token_overlap(tesseract_text: str, mistral_rows: list[list]) -> dict:
    mistral_text = " ".join(str(c) for row in mistral_rows for c in row if c)
    tt, mt = _tokens(tesseract_text), _tokens(mistral_text)
    if not tt or not mt:
        return {"tesseract_tokens": len(tt), "mistral_tokens": len(mt)}
    return {
        "tesseract_tokens": len(tt),
        "mistral_tokens": len(mt),
        "mistral_seen_by_tesseract": round(len(tt & mt) / len(mt), 3),
        "tesseract_seen_by_mistral": round(len(tt & mt) / len(tt), 3),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--steps-dir", type=Path, default=_FOI_PIPELINE / "steps")
    ap.add_argument("--population", type=Path, default=_HERE / "population.json")
    ap.add_argument("--tesseract-dir", type=Path,
                    default=_HERE / "results" / "tesseract")
    # findings.json sits at the experiment root so the scored result is
    # committed; experiments/**/results/ is gitignored repo-wide.
    ap.add_argument("--out", type=Path, default=_HERE / "findings.json")
    ap.add_argument("--skip-downstream", action="store_true")
    args = ap.parse_args()

    steps = args.steps_dir.resolve()
    population = json.loads(args.population.read_text())
    transform = {r["file_url"]: r for r in
                 json.loads((steps / "transform_disclosure_files" / "output.json")
                            .read_text())["results"]}

    per_file = []
    for entry in population["files"]:
        if "stratum" not in entry:
            continue
        sha = entry["sha256"]
        tess_path = args.tesseract_dir / f"{sha}.json"
        if not tess_path.exists():
            print(f"WARNING: no Tesseract output for body {entry['public_body_id']}",
                  file=sys.stderr)
            continue
        tess = json.loads(tess_path.read_text())

        base_record = {
            "public_body_id": entry["public_body_id"],
            "name": entry.get("name"),
            "file_url": entry["file_url"],
            "sha256": sha,
            "stratum": entry["stratum"],
            "pages": entry["pages"],
            "verification_status": entry.get("verification_status"),
            "excluded_reason": (entry.get("excluded") or {}).get("reason"),
        }

        # Current production rows, shaped as transform emits them.
        current = transform.get(entry["file_url"])
        current_rows = list((current or {}).get("rows") or [])
        file_report = dict(base_record)
        file_report["ocr"] = {
            "mean_conf": tess["ocr"]["mean_conf"],
            "words": tess["ocr"]["total_words"],
            "words_per_page": round(tess["ocr"]["total_words"] / max(1, tess["pages"]), 1),
            "rules_pages_used": tess.get("rules_pages_used", 0),
            "rotated_pages": sum(1 for p in tess["ocr"]["per_page"] if p["rotate"]),
        }

        variants: dict[str, dict] = {}
        if current is not None:
            variants["current"] = {
                "rows": current_rows,
                "extractor": current.get("pdf_extractor"),
            }
        for name in _VARIANTS:
            payload = tess["variants"].get(name)
            if payload is not None:
                variants[name] = {"rows": payload["rows"]}
        mistral = tess["variants"].get("mistral_cache")
        if mistral is not None:
            variants["mistral_cache"] = {"rows": mistral["rows"]}

        for name, payload in variants.items():
            rows = payload["rows"]
            payload["nonempty_cells"] = sum(
                1 for row in rows for cell in row if cell not in (None, ""))
            payload["structure"] = _structure(rows)

        if not args.skip_downstream:
            for name, payload in variants.items():
                item = {
                    "public_body_id": entry["public_body_id"],
                    "name": entry.get("name"),
                    "disclosure_page_url": entry.get("file_url"),
                    "file_url": entry["file_url"],
                    "file_type": "pdf",
                    "verification_status": entry.get("verification_status"),
                    "rows": payload["rows"],
                }
                payload["downstream"] = _run_downstream(
                    [item], f"{entry['public_body_id']}_{name}")
                trimmed = dict(item, rows=_trim_title_rows(payload["rows"]))
                payload["downstream_header_trimmed"] = _run_downstream(
                    [trimmed], f"{entry['public_body_id']}_{name}_trimmed")

        if mistral is not None:
            file_report["token_overlap_vs_mistral"] = _token_overlap(
                "\n".join(tess.get("page_text") or []), mistral["rows"])

        file_report["variants"] = {
            name: {k: v for k, v in payload.items() if k != "rows"}
            for name, payload in variants.items()
        }
        per_file.append(file_report)
        print(f"scored body={entry['public_body_id']} {entry['stratum']}", flush=True)

    report = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "steps_dir": str(steps),
        "variants": list(_VARIANTS),
        "files": per_file,
        "summary": _summarise(per_file),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    _print_summary(report)
    print(f"\nWrote {args.out}")
    return 0


def _summarise(per_file: list[dict]) -> dict:
    """Aggregate per stratum, so the three files that matter are not diluted
    by the fourteen that were already excluded."""
    summary: dict[str, dict] = {}
    for f in per_file:
        stratum = summary.setdefault(f["stratum"], {})
        for name, payload in f["variants"].items():
            bucket = stratum.setdefault(name, {
                "files": 0, "structure_passes": 0, "rows": 0, "nonempty_cells": 0,
            })
            bucket["files"] += 1
            bucket["structure_passes"] += int(payload["structure"]["passes"])
            bucket["rows"] += payload["structure"]["n_rows"]
            bucket["nonempty_cells"] += payload["nonempty_cells"]
            for key in ("downstream", "downstream_header_trimmed"):
                down = payload.get(key)
                if down:
                    bucket[f"records_{key}"] = bucket.get(f"records_{key}", 0) + \
                        down["canonicalized_records"]
                    bucket[f"errors_{key}"] = bucket.get(f"errors_{key}", 0) + (
                        down["canonicalize_errors"] + down["decision_status_errors"])
                    fields = bucket.setdefault(f"fields_{key}", {})
                    for name_, count in down["field_counts"].items():
                        fields[name_] = fields.get(name_, 0) + count
    return summary


def _print_summary(report: dict) -> None:
    print("\n=== per file ===")
    for f in report["files"]:
        print(f"\nbody {f['public_body_id']} ({f['stratum']}) conf={f['ocr']['mean_conf']:.1f} "
              f"rules_pages={f['ocr']['rules_pages_used']}/{f['pages']}")
        for name, payload in f["variants"].items():
            st = payload["structure"]
            down = payload.get("downstream")
            extra = ""
            if down:
                extra = (f" records={down['canonicalized_records']} "
                         f"errors={down['canonicalize_errors'] + down['decision_status_errors']}")
            trimmed = payload.get("downstream_header_trimmed")
            if trimmed:
                extra += (f" | trimmed records={trimmed['canonicalized_records']} "
                          f"errors={trimmed['canonicalize_errors'] + trimmed['decision_status_errors']} "
                          f"fields/rec={trimmed['mean_fields_per_record']}")
            print(f"  {name:18s} rows={st['n_rows']:4d} cols={st['modal_width']:2d} "
                  f"cells={payload['nonempty_cells']:4d} "
                  f"composite={st['composite']:.3f} passes={st['passes']!s:5s}{extra}")
    print("\n=== aggregate by stratum ===")
    for stratum, variants in report["summary"].items():
        print(f"\n{stratum}:")
        for name, s in variants.items():
            print(f"  {name:18s} files={s['files']:2d} pass={s['structure_passes']:2d} "
                  f"rows={s['rows']:4d} cells={s['nonempty_cells']:5d} "
                  f"records={s.get('records_downstream', 0):4d} "
                  f"errors={s.get('errors_downstream', 0):4d} | "
                  f"trimmed records={s.get('records_downstream_header_trimmed', 0):4d} "
                  f"errors={s.get('errors_downstream_header_trimmed', 0):4d}")


if __name__ == "__main__":
    sys.exit(main())
