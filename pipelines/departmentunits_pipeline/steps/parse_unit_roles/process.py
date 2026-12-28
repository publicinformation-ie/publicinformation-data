#!/usr/bin/env python3
"""Split each captured role title into grade and unit, under its page heading.

Reads the committed captures in data/captures/. grades.json is the reviewed list
of job grades; a title whose grade is not in it goes to errors.json.
"""
import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from lib.file_utils import append_errors, errors_outside_bodies, read_json, write_json, write_status

STEP_NAME = "parse_unit_roles"

# Posts that head the whole department rather than a unit of it.
_TOP_GRADES = {"Secretary General", "Second Secretary General",
               "Deputy Secretary General", "Deputy Secretary Generals", "Deputy Secretary"}
_QUALIFIER = re.compile(r"\((?:acting|temporary|principal|po)\)", re.IGNORECASE)
_ACTING = re.compile(r"^(?:acting\s+|a/\s*)", re.IGNORECASE)
_JOIN = re.compile(
    r"^(?:\s*[,:–-]|\s+with responsibility for(?: the)?(?=\s)|\s+(?:for|of|in|at)(?: the)?(?=\s)|(?=\s))\s*")

_MESSAGES = {
    "no_unit_in_title": "the title gives a grade but no unit",
    "unknown_grade": "the title does not start with a grade in grades.json",
    "heading_names_no_unit": "the page heading is a post, not a unit",
    "nested_heading": "the role sits under a sub-heading the parser does not understand",
    "names_official": "held back at capture: the text names an official",
    "no_role_title": "held back at capture: the post has a holder but no title",
}


def split_title(title: str, grades: list[str]) -> tuple[str | None, str | None]:
    """(grade, unit). (None, None) when the grade is unknown or unclear."""
    text = " ".join(_QUALIFIER.sub(" ", title).split())
    ordered = sorted(grades, key=len, reverse=True)
    for candidate in (text, _ACTING.sub("", text)):
        for grade in ordered:
            if not candidate.lower().startswith(grade.lower()):
                continue
            rest = candidate[len(grade):]
            if not rest.strip():
                return grade, None
            join = _JOIN.match(rest)
            if join is None:
                continue
            unit = rest[join.end():].strip().rstrip(".").strip()
            if unit.lower().startswith("the "):
                unit = unit[4:]
            if not unit or unit.startswith(("and ", "&", "/")):
                return None, None
            return grade, unit
    return None, None


def _is_top(grade, unit):
    return grade in _TOP_GRADES and (unit is None or unit.startswith("Department of "))


def parse_department(capture: dict, department_id: int, grades: list[str]) -> tuple[list[dict], list[dict]]:
    """(roles, errors). Every role block ends up in exactly one of the two."""
    roles, errors = [], []

    def error(kind, **context):
        errors.append({"step": STEP_NAME, "error_type": kind, "error_message": _MESSAGES[kind],
                       "context": {"public_body_id": department_id,
                                   "source_url": capture["page_url"], **context}})

    blocks = capture["blocks"]
    section, heading_text, group, nested = "", "", None, False
    marked, after_marker, first_in_section = False, False, True
    for index, block in enumerate(blocks):
        if block["kind"] == "direct_reports":
            after_marker = True
            continue
        if block["kind"] == "heading":
            text, level = block["text"], block["level"]
            grade, unit = split_title(text, grades)
            if level == 2 or (group == "Agencies" and level == 4):
                if level == 2:
                    group = text
                if _is_top(grade, unit):
                    section = ""
                elif grade is None:
                    section = " ".join(_QUALIFIER.sub(" ", text).split())
                else:
                    section = unit  # None when the heading is only a post
                heading_text, nested, after_marker, first_in_section = text, False, False, True
                marked = False
                for later in blocks[index + 1:]:
                    if later["kind"] == "heading" and (later["level"] == 2 or (group == "Agencies" and later["level"] == 4)):
                        break
                    marked = marked or later["kind"] == "direct_reports"
            else:
                nested = not (grade and unit is None)
            continue

        title = block["title"]
        grade, unit = split_title(title, grades)
        first, first_in_section = first_in_section, False
        if nested:
            error("nested_heading", title=title, role_url=block["role_url"], heading=heading_text)
            continue
        if marked:
            head = not after_marker
        else:  # no marker: a senior first post heads the section
            head = first and grade is not None and grade != "Principal Officer"

        if _is_top(grade, unit) or (head and section == ""):
            position, unit_name = "department", None
        elif head:
            if section is None:
                error("heading_names_no_unit", title=title, role_url=block["role_url"], heading=heading_text)
                continue
            position, unit_name = "head", section
        else:
            if unit is None:
                error("unknown_grade" if grade is None else "no_unit_in_title",
                      title=title, role_url=block["role_url"], heading=heading_text)
                continue
            position, unit_name = "report", unit

        roles.append({
            "department_id": department_id, "role_key": f"{department_id}:{index}",
            "title": title, "grade": grade, "unit_name": unit_name, "section": section or "",
            "heading": heading_text, "position": position, "role_url": block["role_url"],
            "source_url": capture["page_url"], "source_updated": capture["source_updated"],
            "retrieved": capture["retrieved"],
        })

    for item in capture.get("held_back", []):
        error(item["reason"], role_url=item["role_url"])
    return roles, errors


def sections_of(roles):
    """The units named by page headings, once each."""
    seen = {}
    for role in roles:
        if role["section"]:
            seen.setdefault((role["department_id"], role["section"]),
                            {"department_id": role["department_id"], "name": role["section"],
                             "heading": role["heading"]})
    return list(seen.values())


def main():
    parser = argparse.ArgumentParser(description="Parse captured department roles into grades and units")
    parser.add_argument("--input", default=None, help="unused: this step reads data/captures/")
    parser.add_argument("--output", default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--public-body", type=int, default=None, dest="public_body")
    args = parser.parse_args()

    step_dir = Path(__file__).parent
    data_dir = step_dir.parent.parent / "data"
    output_path = Path(args.output) if args.output else step_dir / "output.json"
    if not args.force and output_path.exists():
        print(f"Output exists at {output_path}, skipping (use --force to re-run)")
        return

    try:
        grades = read_json(step_dir / "grades.json")
        departments = read_json(data_dir / "departments.json")
        missing = [d["slug"] for d in departments
                   if not (data_dir / "captures" / f"{d['slug']}.json").exists()]
        if missing:
            raise ValueError(f"departments without a capture: {missing}")
        if args.public_body is not None:
            departments = [d for d in departments if d["public_body_id"] == args.public_body]
        roles, errors = [], []
        for department in departments:
            capture = read_json(data_dir / "captures" / f"{department['slug']}.json")
            found, problems = parse_department(capture, department["public_body_id"], grades)
            listed = sum(b["kind"] == "role" for b in capture["blocks"]) + len(capture["held_back"])
            if len(found) + len(problems) != listed:
                raise ValueError(f"{department['slug']}: {listed} roles listed, "
                                 f"{len(found)} parsed and {len(problems)} in errors")
            if not any(r["unit_name"] for r in found):
                raise ValueError(f"{department['slug']}: no units")
            roles += found
            errors += problems
    except Exception as e:
        print(f"Fatal: {e}", file=sys.stderr)
        sys.exit(1)

    errors_path = step_dir / "errors.json"
    kept = [] if args.public_body is None else errors_outside_bodies(errors_path, {args.public_body})
    if errors_path.exists():
        errors_path.unlink()
    append_errors(step_dir, kept + errors)
    write_json(output_path, {
        "metadata": {"step": STEP_NAME, "completed_at": datetime.now(timezone.utc).isoformat()},
        "roles": roles,
        "sections": sections_of(roles),
        "unresolved": errors,
    })
    write_status(step_dir, len(roles))
    print(f"{len(roles)} roles parsed, {len(errors)} for review")


if __name__ == "__main__":
    main()
