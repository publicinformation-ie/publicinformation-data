import json
from steps.normalize_person_names.apply_name_merge_decisions import apply_decisions
from steps.normalize_person_names.person_names import build_lookup


def entry(key, display, count=1, cid=None, merged_from=None, reason=None, slug="meath"):
    e = {"public_body_slug": slug, "key": key, "display": display,
         "count": count, "merged_from": merged_from or []}
    if cid:
        e["councillor_id"] = cid
    if reason:
        e["reason"] = reason
    return e


def decision(slug, source, target, value="confirm"):
    return {"decision": value, "public_body_slug": slug,
            "source_key": source, "target_key": target}


def test_confirm_merges_aliases_count_reason_and_preserves_target():
    reg = [
        entry("michael gallagher", "Michael Gallagher", 243,
              "meath/michael-gallagher", reason="roster note"),
        entry("michaeal gallagher", "Michaeal Gallagher", 2,
              merged_from=["michaeal g"]),
    ]
    doc = {"council": "meath", "decisions": {
        "meath:michaeal gallagher->michael gallagher":
            decision("meath", "michaeal gallagher", "michael gallagher")}}
    new, applied, skipped = apply_decisions(reg, doc, review_label="review 2026-12-16")
    assert skipped == [] and applied == ["meath:michaeal gallagher->michael gallagher"]
    assert [e["key"] for e in new] == ["michael gallagher"]
    tgt = new[0]
    assert tgt["merged_from"] == ["michaeal g", "michaeal gallagher"]
    assert tgt["count"] == 245
    assert tgt["councillor_id"] == "meath/michael-gallagher"
    assert tgt["source_method"] == "manual"
    assert "roster note" in tgt["reason"] and "review 2026-12-16" in tgt["reason"]
    assert build_lookup(new)["meath", "michaeal gallagher"] == "Michael Gallagher"


def test_reject_is_ignored():
    reg = [entry("a b", "A B"), entry("c b", "C B")]
    doc = {"council": "meath", "decisions": {
        "meath:a b->c b": decision("meath", "a b", "c b", "reject")}}
    new, applied, skipped = apply_decisions(reg, doc, review_label="r")
    assert applied == [] and skipped == [] and new == reg


def test_conflicting_councillor_id_and_missing_entries_skip():
    reg = [
        entry("target", "Target", 5, "meath/target"),
        entry("other", "Other", 2, "meath/other"),
    ]
    doc = {"council": "meath", "decisions": {
        "1": decision("meath", "other", "target"),
        "2": decision("meath", "missing", "target"),
    }}
    new, applied, skipped = apply_decisions(reg, doc, review_label="r")
    assert applied == [] and len(skipped) == 2 and new == reg


def test_alias_collision_skips():
    reg = [
        entry("target", "Target", 5),
        entry("source", "Source", 2, merged_from=["alias"]),
        entry("alias", "Alias", 1),
    ]
    doc = {"council": "meath", "decisions": {
        "x": decision("meath", "source", "target")}}
    new, applied, skipped = apply_decisions(reg, doc, review_label="r")
    assert applied == [] and skipped and new == reg


def test_cli_fail_closed_does_not_write(tmp_path):
    import steps.normalize_person_names.apply_name_merge_decisions as cli
    reg_path = tmp_path / "persons.json"
    reg_path.write_text(json.dumps([entry("a b", "A B")]), encoding="utf-8")
    dec_path = tmp_path / "decisions.json"
    dec_path.write_text(json.dumps({"council": "meath", "decisions": {
        "x": decision("meath", "missing", "a b")}}), encoding="utf-8")
    before = reg_path.read_text(encoding="utf-8")
    rc = cli.main(["--decisions", str(dec_path), "--registry", str(reg_path),
                   "--review-label", "r"])
    assert rc != 0
    assert reg_path.read_text(encoding="utf-8") == before
