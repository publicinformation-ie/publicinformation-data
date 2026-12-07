#!/usr/bin/env python3
"""Turn results.jsonl into REPORT.md. Offline; costs nothing.

    uv run python <this file>

Lines in notes.md, if present, are appended under Limitations.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]

from checks import check_motions, count_gap, differences, match  # noqa: E402
from run_arms import (ARMS, MODELS, PRODUCTION_MODEL, cached_tokens,  # noqa: E402
                      call_cost, load_results, peak_factor, written_tokens)

GROUPS = ("new_meath", "existing_meath", "other")
CELLS = [(model, prompt, run) for model in MODELS for prompt, run in ARMS]
MAX_FAILURES = 2          # of 60 new-prompt file runs
STABILITY_FLOOR = 0.90
LABELS = ("supported", "suspect", "unclear", "split")


def _by_key(records):
    return {(r["file_url"], r["model_key"], r["prompt_key"], r["run"]): r
            for r in records}


def _ok_pairs(by_key, files, side_a, side_b):
    """(file, record a, record b) where both sides ran cleanly."""
    for f in files:
        a, b = (by_key.get((f["file_url"], *side)) for side in (side_a, side_b))
        if a and b and a["status"] == "ok" and b["status"] == "ok":
            yield f, a, b


def _compare(by_key, files, side_a, side_b) -> dict:
    counts = {side: dict.fromkeys(LABELS, 0) for side in ("a", "b")}
    compared = matched = total = 0
    for f, a, b in _ok_pairs(by_key, files, side_a, side_b):
        compared += 1
        matched += len(match(a["motions"], b["motions"]))
        total += len(a["motions"]) + len(b["motions"])
        for side, labels in zip(("a", "b"), differences(a["motions"], b["motions"],
                                                        f["text"])):
            for label in labels:
                counts[side][label] += 1
    share = None if not compared else (2 * matched / total if total else 1.0)
    return {**counts, "files": compared, "matched": matched, "share": share}


def _cost(record, prices, peak=False) -> float:
    price = prices[record["model"]]
    return sum(call_cost(c["usage"], price,
                         peak_factor(price, datetime.fromisoformat(c["at"]))
                         if peak else 1.0)
               for c in record["calls"])


def _mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def _gaps(pairs_side, texts) -> dict:
    gaps = [abs(count_gap(r["motions"], texts[r["file_url"]])) for r in pairs_side]
    return {"mean_abs": _mean(gaps), "files_2_plus": sum(g >= 2 for g in gaps),
            "files": len(gaps)}


def _model_criterion_3(by_key, files, run) -> dict:
    result = _compare(by_key, files, ("haiku", "new", run), ("deepseek", "new", run))
    haiku, deepseek = result["a"], result["b"]
    return {"passed": haiku["supported"] > deepseek["supported"]
            and haiku["suspect"] <= deepseek["suspect"],
            "haiku": haiku, "deepseek": deepseek}


def decide(records: list[dict], files: list[dict], prices: dict) -> dict:
    """The spec's five criteria. An empty denominator never passes."""
    by_key = _by_key(records)
    texts = {f["file_url"]: f["text"] for f in files}
    complete = all((f["file_url"], *cell) in by_key for f in files for cell in CELLS)

    pairs = list(_ok_pairs(by_key, files, ("haiku", "new", 1), ("deepseek", "new", 1)))
    sides = {"haiku": [a for _, a, _ in pairs], "deepseek": [b for _, _, b in pairs]}

    cost = {m: {"mean_cost": _mean(_cost(r, prices) for r in rs),
                "mean_cost_peak_adjusted": _mean(_cost(r, prices, peak=True) for r in rs),
                "files": len(rs)}
            for m, rs in sides.items()}
    c1 = {"passed": bool(pairs)
          and cost["haiku"]["mean_cost"] < cost["deepseek"]["mean_cost"], **cost}

    failures = {}
    for model in MODELS:
        new = [r for r in records
               if r["model_key"] == model and r["prompt_key"] == "new"]
        failures[model] = {"failed": sum(r["status"] == "failed" for r in new),
                           "runs": len(new)}
    c2 = {"passed": failures["haiku"]["runs"] > 0
          and failures["haiku"]["failed"] <= failures["deepseek"]["failed"]
          and failures["haiku"]["failed"] <= MAX_FAILURES, **failures}

    c3 = _model_criterion_3(by_key, files, 1)

    stability = {}
    for model in MODELS:
        result = _compare(by_key, files, (model, "new", 1), (model, "new", 2))
        stability[model] = {"share": result["share"], "files": result["files"]}
    mine, theirs = stability["haiku"]["share"], stability["deepseek"]["share"]
    c4 = {"passed": mine is not None
          and (mine >= STABILITY_FLOOR or (theirs is not None and mine >= theirs)),
          **stability}

    gaps = {m: _gaps(rs, texts) for m, rs in sides.items()}
    c5 = {"passed": bool(pairs)
          and gaps["haiku"]["mean_abs"] <= gaps["deepseek"]["mean_abs"]
          and gaps["haiku"]["files_2_plus"] <= gaps["deepseek"]["files_2_plus"], **gaps}

    criteria = {1: c1, 2: c2, 3: c3, 4: c4, 5: c5}
    stable = _model_criterion_3(by_key, files, 2)["passed"]
    if not complete:
        recommend = "no_decision"
    elif stable and all(c["passed"] for c in criteria.values()):
        recommend = "haiku"
    else:
        recommend = "human_decides"
    return {"complete": complete, "criteria": criteria, "stable": stable,
            "recommend": recommend}


# --- rendering ---------------------------------------------------------------

def _money(value):
    return "n/a" if value is None else f"${value:.6f}"


def _number(value, digits=2):
    return "n/a" if value is None else f"{value:.{digits}f}"


def _percent(value):
    return "n/a" if value is None else f"{100 * value:.1f}%"


def _table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in rows]
    return lines + [""]


def _cell_name(model, prompt, run):
    return f"{model} {prompt}/{run}"


def _usage_total(records, read):
    return sum(read(c["usage"] or {}) or 0 for r in records for c in r["calls"])


def _reasoning(usage):
    return (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")


def _cell_stats(records, texts, prices) -> dict:
    ok = [r for r in records if r["status"] == "ok"]
    checked = [c for r in ok for c in check_motions(r["motions"], texts[r["file_url"]])]
    gaps = _gaps(ok, texts)
    return {
        "File runs": len(records),
        "ok": len(ok),
        "Failures": sum(r["status"] == "failed" for r in records),
        "Skipped by guard": sum(r["status"] == "skipped" for r in records),
        "Mean cost per ok file": _money(_mean(_cost(r, prices) for r in ok)),
        "Total cost, all runs": _money(sum(_cost(r, prices) for r in records)),
        "Billed input tokens": _usage_total(records, lambda u: u.get("prompt_tokens")),
        "Billed output tokens": _usage_total(records,
                                             lambda u: u.get("completion_tokens")),
        "Mean seconds per ok file": _number(_mean(r["elapsed_s"] for r in ok), 1),
        "Motions": len(checked),
        "Mean wording share": _percent(_mean(c["wording_share"] for c in checked)),
        "Vague": sum(c["vague"] for c in checked),
        "Duplicate": sum(c["duplicate"] for c in checked),
        "Not considered": sum(c["not_considered"] for c in checked),
        "Status mismatches": sum(c["status_mismatch"] for c in checked),
        "Mean absolute count gap": _number(gaps["mean_abs"]),
        "Files with gap of 2 or more": gaps["files_2_plus"],
    }


def _gateway_row(cell, records):
    reported = [c["usage"]["opencode"] for r in records
                if (r["model_key"], r["prompt_key"], r["run"]) == cell
                for c in r["calls"] if (c["usage"] or {}).get("opencode")]
    if not reported:
        return [_cell_name(*cell), "not returned", "not returned", 0]
    return [_cell_name(*cell),
            _money(sum(o["list_cost"] for o in reported)),
            _money(sum(o["allowance"] for o in reported)), len(reported)]


def _allowance_lines(by_key, files, cheaper_on_list):
    """What each file drew from the Go plan, over the criterion 1 files."""
    pairs = list(_ok_pairs(by_key, files, ("haiku", "new", 1), ("deepseek", "new", 1)))
    means = []
    for side in (1, 2):
        draws = [sum((c["usage"].get("opencode") or {}).get("allowance", float("nan"))
                     for c in pair[side]["calls"]) for pair in pairs]
        means.append(_mean(draws))
    haiku, deepseek = means
    if haiku is None or haiku != haiku or deepseek != deepseek:
        return []
    lines = ["", f"**Drawn from the OpenCode Go plan** (`allowance`, mean per file, same "
             f"files as criterion 1): Haiku {_money(haiku)}, deepseek {_money(deepseek)}."]
    if (haiku < deepseek) != cheaper_on_list:
        lines.append("This **contradicts criterion 1**, which compares list prices: "
                     f"on the plan, Haiku is the {'cheaper' if haiku < deepseek else 'dearer'} "
                     "model.")
    return lines


def _difference_table(by_key, files, comparisons):
    rows = []
    for title, side_a, side_b in comparisons:
        result = _compare(by_key, files, side_a, side_b)
        for side, name in (("a", side_a), ("b", side_b)):
            rows.append([title, _cell_name(*name), result["files"], result["matched"],
                         _percent(result["share"]),
                         *(result[side][label] for label in LABELS)])
    return _table(["Comparison", "Unique to", "Files", "Matched", "Match share",
                   *LABELS], rows)


def _criterion_lines(criteria):
    c1, c2, c3, c4, c5 = (criteria[n] for n in range(1, 6))
    rows = [
        ["1. Cheaper per file",
         _money(c1["haiku"]["mean_cost"]), _money(c1["deepseek"]["mean_cost"])],
        ["2. Failures (new prompt, both runs)",
         f"{c2['haiku']['failed']} of {c2['haiku']['runs']}",
         f"{c2['deepseek']['failed']} of {c2['deepseek']['runs']}"],
        ["3. Unique motions: supported / suspect",
         f"{c3['haiku']['supported']} / {c3['haiku']['suspect']}",
         f"{c3['deepseek']['supported']} / {c3['deepseek']['suspect']}"],
        ["4. Run-to-run match share",
         _percent(c4["haiku"]["share"]), _percent(c4["deepseek"]["share"])],
        ["5. Count gap: mean absolute / files ≥2",
         f"{_number(c5['haiku']['mean_abs'])} / {c5['haiku']['files_2_plus']}",
         f"{_number(c5['deepseek']['mean_abs'])} / {c5['deepseek']['files_2_plus']}"],
    ]
    for row, criterion in zip(rows, (c1, c2, c3, c4, c5)):
        row.append("passed" if criterion["passed"] else "**failed**")
    return _table(["Criterion", "Haiku", "deepseek", "Result"], rows)


def render(records: list[dict], files: list[dict], prices: dict,
           fetched_at: str | None = None) -> str:
    by_key = _by_key(records)
    texts = {f["file_url"]: f["text"] for f in files}
    decision = decide(records, files, prices)
    criteria = decision["criteria"]
    out = ["# Haiku 5.5 vs deepseek for motion extraction: results", "",
           f"deepseek is `{MODELS['deepseek']}`, substituted for the production "
           f"`{PRODUCTION_MODEL}`, which OpenCode Go no longer serves. "
           f"Haiku is `{MODELS['haiku']}`. {len(files)} files, "
           f"{len(records)} of {len(files) * len(CELLS)} file runs recorded.", "",
           "## Decision", ""]

    if decision["recommend"] == "haiku":
        out.append("**Recommend Haiku with the new prompt.** All five criteria hold, "
                   "and criterion 3 also holds on run 2.")
    elif decision["recommend"] == "no_decision":
        out.append("**No decision:** the run is incomplete. The figures below are "
                   "partial and must not be used to choose a model.")
    else:
        failed = [str(n) for n, c in criteria.items() if not c["passed"]]
        passed = [str(n) for n, c in criteria.items() if c["passed"]]
        out.append(f"**A human decides.** Criteria passed: {', '.join(passed) or 'none'}. "
                   f"Failed: {', '.join(failed) or 'none'}.")
    if criteria[3]["passed"] and not decision["stable"]:
        out.append("\n**Unstable:** criterion 3 holds on run 1 but not on run 2.")
    else:
        out.append(f"\nCriterion 3 on run 2 against run 2: "
                   f"{'holds' if decision['stable'] else 'does not hold'}.")
    out += _allowance_lines(by_key, files, criteria[1]["passed"])
    out += ["", *_criterion_lines(criteria)]

    out += ["## Cells", "", "One column per model, prompt and run. Costs are at "
            "off-peak list prices.", ""]
    stats = [_cell_stats([r for r in records
                          if (r["model_key"], r["prompt_key"], r["run"]) == cell],
                         texts, prices) for cell in CELLS]
    out += _table(["Measure", *(_cell_name(*c) for c in CELLS)],
                  [[name, *(s[name] for s in stats)] for name in stats[0]])

    model_pairs = [(f"model, {p} prompt run {n}", ("haiku", p, n), ("deepseek", p, n))
                   for p, n in (("new", 1), ("new", 2), ("old", 1))]
    prompt_pairs = [(f"prompt, {m}", (m, "old", 1), (m, "new", 1)) for m in MODELS]
    stability_pairs = [(f"stability, {m}", (m, "new", 1), (m, "new", 2)) for m in MODELS]
    out += ["## Differences", "", "Motions one side has and the other does not, over "
            "files where both sides ran cleanly. A split is a fragment of a matched "
            "motion and is not counted for either side.", ""]
    out += _difference_table(by_key, files, model_pairs + prompt_pairs + stability_pairs)

    out += ["## By sample group", ""]
    for group in GROUPS:
        members = [f for f in files if f["group"] == group]
        urls = {f["file_url"] for f in members}
        out += [f"### {group} ({len(members)} files)", ""]
        group_stats = [
            _cell_stats([r for r in records if r["file_url"] in urls
                         and (r["model_key"], r["prompt_key"], r["run"]) == (m, "new", 1)],
                        texts, prices) for m in MODELS]
        out += _table(["Measure (new prompt, run 1)", *MODELS],
                      [[name, *(s[name] for s in group_stats)] for name in group_stats[0]])
        out += _difference_table(by_key, members, model_pairs[:1])

    out += ["## Cost and tokens", ""]
    if fetched_at:
        out += [f"Prices fetched from the gateway's `/models` at {fetched_at}, "
                "dollars per million tokens:", ""]
    out += ["```json", json.dumps(prices, indent=1), "```", ""]
    rows = []
    for cell in CELLS:
        mine = [r for r in records
                if (r["model_key"], r["prompt_key"], r["run"]) == cell]
        calls = [c for r in mine for c in r["calls"]]
        rows.append([
            _cell_name(*cell), len(calls),
            _usage_total(mine, lambda u: u.get("prompt_tokens")),
            _usage_total(mine, cached_tokens),
            _usage_total(mine, written_tokens),
            _usage_total(mine, lambda u: u.get("completion_tokens")),
            _usage_total(mine, _reasoning),
            _money(sum(_cost(r, prices) for r in mine)),
            _money(sum(_cost(r, prices, peak=True) for r in mine)),
        ])
    out += _table(["Cell", "Calls", "Input", "of which cached", "Cache writes",
                   "Output", "of which reasoning", "Cost off-peak",
                   "Cost with peak multiplier"], rows)
    out += ["What the gateway itself reported on each call (`usage.opencode`). "
            "`list_cost` checks the figures above; `allowance` is what the call drew "
            "from the OpenCode Go plan.", ""]
    out += _table(["Cell", "Gateway list_cost", "Gateway allowance", "Calls reporting"],
                  [_gateway_row(cell, records) for cell in CELLS])
    c1 = criteria[1]
    out += [f"Criterion 1 files: {c1['haiku']['files']}. Mean cost per file with the "
            f"peak multiplier applied by call time: Haiku "
            f"{_money(c1['haiku']['mean_cost_peak_adjusted'])}, deepseek "
            f"{_money(c1['deepseek']['mean_cost_peak_adjusted'])}.", ""]
    if records:
        out += [f"Run from {min(r['started_at'] for r in records)} to "
                f"{max(r['ended_at'] for r in records)}.", ""]
    out += [f"Total metered spend, with multipliers: "
            f"{_money(sum(_cost(r, prices, peak=True) for r in records))}.", ""]

    out += ["## Failures and skips", ""]
    bad = [r for r in records if r["status"] != "ok"]
    if bad:
        out += _table(["Cell", "Status", "Reason", "File"], [
            [_cell_name(r["model_key"], r["prompt_key"], r["run"]), r["status"],
             str(r["error"] or r["skip_reason"]).replace("|", "\\|").replace("\n", " "),
             r["file_url"]] for r in bad])
    else:
        out += ["None.", ""]

    unmetered = sum(1 for r in records if r["status"] == "failed" and not r["calls"])
    out += ["## Limitations", "",
            "- No human-checked answer key and no hand review: \"supported\" means the "
            "automatic checks found evidence, not that the motion is correct.",
            f"- Timed-out and errored calls return no usage, so their cost is unmetered "
            f"({unmetered} file runs here have no metered call at all).",
            "- The checks were written by someone who had seen earlier Haiku output.",
            "- The old prompt was run once, so its run-to-run variation is unknown.",
            f"- `{MODELS['deepseek']}` stands in for `{PRODUCTION_MODEL}`; this says "
            "nothing about the retired model.",
            f"- {len(files)} files. Small differences in counts are within noise.", ""]
    return "\n".join(out)


def main():
    files = json.loads((HERE / "sample.json").read_text())["files"]
    prices = json.loads((HERE / "prices.json").read_text())
    records = load_results(HERE / "results.jsonl")
    text = render(records, files, prices["models"], fetched_at=prices["fetched_at"])
    notes = HERE / "notes.md"
    if notes.exists():
        text += notes.read_text()
    (HERE / "REPORT.md").write_text(text)
    print(f"wrote {HERE / 'REPORT.md'} from {len(records)} records")


if __name__ == "__main__":
    main()
