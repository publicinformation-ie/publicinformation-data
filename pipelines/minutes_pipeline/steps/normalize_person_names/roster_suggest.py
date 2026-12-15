"""Roster-backed merge suggestions for the person registry (pure core).

Reads the councillors pipeline roster, the motions corpus, the person
registry and the Tier-1 review file, and produces suggested merges /
display changes for a human to approve. Nothing here writes `persons.json`
and nothing is merged automatically.

Councillor names come from contactyourtd.ie, an independent, manually
maintained aggregator that is not an official source. Its list may lag
resignations and co-options. Treat each suggestion as a lead to confirm,
not as proof.

Current-term rule: a key is eligible only if every corpus occurrence of
that key in that council is dated on/after TERM_START (2024-06-07).
"""
import sys
from datetime import date
from pathlib import Path

try:
    from steps.normalize_person_names.generate_persons import (
        _compatible_full,
        _per_body_key_stats,
    )
    from steps.normalize_person_names.person_names import person_key
except ImportError:  # run as a plain script from this directory
    sys.path.insert(0, str(Path(__file__).parent))
    from generate_persons import _compatible_full, _per_body_key_stats
    from person_names import person_key

TERM_START = "2024-06-07"
TERM_START_DATE = date(2024, 6, 7)

CAVEAT = ("Councillor names come from contactyourtd.ie, an independent, "
          "manually maintained aggregator that is not an official source. "
          "Its list may lag resignations and co-options. Treat each "
          "suggestion as a lead to confirm, not as proof.")


def is_current_term_date(value) -> bool:
    """True only for an ISO date string on/after TERM_START.

    Fails closed: missing, malformed or non-date values are not current term.
    """
    if not isinstance(value, str):
        return False
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return False
    return parsed >= TERM_START_DATE


def roster_key(first_name: str, last_name: str) -> tuple[str, bool]:
    """person_key of the printed name, with all-caps 2-3 letter first-name
    tokens (e.g. "TP") read as separate initials. Returns (key, split)."""
    tokens = (first_name or "").split()
    split = False
    if tokens:
        first = tokens[0]
        if 2 <= len(first) <= 3 and first.isalpha() and first.isupper():
            tokens = [ch for ch in first] + tokens[1:]
            split = True
    printed = " ".join(tokens + [last_name or ""]).strip()
    return person_key(printed), split


def _surname_of(key: str) -> str:
    toks = key.split()
    return toks[-1] if toks else ""


def _initial_compatible(source_key: str, full_key: str) -> bool:
    """First-initial (and middle-token) compatibility, ignoring surname."""
    st, ft = source_key.split(), full_key.split()
    if len(st) < 2 or len(ft) < 2 or not ft[0].startswith(st[0]):
        return False
    return len(st) == 2 or ft[1:-1] == st[1:-1]


def _roster_entries(roster: list[dict]) -> dict[str, list[dict]]:
    by_slug: dict[str, list[dict]] = {}
    for rec in roster:
        slug = rec.get("authority_slug") or rec.get("public_body_slug") or ""
        first, last = rec.get("first_name"), rec.get("last_name")
        if not first or not last:
            parts = (rec.get("name") or "").split()
            first = parts[0] if parts else ""
            last = " ".join(parts[1:]) if len(parts) > 1 else ""
        key, split = roster_key(first, last)
        unsplit = person_key(f"{first} {last}")
        by_slug.setdefault(slug, []).append({
            "record": rec, "key": key, "unsplit_key": unsplit,
            "split": split, "surname": _surname_of(key),
        })
    return by_slug


def build_suggestions(roster: list[dict], records: list[dict],
                      registry: list[dict], review: dict) -> dict:
    """Return the roster-review document (see module docstring/plan D6-D7)."""
    stats = _per_body_key_stats(records)
    roster_by_slug = _roster_entries(roster)
    registry_by_slot = {
        (s, k): e for e in registry
        if (s := e.get("public_body_slug")) and (k := e.get("key"))
    }
    settled = {
        (e.get("public_body_slug"), k)
        for e in registry for k in e.get("merged_from", []) or []
    }

    caveat = CAVEAT
    council_last_update: dict[str, object] = {}
    for rec in roster:
        slug = rec.get("authority_slug") or rec.get("public_body_slug") or ""
        prov = rec.get("provenance") or {}
        if prov.get("caveat"):
            caveat = prov["caveat"]
        if slug and slug not in council_last_update:
            council_last_update[slug] = prov.get("council_last_update")

    suggestions: list[dict] = []
    unsettled: list[dict] = []
    seen_suggestions: set[tuple[str, str]] = set()
    accounted: set[tuple[str, str]] = set()

    def stat(slug, key):
        return stats.get((slug, key), {"count": 0, "range": [None, None], "dates": []})

    def entry_term_stats(slug, reg) -> dict:
        """Occurrence stats across an entry's primary key and merged aliases."""
        count = 0
        dates: list = []
        for k in [reg.get("key"), *(reg.get("merged_from") or [])]:
            s = stat(slug, k)
            count += s["count"]
            dates.extend(s.get("dates") or [])
        dated = sorted(d for d in dates if d)
        rng = [dated[0], dated[-1]] if dated else [None, None]
        current = sum(1 for d in dates if is_current_term_date(d))
        return {
            "count": count, "dates": dates, "range": rng,
            "current": current, "earlier": count - current,
            "undated": count - len(dates),
        }

    def slot_term_stats(slug, key) -> dict:
        reg_entry = registry_by_slot.get((slug, key))
        if reg_entry is not None:
            return entry_term_stats(slug, reg_entry)
        s = stat(slug, key)
        dates = s.get("dates") or []
        current = sum(1 for d in dates if is_current_term_date(d))
        return {
            "count": s["count"], "dates": dates, "range": s["range"],
            "current": current, "earlier": s["count"] - current,
            "undated": s["count"] - len(dates),
        }

    def dates_all_current(tstats: dict) -> bool:
        return (bool(tstats["dates"]) and len(tstats["dates"]) == tstats["count"]
                and all(is_current_term_date(d) for d in tstats["dates"]))

    def entry_has_current_term(slug, reg) -> bool:
        return entry_term_stats(slug, reg)["current"] > 0

    def entry_current_term(slug, reg) -> bool:
        return dates_all_current(entry_term_stats(slug, reg))

    def add_unsettled(slug, source_key, case, reason, detail):
        unsettled.append({
            "public_body_slug": slug, "source_key": source_key,
            "case": case, "reason": reason, "detail": detail,
        })
        accounted.add((slug, source_key))

    def resolve(slug, source_key, case, matches):
        """Exactly one roster match: merge, differs, or display change."""
        entry = matches[0]
        rec = entry["record"]
        rkey = entry["key"]
        tstats = slot_term_stats(slug, source_key)
        base = {
            "suggestion_id": f"{slug}/{source_key}",
            "case": case,
            "public_body_slug": slug,
            "source_key": source_key,
            "source_count": tstats["count"],
            "source_current_term_count": tstats["current"],
            "source_earlier_term_count": tstats["earlier"],
            "source_range": tstats["range"],
            "roster": {
                "councillor_id": rec.get("councillor_id"),
                "name": rec.get("name"),
                "lea_name": rec.get("lea_name"),
                "source_url": (rec.get("provenance") or {}).get("source_url"),
            },
            "approved": False,
        }
        if entry["split"]:
            base["flags"] = ["roster_initials_split"]

        # A same-surname full entry with a compatible initial (e.g. roster
        # "Mike" vs registry "michael", or a competing Michael vs Martin)
        # is reported as unsettled for both merges and display changes,
        # never guessed across.
        src_toks = source_key.split()
        others = sorted(
            k for (s, k) in registry_by_slot
            if s == slug and k != source_key and k != rkey
            and len(k.split()) >= 2 and _surname_of(k) == entry["surname"]
            and (len(src_toks) < 2 or _initial_compatible(source_key, k))
        )
        if others:
            add_unsettled(
                slug, source_key, case, "registry_name_differs",
                "registry has other full-name entries for this surname: "
                f"{', '.join(others)}")
            return

        target = registry_by_slot.get((slug, rkey))
        if rkey != source_key and target is not None:
            tstat = stat(slug, rkey)
            suggestions.append({
                **base, "kind": "merge", "target_key": rkey,
                "target_count": tstat["count"] if (slug, rkey) in stats
                else target.get("count"),
                "target_range": tstat["range"],
            })
            seen_suggestions.add((slug, source_key))
            accounted.add((slug, source_key))
            return

        if rkey == source_key:
            suggestions.append({**base, "kind": "display_change",
                                "display": rec.get("name")})
            seen_suggestions.add((slug, source_key))
            accounted.add((slug, source_key))
            return

        suggestions.append({**base, "kind": "display_change",
                            "display": rec.get("name")})
        seen_suggestions.add((slug, source_key))
        accounted.add((slug, source_key))

    def consider(slug, source_key, case, matches):
        if ((slug, source_key) in settled
                or (slug, source_key) in seen_suggestions
                or (slug, source_key) in accounted):
            return
        if (slug, source_key) not in registry_by_slot:
            return  # stale corpus candidate with no registry entry to change
        reg_entry = registry_by_slot.get((slug, source_key))
        if reg_entry is not None and reg_entry.get("councillor_id"):
            return  # already linked: never re-suggested or overwritten
        tstats = slot_term_stats(slug, source_key)
        if not dates_all_current(tstats):
            undated = tstats["undated"]
            note = (f" including {undated} undated occurrence(s)" if undated else "")
            add_unsettled(
                slug, source_key, case, "spans_earlier_term",
                f"occurrences of {source_key!r} in {slug} are not all dated "
                f"on/after {TERM_START}{note} (range {tstats['range']}); "
                "merges are key-level, so earlier-term occurrences are left alone")
            return
        if not matches:
            add_unsettled(slug, source_key, case, "no_roster_match",
                          f"no current {slug} councillor on the roster matches "
                          f"{source_key!r}")
        elif len(matches) > 1:
            names = ", ".join(sorted(m["record"].get("name") or "" for m in matches))
            add_unsettled(slug, source_key, case, "multiple_roster_matches",
                          f"multiple roster councillors match {source_key!r}: {names}")
        else:
            resolve(slug, source_key, case, matches)

    # Case 1: ambiguous initial forms.
    for item in (review or {}).get("initial_full", {}).get("ambiguous", []):
        slug, source = item.get("public_body_slug"), item.get("initial_key")
        if not slug or not source:
            continue
        matches = [e for e in roster_by_slug.get(slug, [])
                   if e["surname"] == _surname_of(source)
                   and _compatible_full(source, e["key"])]
        consider(slug, source, "initial", matches)

    # Case 2: surname-only keys.
    for item in (review or {}).get("surname_only", {}).get("ambiguous", []):
        slug, source = item.get("public_body_slug"), item.get("surname_key")
        if not slug or not source:
            continue
        matches = [e for e in roster_by_slug.get(slug, []) if e["surname"] == source]
        consider(slug, source, "surname_only", matches)

    # Case 3: surname spelling pairs.
    for item in (review or {}).get("surname_spelling", []) or []:
        slug = item.get("public_body_slug")
        a, b = item.get("surname_a"), item.get("surname_b")
        if not slug or not a or not b:
            continue
        roster_surnames = {e["surname"] for e in roster_by_slug.get(slug, [])}
        on_a, on_b = a in roster_surnames, b in roster_surnames
        if on_a and on_b:
            for source in list(item.get("keys_a", [])) + list(item.get("keys_b", [])):
                if (slug, source) in settled or (slug, source) in seen_suggestions:
                    continue
                add_unsettled(
                    slug, source, "spelling", "confirmed_distinct",
                    f"both spellings {a!r} and {b!r} occur on the {slug} roster; "
                    "treated as two people")
            continue
        if not on_a and not on_b:
            for source in list(item.get("keys_a", [])) + list(item.get("keys_b", [])):
                if (slug, source) in settled or (slug, source) in seen_suggestions:
                    continue
                add_unsettled(
                    slug, source, "spelling", "no_roster_match",
                    f"neither spelling {a!r} nor {b!r} occurs on the {slug} roster")
            continue
        good, sources = (b, item.get("keys_a", [])) if on_b else (a, item.get("keys_b", []))
        for source in sources:
            matches = [
                e for e in roster_by_slug.get(slug, [])
                if e["surname"] == good and _initial_compatible(source, e["key"])
            ]
            consider(slug, source, "spelling", matches)

    # Case 4: exact-match link suggestions. A link is emitted only for
    # current-term occurrences (the emission date gate keeps earlier/undated
    # occurrences null), so a key spanning earlier terms is still eligible.
    for (slug, key), reg in sorted(registry_by_slot.items()):
        if ((slug, key) in settled or (slug, key) in seen_suggestions
                or (slug, key) in accounted):
            continue
        if not entry_has_current_term(slug, reg):
            continue
        matches = [e for e in roster_by_slug.get(slug, [])
                   if e["key"] == key or e["unsplit_key"] == key]
        if not matches:
            continue
        if len(matches) > 1:
            names = ", ".join(sorted(m["record"].get("name") or "" for m in matches))
            add_unsettled(slug, key, "exact", "multiple_roster_matches",
                          f"multiple roster councillors match {key!r}: {names}")
            continue
        entry = matches[0]
        rec = entry["record"]
        stored = reg.get("councillor_id")
        if stored:
            if stored != rec.get("councillor_id"):
                add_unsettled(
                    slug, key, "exact", "stored_id_conflict",
                    f"registry entry has councillor_id {stored!r} but the sole "
                    f"{slug} roster match for {key!r} is "
                    f"{rec.get('name')!r} ({rec.get('councillor_id')!r}); "
                    "not overwriting")
            continue  # never overwrite a stored ID
        estats = entry_term_stats(slug, reg)
        base = {
            "suggestion_id": f"{slug}/{key}",
            "case": "exact",
            "public_body_slug": slug,
            "source_key": key,
            "source_count": estats["count"],
            "source_current_term_count": estats["current"],
            "source_earlier_term_count": estats["earlier"],
            "source_range": estats["range"],
            "roster": {
                "councillor_id": rec.get("councillor_id"),
                "name": rec.get("name"),
                "lea_name": rec.get("lea_name"),
                "source_url": (rec.get("provenance") or {}).get("source_url"),
            },
            "approved": False,
        }
        if entry["split"]:
            base["flags"] = ["roster_initials_split"]
        suggestions.append({**base, "kind": "link", "target_key": key})
        seen_suggestions.add((slug, key))
        accounted.add((slug, key))

    # Roster-driven pass for remaining wholly-current-term keys: initial+
    # surname and surname-only keys that match exactly one roster councillor
    # (e.g. "p horgan" -> Peter Horgan) yield the existing merge/display
    # suggestion. These remain individual approvals, and the strict term guard
    # stays because merges/display changes are key-level.
    for (slug, key), reg in sorted(registry_by_slot.items()):
        if (slug, key) in settled or (slug, key) in accounted:
            continue
        if reg.get("councillor_id"):
            continue
        if not entry_current_term(slug, reg):
            continue
        toks = key.split()
        if len(toks) == 1:
            case = "surname_only"
            matches = [
                e for e in roster_by_slug.get(slug, [])
                if e["surname"] == key
            ]
        elif len(toks) >= 2 and len(toks[0]) == 1:
            case = "initial"
            surname = _surname_of(key)
            matches = [
                e for e in roster_by_slug.get(slug, [])
                if e["surname"] == surname
                and _initial_compatible(key, e["key"])
            ]
        else:
            continue
        if not matches:
            continue  # left for not_on_roster below
        if len(matches) > 1:
            names = ", ".join(sorted(m["record"].get("name") or "" for m in matches))
            add_unsettled(slug, key, case, "multiple_roster_matches",
                          f"multiple roster councillors match {key!r}: {names}")
        else:
            resolve(slug, key, case, matches)

    # Every unlinked registry key with a current-term occurrence must land in
    # exactly one of suggestions / unsettled / not_on_roster; keys spanning
    # earlier terms that no earlier case touched are reported as unsettled.
    not_on_roster = []
    for (slug, key), reg in sorted(registry_by_slot.items()):
        if (slug, key) in settled or (slug, key) in accounted:
            continue
        if reg.get("councillor_id"):
            continue
        estats = entry_term_stats(slug, reg)
        if estats["current"] == 0:
            continue
        if not dates_all_current(estats):
            undated = estats["undated"]
            note = (f" including {undated} undated occurrence(s)" if undated else "")
            add_unsettled(
                slug, key, "registry", "spans_earlier_term",
                f"occurrences of {key!r} in {slug} are not all dated "
                f"on/after {TERM_START}{note} (range {estats['range']}); "
                "merges are key-level, so earlier-term occurrences are left alone")
            continue
        roster_keys = set()
        for e in roster_by_slug.get(slug, []):
            roster_keys.add(e["key"])
            roster_keys.add(e["unsplit_key"])
        if key not in roster_keys:
            not_on_roster.append({
                "public_body_slug": slug, "key": key,
                "count": estats["count"], "range": estats["range"],
            })
        else:
            # Should have been handled by Case 4/resolve; keep it visible
            # rather than silently dropping it.
            add_unsettled(
                slug, key, "registry", "unhandled_exact_match",
                f"exact roster match for {key!r} in {slug} reached the "
                "pack fallback without a suggestion or earlier decision")

    roster_ids_by_slug: dict[str, set] = {}
    for rec in roster:
        slug = rec.get("authority_slug") or rec.get("public_body_slug") or ""
        cid = rec.get("councillor_id")
        if slug and cid:
            roster_ids_by_slug.setdefault(slug, set()).add(cid)
    stale_links = []
    for (slug, key), reg in registry_by_slot.items():
        cid = reg.get("councillor_id")
        if cid and cid not in roster_ids_by_slug.get(slug, set()):
            stale_links.append({
                "public_body_slug": slug, "key": key, "councillor_id": cid,
            })
    stale_links.sort(key=lambda r: (r["public_body_slug"], r["key"]))

    suggestions.sort(key=lambda s: (s["public_body_slug"], s["source_key"], s["case"]))
    unsettled.sort(key=lambda u: (u["public_body_slug"], u["source_key"], u["case"]))
    # De-duplicate unsettled rows for the same slot+reason (spelling pairs).
    deduped, seen_u = [], set()
    for u in unsettled:
        marker = (u["public_body_slug"], u["source_key"], u["case"], u["reason"])
        if marker not in seen_u:
            seen_u.add(marker)
            deduped.append(u)

    return {
        "caveat": caveat,
        "term_start": TERM_START,
        "council_last_update": council_last_update,
        "approve_links": False,
        "suggestions": suggestions,
        "unsettled": deduped,
        "not_on_roster": not_on_roster,
        "stale_links": stale_links,
    }
