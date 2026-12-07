# extract_stated_deadlines

Fifth step of `actions_pipeline`, reading `resolve_action_identity/output.json` (`actions` and `observations`). For each action it finds the delivery target a progress update states, for example "expected by Q2 2026", and publishes it only with a verbatim quote.

**Paid step.** It makes one model call per uncached observation (`paid_steps` in `pipeline.json`). Never run it without the user's explicit permission for that run.

## Scope

- Climate Action Plan actions only (`plan_slug` starting `climate-action-plan-`).
- Only the latest observation of each selected action (by `as_of`). Observations with status `Complete` are skipped, as are those with empty update text.

## Model and cache

The model is `STATED_DEADLINE_MODEL`, falling back to `MOTIONS_LLM_MODEL`, then `deepseek-v4.1-flash`. The prompt version is `PROMPT_VERSION` in `stated_deadlines.py`. `cache.json` is keyed by sha256 of the update text, prompt version and model, so a re-run with unchanged inputs makes no model call. Only schema-valid responses are cached. `--force` does not bypass the cache; delete `cache.json` to redo the calls.

## Output

`output.json`: `{"metadata": {"step", "generated_at", "considered", "model_calls", "from_cache", "stated_deadline_count"}, "stated_deadlines": [...]}`.

## Errors

`errors.json` is reset on each run.

| `error_type` | Cause |
|---|---|
| `StatedDeadlineModelError` | No key, network failure, or a reply that is not JSON |
| `StatedDeadlineInvalidResponse` | JSON does not match the response schema |
| `StatedDeadlineDateUnparseable` | The target label does not parse to a dated precision |
| `StatedDeadlineQuoteNotInSource` | The quote is not a substring of the update text |
| `StatedDeadlineNotDeliveryTarget` | The quote signals commencement, not delivery |
| `StatedDeadlineBeforeReport` | A delivery target ends before the report's `as_of` while the observation is neither `Delayed` nor `Modified` |
