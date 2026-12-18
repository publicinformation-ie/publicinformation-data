from pathlib import Path

import pytest

from plan_crosswalks import InvalidPlanCrosswalks, load_plan_crosswalks

DOCS = [
    {"doc_slug": "climate-action-plan-2025", "policy_id": "climate-action-plan",
     "role": "plan", "policy_role": "primary"},
    {"doc_slug": "climate-action-plan-2026-2027", "policy_id": "climate-action-plan",
     "role": "plan", "policy_role": "primary"},
    {"doc_slug": "other-policy-2026", "policy_id": "other-policy",
     "role": "plan", "policy_role": "primary"},
    {"doc_slug": "climate-action-plan-2024", "policy_id": "climate-action-plan",
     "role": "plan", "policy_role": "primary"},
]
FROM_SLUGS = ["front-matter", "chapter-5-electricity", "chapter-9-agriculture", "chapter-10-marine"]
TO_SLUGS = ["front-matter", "chapter-1-introduction", "chapter-5-electricity",
            "chapter-9-agriculture-and-the-marine"]


def write(tmp_path, body, name="plan_crosswalks.yml"):
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def slugs(**overrides):
    out = {
        "climate-action-plan-2025": set(FROM_SLUGS),
        "climate-action-plan-2026-2027": set(TO_SLUGS),
        "climate-action-plan-2024": {"front-matter", "chapter-5-electricity"},
        "other-policy-2026": {"front-matter"},
    }
    out.update(overrides)
    return out


def valid_body(reviewed="2026-12-18"):
    return f"""\
crosswalks:
  - from_doc: climate-action-plan-2025
    to_doc: climate-action-plan-2026-2027
    reviewed_on: "{reviewed}"
    mappings:
      - from_chapter_slug: front-matter
        to_chapter_slug: front-matter
        chapter_key: front-matter
        relation: carried
        note: ""
      - from_chapter_slug: chapter-5-electricity
        to_chapter_slug: chapter-5-electricity
        chapter_key: electricity
        relation: carried
        note: ""
      - from_chapter_slug: chapter-9-agriculture
        to_chapter_slug: chapter-9-agriculture-and-the-marine
        chapter_key: agriculture-and-marine
        relation: merged
        note: with marine
      - from_chapter_slug: chapter-10-marine
        to_chapter_slug: chapter-9-agriculture-and-the-marine
        chapter_key: agriculture-and-marine
        relation: merged
        note: with agriculture
      - from_chapter_slug: null
        to_chapter_slug: chapter-1-introduction
        chapter_key: introduction
        relation: new
        note: ""
"""


def load(tmp_path, body, chapter_slugs=None):
    return load_plan_crosswalks(write(tmp_path, body), documents=DOCS,
                                chapter_slugs_by_doc=chapter_slugs or slugs())


def test_load_plan_crosswalks_accepts_a_valid_file(tmp_path):
    parsed = load(tmp_path, valid_body())
    assert len(parsed["crosswalks"]) == 1
    entry = parsed["crosswalks"][0]
    assert entry["from_doc"] == "climate-action-plan-2025"
    assert entry["to_doc"] == "climate-action-plan-2026-2027"
    assert entry["reviewed_on"] == "2026-12-18"
    assert [m["relation"] for m in entry["mappings"]] == [
        "carried", "carried", "merged", "merged", "new"]
    assert entry["mappings"][2]["note"] == "with marine"


def test_reversed_pair_is_fatal(tmp_path):
    body = valid_body().replace(
        "from_doc: climate-action-plan-2025\n    to_doc: climate-action-plan-2026-2027",
        "from_doc: climate-action-plan-2026-2027\n    to_doc: climate-action-plan-2025")
    with pytest.raises(InvalidPlanCrosswalks, match="not later"):
        load(tmp_path, body)


def test_cross_policy_pair_is_fatal(tmp_path):
    body = valid_body().replace("to_doc: climate-action-plan-2026-2027",
                                "to_doc: other-policy-2026")
    with pytest.raises(InvalidPlanCrosswalks, match="across policies"):
        load(tmp_path, body)


def test_unknown_slug_is_fatal(tmp_path):
    body = valid_body().replace("from_chapter_slug: chapter-5-electricity",
                                "from_chapter_slug: chapter-99-foo", 1)
    with pytest.raises(InvalidPlanCrosswalks, match="chapter-99-foo"):
        load(tmp_path, body)


def test_unmapped_chapter_is_fatal(tmp_path):
    body = valid_body()
    # Drop the marine mapping: chapter-10-marine is then unmapped.
    body = body.replace(
        "      - from_chapter_slug: chapter-10-marine\n"
        "        to_chapter_slug: chapter-9-agriculture-and-the-marine\n"
        "        chapter_key: agriculture-and-marine\n"
        "        relation: merged\n"
        "        note: with agriculture\n", "")
    with pytest.raises(InvalidPlanCrosswalks, match="chapter-10-marine"):
        load(tmp_path, body)


def test_carried_on_a_many_to_one_map_is_fatal(tmp_path):
    body = valid_body().replace(
        "        chapter_key: agriculture-and-marine\n        relation: merged\n        note: with marine",
        "        chapter_key: agriculture-and-marine\n        relation: carried\n        note: with marine")
    with pytest.raises(InvalidPlanCrosswalks, match="merged"):
        load(tmp_path, body)


def test_dropped_with_a_target_is_fatal(tmp_path):
    body = valid_body().replace("relation: carried", "relation: dropped", 1)
    body = body.replace("        note: \"\"\n      - from_chapter_slug: chapter-5",
                        "        reason: subsumed\n        note: \"\"\n      - from_chapter_slug: chapter-5", 1)
    with pytest.raises(InvalidPlanCrosswalks, match="dropped"):
        load(tmp_path, body)


def test_dropped_without_a_reason_is_fatal(tmp_path):
    body = """\
crosswalks:
  - from_doc: climate-action-plan-2025
    to_doc: climate-action-plan-2026-2027
    reviewed_on: "2026-12-18"
    mappings:
      - {from_chapter_slug: front-matter, to_chapter_slug: front-matter, chapter_key: front-matter, relation: carried}
      - {from_chapter_slug: chapter-5-electricity, to_chapter_slug: chapter-5-electricity, chapter_key: electricity, relation: carried}
      - {from_chapter_slug: chapter-9-agriculture, to_chapter_slug: chapter-9-agriculture-and-the-marine, chapter_key: agriculture-and-marine, relation: merged}
      - {from_chapter_slug: chapter-10-marine, to_chapter_slug: chapter-9-agriculture-and-the-marine, chapter_key: agriculture-and-marine, relation: merged}
      - {from_chapter_slug: null, to_chapter_slug: chapter-1-introduction, chapter_key: introduction, relation: new}
"""
    body = body.replace("from_chapter_slug: chapter-9-agriculture, to_chapter_slug: chapter-9-agriculture-and-the-marine, chapter_key: agriculture-and-marine, relation: merged",
                        "from_chapter_slug: chapter-9-agriculture, to_chapter_slug: null, chapter_key: agriculture-and-marine, relation: dropped")
    with pytest.raises(InvalidPlanCrosswalks, match="reason"):
        load(tmp_path, body)


def test_reason_outside_the_five_values_is_fatal(tmp_path):
    body = valid_body()
    body = body.replace(
        "      - from_chapter_slug: chapter-10-marine\n"
        "        to_chapter_slug: chapter-9-agriculture-and-the-marine\n"
        "        chapter_key: agriculture-and-marine\n"
        "        relation: merged\n"
        "        note: with agriculture\n",
        "      - from_chapter_slug: chapter-10-marine\n"
        "        to_chapter_slug: null\n"
        "        chapter_key: marine\n"
        "        relation: dropped\n"
        "        reason: dropped-forever\n"
        "        note: x\n")
    with pytest.raises(InvalidPlanCrosswalks, match="dropped-forever"):
        load(tmp_path, body)


def test_new_with_a_source_is_fatal(tmp_path):
    body = valid_body().replace(
        "      - from_chapter_slug: null\n        to_chapter_slug: chapter-1-introduction",
        "      - from_chapter_slug: chapter-5-electricity\n        to_chapter_slug: chapter-1-introduction")
    with pytest.raises(InvalidPlanCrosswalks):
        load(tmp_path, body)


def test_missing_chapter_key_on_a_shared_target_is_fatal(tmp_path):
    body = valid_body().replace(
        "        chapter_key: agriculture-and-marine\n        relation: merged\n        note: with marine",
        "        relation: merged\n        note: with marine")
    with pytest.raises(InvalidPlanCrosswalks, match="chapter_key"):
        load(tmp_path, body)


def test_two_chapter_keys_on_a_shared_target_is_fatal(tmp_path):
    body = valid_body().replace(
        "        chapter_key: agriculture-and-marine\n        relation: merged\n        note: with marine",
        "        chapter_key: agriculture\n        relation: merged\n        note: with marine")
    with pytest.raises(InvalidPlanCrosswalks, match="chapter_key"):
        load(tmp_path, body)


def test_two_crosswalks_to_one_to_doc_is_fatal(tmp_path):
    body = """\
crosswalks:
  - from_doc: climate-action-plan-2025
    to_doc: climate-action-plan-2026-2027
    reviewed_on: "2026-12-18"
    mappings:
      - {from_chapter_slug: front-matter, to_chapter_slug: front-matter, chapter_key: front-matter, relation: carried}
      - {from_chapter_slug: chapter-5-electricity, to_chapter_slug: chapter-5-electricity, chapter_key: electricity, relation: carried}
      - {from_chapter_slug: chapter-9-agriculture, to_chapter_slug: chapter-9-agriculture-and-the-marine, chapter_key: agriculture-and-marine, relation: merged}
      - {from_chapter_slug: chapter-10-marine, to_chapter_slug: chapter-9-agriculture-and-the-marine, chapter_key: agriculture-and-marine, relation: merged}
      - {from_chapter_slug: null, to_chapter_slug: chapter-1-introduction, chapter_key: introduction, relation: new}
  - from_doc: climate-action-plan-2024
    to_doc: climate-action-plan-2026-2027
    reviewed_on: "2026-12-18"
    mappings:
      - {from_chapter_slug: front-matter, to_chapter_slug: front-matter, chapter_key: front-matter, relation: carried}
      - {from_chapter_slug: chapter-5-electricity, to_chapter_slug: chapter-5-electricity, chapter_key: electricity, relation: carried}
      - {from_chapter_slug: null, to_chapter_slug: chapter-9-agriculture-and-the-marine, chapter_key: agriculture-and-marine, relation: new}
      - {from_chapter_slug: null, to_chapter_slug: chapter-1-introduction, chapter_key: introduction, relation: new}
"""
    with pytest.raises(InvalidPlanCrosswalks, match="second crosswalk"):
        load(tmp_path, body)


def test_chapter_key_mapping_to_different_targets_is_fatal(tmp_path):
    body = valid_body().replace(
        "chapter_key: introduction", "chapter_key: electricity")
    with pytest.raises(InvalidPlanCrosswalks, match="different"):
        load(tmp_path, body)
