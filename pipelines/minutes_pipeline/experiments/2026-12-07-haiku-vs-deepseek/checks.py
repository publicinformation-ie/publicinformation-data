"""Deterministic checks on extracted motions. No LLM, no network.

Every window and phrase here was fixed before any experiment results existed.
"""
import re

NGRAM = 5
WORDING_FOUND = 0.8
MATCH_IOU = 0.8
SPLIT_CONTAINMENT = 0.8
# (words before, words after) the motion's location
SECONDER_WINDOW = (60, 60)
DECISION_WINDOW = (40, 80)
NOT_CONSIDERED_WINDOW = (0, 40)

_CARRIED = ("carried", "carried_as_amended")
_PHRASES = {
    "defeated": ("not_carried",), "lost": ("not_carried",),
    "carried": _CARRIED, "agreed": _CARRIED, "adopted": _CARRIED,
    "resolved": _CARRIED, "noted": ("carried", "not_recorded"),
    "deferred": ("deferred",), "withdrawn": ("withdrawn",),
}
# "carried out/forward/over" is not a decision; "carried on" only with vote wording
_NOT_A_DECISION = {"out", "forward", "over"}
_CARRIED_ON = {("the", "proposal"), ("the", "casting"), ("a", "show"), ("a", "vote")}
_NO_SECONDER = {"", "null", "none", "n a", "not recorded", "not stated", "unknown"}
_NOT_CONSIDERED = {("not", "considered"), ("not", "moved"), ("not", "reached")}
_VAGUE = re.compile(
    r"^(this|it|same|which|the (motion|matter|report|above))( was| is)?( unanimously)? "
    r"(agreed|carried|adopted|approved|noted|proposed|seconded)\b")
_FORM_LINE = re.compile(r"proposed\s*,?\s*seconded\s+and\s+considered")


def tokens(text) -> list[str]:
    return re.findall(r"\w+", str(text or "").lower())


def _motion_tokens(motion) -> list[str]:
    return tokens(motion.get("motion_text"))


def vague(text) -> bool:
    """The text records that something was decided without saying what."""
    words = tokens(text)
    return "that" not in words[3:] and bool(_VAGUE.match(" ".join(words)))


def _locate(words: list[str], index: dict, total: int):
    """Return (wording share, spans). A span is [start, end) in minutes tokens.

    Spans are the places where most of the motion's sequences sit together;
    equally good places (an agenda list and the body, say) are all returned.
    """
    size = min(NGRAM, len(words))
    if not size:
        return 0.0, []
    grams = [tuple(words[i:i + size]) for i in range(len(words) - size + 1)]
    positions = index(size)
    found = [g for g in grams if g in positions]
    share = len(found) / len(grams)
    hits = sorted((p, g) for g in set(found) for p in positions[g])
    reach = len(words) * 3 // 2 + 10
    clusters = []
    for first, (start, _) in enumerate(hits):
        inside = []
        for position, gram in hits[first:]:
            if position - start > reach:
                break
            inside.append((position, gram))
        clusters.append((len({g for _, g in inside}), start,
                         min(inside[-1][0] + size, total)))
    spans: list[tuple[int, int]] = []
    best = max((c[0] for c in clusters), default=0)
    for count, start, end in clusters:
        if count == best and (not spans or start >= spans[-1][1]):
            spans.append((start, end))
    return share, spans


def _indexer(text_words: list[str]):
    cache: dict = {}

    def index(size):
        if size not in cache:
            positions: dict = {}
            for i in range(len(text_words) - size + 1):
                positions.setdefault(tuple(text_words[i:i + size]), []).append(i)
            cache[size] = positions
        return cache[size]

    return index


def _windows(spans, others, window, total):
    """Slices around each span, stopping at the neighbouring motions."""
    before, after = window
    for start, end in spans:
        floor = max((e for _, e in others if e <= start), default=0)
        ceiling = min((s for s, _ in others if s >= end), default=total)
        yield max(floor, start - before), min(ceiling, end + after)


def _supported_statuses(words: list[str]) -> list[tuple]:
    """For each decision phrase in `words`, the statuses it supports."""
    found = []
    for i, word in enumerate(words):
        if word == "carried" and words[i + 1:i + 2]:
            follows = words[i + 1]
            if follows in _NOT_A_DECISION or (
                    follows == "on" and tuple(words[i + 2:i + 4]) not in _CARRIED_ON):
                continue
        if word == "carried" and i and words[i - 1] == "not":
            found.append(("not_carried",))
        elif word in _PHRASES:
            found.append(_PHRASES[word])
    return found


def check_motions(motions: list[dict], text: str) -> list[dict]:
    text_words = tokens(text)
    total, index = len(text_words), _indexer(text_words)
    located = [_locate(_motion_tokens(m), index, total) for m in motions]
    results, seen = [], set()
    for number, (motion, (share, spans)) in enumerate(zip(motions, located)):
        others = [span for other, (_, theirs) in enumerate(located)
                  if other != number for span in theirs]

        def near(window):
            return [text_words[a:b] for a, b in _windows(spans, others, window, total)]

        seconded = any("seconded" in words for words in near(SECONDER_WINDOW))
        phrases = [statuses for words in near(DECISION_WINDOW)
                   for statuses in _supported_statuses(words)]
        status = motion.get("status_label")
        skipped = any(pair in _NOT_CONSIDERED
                      for words in near(NOT_CONSIDERED_WINDOW)
                      for pair in zip(words, words[1:]))
        key = " ".join(_motion_tokens(motion))
        results.append({
            "wording_share": share,
            "wording_found": share >= WORDING_FOUND,
            "seconder_evidence": seconded,
            "decision_present": bool(phrases),
            "status_mismatch": bool(phrases)
            and not any(status in statuses for statuses in phrases),
            "not_considered": skipped,
            "vague": vague(motion.get("motion_text")),
            "duplicate": key in seen,
        })
        seen.add(key)
    return results


def count_gap(motions: list[dict], text: str) -> int:
    """"seconded" in the minutes minus extracted motions that have a seconder."""
    body = _FORM_LINE.sub(" ", (text or "").lower())
    with_seconder = sum(1 for m in motions
                        if " ".join(tokens(m.get("seconder"))) not in _NO_SECONDER)
    return len(re.findall(r"\bseconded\b", body)) - with_seconder


def match(a: list[dict], b: list[dict]) -> list[tuple[int, int]]:
    """One-to-one pairs by token-set overlap, closest first."""
    sets_a = [set(_motion_tokens(m)) for m in a]
    sets_b = [set(_motion_tokens(m)) for m in b]
    scored = []
    for i, x in enumerate(sets_a):
        for j, y in enumerate(sets_b):
            if x | y and len(x & y) / len(x | y) >= MATCH_IOU:
                scored.append((-len(x & y) / len(x | y), i, j))
    pairs, used_a, used_b = [], set(), set()
    for _, i, j in sorted(scored):
        if i not in used_a and j not in used_b:
            pairs.append((i, j))
            used_a.add(i)
            used_b.add(j)
    return sorted(pairs)


def _label(motion, check, matched_others) -> str:
    words = set(_motion_tokens(motion))
    if not check["duplicate"] and words and any(
            len(words & other) / len(words) >= SPLIT_CONTAINMENT
            for other in matched_others):
        return "split"
    if (check["duplicate"] or check["not_considered"] or not check["wording_found"]
            or not (check["decision_present"] or check["seconder_evidence"])):
        return "suspect"
    if check["decision_present"] and not check["status_mismatch"] and not check["vague"]:
        return "supported"
    return "unclear"


def differences(a: list[dict], b: list[dict],
                text: str) -> tuple[list[str], list[str]]:
    """Labels of the motions each side has that the other does not."""
    pairs = match(a, b)

    def side(mine, theirs, matched_mine, matched_theirs):
        results = check_motions(mine, text)
        others = [set(_motion_tokens(theirs[j])) for j in matched_theirs]
        return [_label(m, results[i], others)
                for i, m in enumerate(mine) if i not in matched_mine]

    in_a, in_b = {i for i, _ in pairs}, {j for _, j in pairs}
    return side(a, b, in_a, in_b), side(b, a, in_b, in_a)
