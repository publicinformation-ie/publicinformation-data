"""The two system prompts under test, frozen as literal copies so that later
edits to production or to the 2026-10-07 sweep cannot change a rerun."""

# Production prompt before 2026-12-07 (OLD_PROMPT in the 2026-10-07 sweep).
_OLD = (
    "Return ONLY valid JSON. No markdown, no extra text, no code fences.\n"
    "Schema: {\"meeting_date\": \"YYYY-MM-DD\" or null, "
    "\"motions\": [{\"motion_text\": \"string\", \"proposer\": \"string or null\", "
    "\"seconder\": \"string or null\", \"status_label\": "
    "\"carried|carried_as_amended|not_carried|withdrawn|deferred|not_recorded\"}]}"
    "\nExtract motions from Irish local-authority council meeting minutes. "
    "A motion is a formal proposal put to a vote (often starting "
    "'That the council…' or 'Proposed by…'). "
    "'meeting_date' is the ISO date (YYYY-MM-DD) when stated in the document "
    "(full calendar date only), otherwise null."
)

# Production _SYSTEM_PROMPT as of 2026-12-07.
_NEW = (
    "Return ONLY valid JSON. No markdown, no extra text, no code fences.\n"
    "Schema: {\"meeting_date\": \"YYYY-MM-DD\" or null, "
    "\"motions\": [{\"motion_text\": \"string\", \"proposer\": \"string or null\", "
    "\"seconder\": \"string or null\", \"status_label\": "
    "\"carried|carried_as_amended|not_carried|withdrawn|deferred|not_recorded\"}]}"
    "\nExtract motions from Irish local-authority council meeting minutes. "
    "A motion is a formal proposal put to a vote (often starting "
    "'That the council…' or 'Proposed by…'). "
    "'meeting_date' is the ISO date (YYYY-MM-DD) when stated in the document "
    "(full calendar date only), otherwise null."
    "\nCopy 'motion_text' word for word from the minutes: do not reword, summarise "
    "or complete it, and do not use an agenda heading in place of the motion's own "
    "wording. Where the motion is quoted, copy the quoted wording. If the motion is "
    "not set out in its own words, copy the sentence that records the decision."
    "\nDo not include: votes of sympathy or congratulations; a notice of motion that "
    "the minutes show was not considered, not moved or not reached; or a suggestion, "
    "request or discussion point that was neither seconded nor put to the meeting "
    "for a decision. Do include a motion with no recorded seconder if the minutes "
    "show the meeting decided on it."
)

PROMPTS: dict[str, str] = {"old": _OLD, "new": _NEW}
