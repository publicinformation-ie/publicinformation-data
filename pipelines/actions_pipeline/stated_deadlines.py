"""Classify stated delivery targets in Climate Action Plan progress updates.

A model copies the date an update mentions and says whether it is a delivery
target; this module validates that answer and turns it into a record. Nothing
here is published without a verbatim quote in the source text.
"""

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from lib import llm_extract
from lib.date_parse import parse_date

PROMPT_VERSION: int = 2
TARGET_PRECISIONS = frozenset({"day", "month", "quarter", "year", "range"})
REASONS = frozenset({"delivery_target", "past_event", "programme_name", "range", "no_date"})
OVERDUE_STATUSES = frozenset({"Delayed", "Modified"})
CAP_PREFIX = "climate-action-plan-"

SYSTEM_PROMPT = """You extract delivery targets from progress-report updates on government climate actions.

Return exactly one JSON object and nothing else:
{"target": <string|null>, "quote": <string>, "reason": "delivery_target"|"past_event"|"programme_name"|"range"|"no_date"}

Rules:
- target is the date or period the update mentions, copied as printed: for example "Q2 2026", "2028", "March 2027", "Q1 2026 - Q4 2026". Copy it even when it is not a delivery target.
- reason is "delivery_target" only when the sentence commits to delivering this action by that date. "Due for delivery in Q4 2026" is a delivery target. The date must commit to delivering this action, not a different plan, report, scheme, or project named in the update.
- Otherwise classify why the date is not a target: "past_event" (something already done), "programme_name" (the date is part of a programme or scheme name/title, not a delivery commitment), "range" (a year range that is not a delivery date), or "no_date" when no date is mentioned.
- When no date is mentioned, target is null and reason is "no_date".
- quote must be copied character-for-character from the update text, including the date expression; use "" only when target is null.
- Do not infer a date. If it is ambiguous, return null with reason "no_date"."""

USER_TEMPLATE = """Action: {action_text}

Update as at {as_of}:
{update_text}"""


def model_id() -> str:
    return (os.environ.get("STATED_DEADLINE_MODEL")
            or os.environ.get("MOTIONS_LLM_MODEL")
            or "deepseek-v4.1-flash")


def cache_key(source_text: str, model: str) -> str:
    blob = json.dumps([source_text, PROMPT_VERSION, model], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:32]


def load_cache(path) -> dict:
    path = Path(path)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_cache(path, cache: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(cache, handle, sort_keys=True, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def build_prompt(action_text: str, as_of: str, update_text: str) -> tuple[str, str]:
    user = USER_TEMPLATE.format(action_text=action_text, as_of=as_of, update_text=update_text)
    return SYSTEM_PROMPT, user


def valid_response(response) -> bool:
    if not isinstance(response, dict) or set(response) != {"target", "quote", "reason"}:
        return False
    target, quote, reason = response["target"], response["quote"], response["reason"]
    if target is not None and not isinstance(target, str):
        return False
    if not isinstance(quote, str) or reason not in REASONS:
        return False
    if target is None and reason == "delivery_target":
        return False
    if target is not None and not quote.strip():
        return False
    return True


def _error(observation: dict, error_type: str, message: str) -> dict:
    return {
        "action_id": observation.get("action_id"),
        "report_slug": observation.get("report_slug"),
        "error_type": error_type,
        "message": message,
    }


def _normalise(text: str) -> str:
    return " ".join(str(text).split())


def _normalise_target(target: str) -> str:
    """Normalize loose date labels to forms parse_date understands.

    Strips hedges like "end of"/"early"/"late" and stray commas so the named
    period is parsed without guessing a different date.
    """
    text = _normalise(target).replace(",", "")
    text = re.sub(
        r"^(?:by\s+)?(?:the\s+)?(?:end\s+of|end|early|late|beginning\s+of|beginning)\s+",
        "", text, flags=re.I)
    text = re.sub(
        r"^first\s+(?:six|6)\s+months\s+of\s+(\d{4})$", r"H1 \1", text, flags=re.I)
    text = re.sub(
        r"^(?:second\s+(?:six|6)\s+months|last\s+(?:six|6)\s+months)\s+of\s+(\d{4})$",
        r"H2 \1", text, flags=re.I)
    return text.strip()


_COMMENCEMENT_RE = re.compile(
    r"\b(?:begin|begins|began|commence|commences|commenced|commencement)\b", re.I)


def _is_commencement(quote: str) -> bool:
    return bool(_COMMENCEMENT_RE.search(quote))


def extract_target(response: dict, observation: dict) -> tuple[dict | None, dict | None]:
    if not valid_response(response):
        return None, _error(observation, "StatedDeadlineInvalidResponse",
                            f"response does not match the schema: {response!r}")
    if response["reason"] != "delivery_target":
        return None, None
    quote = _normalise(response["quote"])
    if not quote:
        return None, _error(observation, "StatedDeadlineInvalidResponse",
                            f"response does not match the schema: {response!r}")
    if quote not in _normalise(observation.get("progress_text_clean") or ""):
        return None, _error(observation, "StatedDeadlineQuoteNotInSource",
                            f"quote not found in update text: {response['quote']!r}")
    if _is_commencement(quote):
        return None, _error(observation, "StatedDeadlineNotDeliveryTarget",
                            f"quote signals commencement, not delivery: {response['quote']!r}")
    parsed = parse_date(_normalise_target(response["target"]))
    if not parsed or parsed.get("precision") not in TARGET_PRECISIONS \
            or not parsed.get("start") or not parsed.get("end"):
        return None, _error(observation, "StatedDeadlineDateUnparseable",
                            f"cannot parse a dated target from {response['target']!r}")
    as_of = observation.get("as_of")
    if as_of and parsed["end"] < as_of and observation.get("status") not in OVERDUE_STATUSES:
        return None, _error(observation, "StatedDeadlineBeforeReport",
                            f"target {response['target']!r} ends before the report date {as_of}")
    return {
        "action_id": observation["action_id"],
        "report_slug": observation["report_slug"],
        "as_of": as_of,
        "stated_deadline_start": parsed["start"],
        "stated_deadline_end": parsed["end"],
        "stated_deadline_precision": parsed["precision"],
        "stated_deadline_quote": quote,
    }, None


def latest_observations(actions: list[dict], observations: list[dict]) -> list[dict]:
    by_action: dict[str, dict] = {}
    for action in actions:
        if str(action.get("plan_slug", "")).startswith(CAP_PREFIX):
            by_action[action["action_id"]] = action
    latest: dict[str, dict] = {}
    for obs in observations:
        aid = obs.get("action_id")
        if aid not in by_action:
            continue
        if aid not in latest or (obs.get("as_of") or "") > (latest[aid].get("as_of") or ""):
            latest[aid] = obs
    selected = []
    for aid in sorted(latest):
        obs = latest[aid]
        if obs.get("status") == "Complete":
            continue
        action = by_action[aid]
        selected.append({**obs, "plan_slug": action["plan_slug"],
                         "action_text": action["action_text"]})
    return selected


def build_records(actions: list[dict], observations: list[dict], *, model: str,
                  cache: dict, api_fn=None) -> tuple[list[dict], list[dict], dict]:
    records: list[dict] = []
    errors: list[dict] = []
    stats = {"considered": 0, "model_calls": 0, "from_cache": 0, "published": 0, "errors": 0}
    for obs in latest_observations(actions, observations):
        text = obs.get("progress_text_clean") or ""
        if not text.strip():
            continue
        stats["considered"] += 1
        key = cache_key(text, model)
        entry = cache.get(key)
        response = entry.get("response") if isinstance(entry, dict) else None
        if response is not None and valid_response(response):
            stats["from_cache"] += 1
        else:
            system, user = build_prompt(obs["action_text"], obs["as_of"], text)
            stats["model_calls"] += 1
            response = llm_extract.extract_json(system, user, api_fn=api_fn, model=model)
            if response is None:
                errors.append(_error(obs, "StatedDeadlineModelError",
                                     "model returned no parseable JSON"))
                continue
            if valid_response(response):
                cache[key] = {
                    "model": model, "prompt_version": PROMPT_VERSION, "response": response,
                    "cached_at": datetime.now(timezone.utc).isoformat(),
                }
        record, error = extract_target(response, obs)
        if error:
            errors.append(error)
        elif record:
            records.append(record)
    stats["published"] = len(records)
    stats["errors"] = len(errors)
    return records, errors, stats
