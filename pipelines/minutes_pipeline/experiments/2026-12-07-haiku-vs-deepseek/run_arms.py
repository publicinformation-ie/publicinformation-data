#!/usr/bin/env python3
"""Run every (file, model, prompt, run) arm once, metering each call. PAID.

    uv run python <this file> --preflight    # three short calls
    uv run python <this file>                # the 180 file runs

Appends one JSON line per file run to results.jsonl; a rerun resumes and
never repeats a recorded run, including a failed one.
"""
import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent), str(HERE.parents[3] / "src"), str(HERE)]

from lib.llm_extract import _call_opencode  # noqa: E402
from prompts import PROMPTS  # noqa: E402
from steps.extract_motions.process import extract_one  # noqa: E402

MODELS = {"deepseek": "deepseek-v4.1-flash", "haiku": "claude-haiku-5-5"}
PRODUCTION_MODEL = "deepseek-v4-flash"
ARMS = (("old", 1), ("new", 1), ("new", 2))
MODELS_URL = "https://opencode.ai/zen/go/v1/models"
RESULTS = HERE / "results.jsonl"
PRICES_FILE = HERE / "prices.json"
TIER_LIMIT = 100_000  # prompt tokens; above this Haiku bills at another tier
_ACCOUNT_ERROR = re.compile(r"Opencode HTTP (401|402|403|429)\b|no Opencode API key")


class AccountError(RuntimeError):
    """The account or quota failed, not the model."""


def cached_tokens(usage: dict) -> int:
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    if cached is None:
        cached = usage.get("prompt_cache_hit_tokens")
    return cached or 0


def written_tokens(usage: dict) -> int:
    return ((usage.get("prompt_tokens_details") or {}).get("cache_write_tokens")
            or usage.get("cache_creation_input_tokens") or 0)


def call_cost(usage: dict, price: dict, factor: float = 1.0) -> float:
    """Dollars for one call. Raises ValueError on anything it cannot price."""
    if not isinstance(usage, dict):
        raise ValueError(f"cannot price a call without usage: {usage!r}")
    prompt, output = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if not isinstance(prompt, int) or not isinstance(output, int):
        raise ValueError(f"cannot price usage without prompt/completion tokens: {usage!r}")
    if prompt > TIER_LIMIT:
        raise ValueError(f"{prompt} prompt tokens is above the {TIER_LIMIT} price tier")
    cached = cached_tokens(usage)
    written = written_tokens(usage)
    text_in = price["text"]["input"]
    dollars = (prompt - cached - written) * text_in["price"]
    if cached:
        dollars += cached * text_in["cache"]["read"]
    if written:
        write_price = text_in.get("cache", {}).get("write")
        if write_price is None:
            raise ValueError("cache write tokens billed but no write price listed")
        dollars += written * write_price
    dollars += output * price["text"]["output"]["price"]
    return factor * dollars / 1_000_000


def peak_factor(price: dict, at: datetime) -> float:
    """The listed time-of-day multiplier in force at `at`."""
    at = at.astimezone(timezone.utc)
    day, clock = at.strftime("%a").lower(), at.strftime("%H:%M")
    for multiplier in price.get("multipliers", []):
        when = multiplier["when"]
        if day in when["utc_days"]["in"] and any(
                all(clock >= bound["utc_hours"]["gte"] if "gte" in bound["utc_hours"]
                    else clock < bound["utc_hours"]["lt"]
                    for bound in window["all"])
                for window in when["any"]):
            return multiplier["factor"]
    return 1.0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_one(file: dict, model_key: str, prompt_key: str, run: int,
            call=_call_opencode) -> dict:
    """One file through the production extract_one path."""
    model = MODELS[model_key]
    calls: list[dict] = []
    errors: list[str] = []

    def api_fn(system, user, session_id):
        sink: list = []
        try:
            return call(system, user, model, usage_sink=sink)
        except Exception as e:
            errors.append(f"{type(e).__name__}: {e}")
            raise
        finally:
            calls.extend({**entry, "at": _now()} for entry in sink)

    started_at, started = _now(), time.monotonic()
    result = extract_one(file, api_fn=api_fn, system=PROMPTS[prompt_key])
    for error in errors:  # extract_json swallows them
        if _ACCOUNT_ERROR.search(error):
            raise AccountError(error)

    motions, skip_reason = result.get("motions"), result.get("skip_reason")
    unfinished = [c["finish_reason"] for c in calls if c["finish_reason"] != "stop"]
    if unfinished:
        status, motions = "failed", None
        errors.append(f"incomplete answer: finish_reason={unfinished[0]!r}")
    elif skip_reason:
        status = "skipped"
    elif motions is None:
        status = "failed"
        if not errors:
            errors.append("unparseable or empty motions JSON")
    else:
        status = "ok"
    return {"file_url": file["file_url"], "group": file["group"],
            "model_key": model_key, "model": model, "prompt_key": prompt_key,
            "run": run, "status": status, "motions": motions,
            "skip_reason": skip_reason, "error": "; ".join(errors) or None,
            "calls": calls, "elapsed_s": round(time.monotonic() - started, 2),
            "started_at": started_at, "ended_at": _now()}


def load_results(path: Path) -> list[dict]:
    """Read results.jsonl, repairing a last line torn by a crash."""
    path = Path(path)
    if not path.exists():
        return []
    text = path.read_text()
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    records, torn = [], False
    for number, line in enumerate(lines, start=1):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as e:
            if number != len(lines):
                raise ValueError(f"{path}: bad line {number}") from e
            torn = True
    if torn or (text and not text.endswith("\n")):
        tmp = path.with_suffix(".tmp")
        tmp.write_text("".join(line + "\n" for line in lines[:len(records)]))
        tmp.replace(path)
    return records


def record_cost(record: dict, prices: dict) -> float:
    """What a file run was billed, including any time-of-day multiplier."""
    price = prices[record["model"]]
    return sum(call_cost(c["usage"], price,
                         peak_factor(price, datetime.fromisoformat(c["at"])))
               for c in record["calls"])


def build_jobs(files: list[dict]) -> list[tuple]:
    """File by file, models interleaved, so load and time of day hit both alike."""
    return [(file, model_key, prompt_key, run)
            for file in files for prompt_key, run in ARMS for model_key in MODELS]


def run_jobs(jobs: list[tuple], path: Path, prices: dict, cap: float,
             workers: int, call=_call_opencode) -> str:
    """Run the jobs not yet recorded. Returns "done", "cap" or "account"."""
    records = load_results(path)
    done = {(r["file_url"], r["model_key"], r["prompt_key"], r["run"]) for r in records}
    spent = sum(record_cost(r, prices) for r in records)
    pending = [j for j in jobs if (j[0]["file_url"], *j[1:]) not in done]
    reason, in_flight, unpriceable = "done", set(), None
    with ThreadPoolExecutor(max_workers=workers) as executor, open(path, "a") as out:
        while pending or in_flight:
            while pending and len(in_flight) < workers and reason == "done":
                if spent >= cap:
                    reason = "cap"
                    break
                in_flight.add(executor.submit(run_one, *pending.pop(0), call=call))
            if not in_flight:
                break
            finished, in_flight = wait(in_flight, return_when=FIRST_COMPLETED)
            written = []
            for future in finished:
                try:
                    record = future.result()
                except AccountError as e:
                    print(f"stopping: {e}", file=sys.stderr)
                    reason = "account"
                    continue
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()
                written.append(record)
            for record in written:  # priced after writing: a paid run is never lost
                try:
                    spent += record_cost(record, prices)
                except ValueError as e:  # let runs in flight finish, then raise
                    unpriceable, reason = e, "unpriceable"
                    continue
                print(f"{record['status']:7} {record['model_key']:8} "
                      f"{record['prompt_key']}/{record['run']} {record['elapsed_s']:7.1f}s "
                      f"${spent:.4f} {record['file_url']}", flush=True)
    if unpriceable is not None:
        raise unpriceable
    print(f"{reason}: metered spend ${spent:.4f}")
    return reason


def fetch_prices() -> dict:
    import requests
    response = requests.get(MODELS_URL, timeout=30)
    response.raise_for_status()
    listed = {m["id"]: m.get("cost") for m in response.json()["data"]}
    missing = [m for m in MODELS.values() if not listed.get(m)]
    if missing:
        sys.exit(f"no listed price for {missing}")
    prices = {m: listed[m] for m in MODELS.values()}
    PRICES_FILE.write_text(json.dumps({"fetched_at": _now(), "models": prices},
                                      indent=1) + "\n")
    return prices


def preflight(prices: dict) -> bool:
    ok = True
    for model in (*MODELS.values(), PRODUCTION_MODEL):
        sink: list = []
        try:
            answer = _call_opencode("Return ONLY valid JSON.", 'Reply {"ok": true}',
                                    model, usage_sink=sink)
            print(f"{model}: OK {answer!r}\n  {json.dumps(sink)}")
            if model in prices:
                if sink[0]["finish_reason"] != "stop":
                    raise ValueError(f"finish_reason={sink[0]['finish_reason']!r}")
                print(f"  priced ${call_cost(sink[0]['usage'], prices[model]):.8f}")
        except Exception as e:
            print(f"{model}: FAIL {type(e).__name__}: {e}")
            ok = ok and model == PRODUCTION_MODEL
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--cap", type=float, default=3.0)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    os.environ["MOTIONS_LLM_PROVIDER"] = "opencode"
    os.environ.pop("MOTIONS_LLM_BASE_URL", None)

    prices = fetch_prices()
    if args.preflight:
        sys.exit(0 if preflight(prices) else 1)
    files = json.loads((HERE / "sample.json").read_text())["files"]
    reason = run_jobs(build_jobs(files), RESULTS, prices, args.cap, args.workers)
    sys.exit(0 if reason == "done" else 1)


if __name__ == "__main__":
    main()
