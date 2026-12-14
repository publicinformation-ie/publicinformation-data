"""Shared domain model and helpers for policy_library_pipeline.

Kept deliberately small and importable by every step: lifecycle stage
vocabulary, URL normalisation, candidate identity, and publisher name
resolution against the canonical public-bodies candidates list.
"""
import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from lib.body_matching import best_match, normalise

STAGES = [
    "framework",
    "strategy",
    "action-plan",
    "investment-plan",
    "progress-report",
    "review",
]

_TRACKING_PARAMS = {"utm", "gclid", "fbclid", "mc_cid", "mc_eid", "_ga"}


def normalize_url(url: str) -> str:
    """Normalise a URL for identity comparison.

    Lowercases scheme and host, removes default ports, strips tracking
    query parameters, sorts remaining query parameters, removes fragments,
    and removes trailing slashes from non-root paths.
    """
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = parts.port
    netloc = host
    if port is not None and not (
        (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    ):
        netloc = f"{host}:{port}"
    if parts.username or parts.password:
        userinfo = parts.username or ""
        if parts.password:
            userinfo += f":{parts.password}"
        netloc = f"{userinfo}@{netloc}"

    path = parts.path
    if path == "/":
        path = ""
    elif path.endswith("/"):
        path = path.rstrip("/")

    pairs = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        lower = key.lower()
        if lower in _TRACKING_PARAMS or lower.startswith("utm_"):
            continue
        pairs.append((key, value))
    query = urlencode(sorted(pairs))

    return urlunsplit((scheme, netloc, path, query, ""))


def candidate_key(record: dict) -> str:
    """Stable identity for a candidate: SHA-256 of its normalised URL."""
    return hashlib.sha256(normalize_url(record["url"]).encode("utf-8")).hexdigest()


def resolve_body(name: str, candidates: list) -> dict:
    """Resolve a publisher name against canonical public-body candidates.

    candidates has the shape returned by lib.body_matching.load_candidates:
    (public_body_id, name, normalised_name). Exact normalised-name match
    wins; otherwise the repo's best_match at MATCH_THRESHOLD; otherwise
    public_body_id is None.
    """
    query = normalise(name)
    for public_body_id, _, candidate_norm in candidates:
        if candidate_norm == query:
            return {
                "public_body_id": public_body_id,
                "public_body_match": "exact",
                "match_score": 1.0,
            }
    public_body_id, score = best_match(query, candidates)
    if public_body_id is not None:
        return {
            "public_body_id": public_body_id,
            "public_body_match": "fuzzy",
            "match_score": round(score, 4),
        }
    return {
        "public_body_id": None,
        "public_body_match": None,
        "match_score": round(score, 4),
    }
