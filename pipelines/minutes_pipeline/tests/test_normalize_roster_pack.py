import json
from datetime import datetime, timedelta, timezone

from steps.normalize_person_names import process
from steps.normalize_person_names.generate_persons import build_entries
from steps.normalize_person_names.roster_suggest import build_suggestions

CAVEAT = ("Councillor names come from contactyourtd.ie, an independent, "
          "manually maintained aggregator that is not an official source. "
          "Its list may lag resignations and co-options. Treat each "
          "suggestion as a lead to confirm, not as proof.")


def roster_rec(first, last, slug="x", lea="Area", fetched_at=None):
    fetched_at = fetched_at or datetime.now(timezone.utc).isoformat()
    return {
        "councillor_id": f"{slug}/{first.lower()}-{last.lower()}",
        "name": f"{first} {last}", "first_name": first, "last_name": last,
        "authority_slug": slug, "public_body_id": 1, "lea_name": lea,
        "provenance": {
            "source": "contactyourtd.ie", "official": False,
            "source_url": "https://www.contactyourtd.ie/councillors/district/lea/area",
            "council_last_update": "2026-09-03",
            "fetched_at": fetched_at, "caveat": CAVEAT,
        },
    }


def motion(slug="x", body_id=1, date="2025-03-01", proposer="Clifford Kelly",
           seconder=None):
    return {"motion_id": f"{slug}/{date}/m001", "public_body_slug": slug,
            "public_body_id": body_id, "meeting_date": date,
            "proposer": proposer, "seconder": seconder}


def reg_entry(key, display, slug="x", **extra):
    return {"public_body_slug": slug, "key": key, "display": display,
            "merged_from": [], "count": 1, **extra}


def _setup(tmp_path, monkeypatch, records, registry, roster, roster_raw=None):
    step_dir = (tmp_path / "repo" / "pipelines" / "minutes_pipeline" /
                "steps" / "normalize_person_names")
    step_dir.mkdir(parents=True)
    (step_dir / "persons.json").write_text(
        json.dumps(registry, indent=1), encoding="utf-8")
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps({"results": records}), encoding="utf-8")
    output_path = tmp_path / "output.json"
    roster_path = tmp_path / "roster.json"
    if roster_raw is not None:
        roster_path.write_text(roster_raw, encoding="utf-8")
    elif roster is not None:
        roster_path.write_text(json.dumps({"results": roster}), encoding="utf-8")
    monkeypatch.setattr(process, "ROSTER_RELATIVE", roster_path)
    return step_dir, input_path, output_path


def test_run_writes_pack_and_metadata(tmp_path, monkeypatch):
    records = [motion()]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records,
        build_entries(records), [roster_rec("Clifford", "Kelly")])
    process.run(str(input_path), str(output_path), step_dir)

    out = json.loads(output_path.read_text(encoding="utf-8"))
    assert out["metadata"]["scope"] == "all"
    assert out["metadata"]["roster"]["pack_written"] is True
    assert out["metadata"]["roster"]["scope"] == "all"
    assert out["metadata"]["roster"]["links"] == 1
    assert "proposer_councillor_id" in out["results"][0]
    assert json.loads((step_dir / "errors.json").read_text()) == []

    pack = json.loads((step_dir / "roster-review.json").read_text(encoding="utf-8"))
    assert pack["approve_links"] is False
    assert pack["suggestions"] and all(
        s["approved"] is False for s in pack["suggestions"])
    assert (step_dir / "roster-review.md").exists()
    md = (step_dir / "roster-review.md").read_text(encoding="utf-8")
    assert md.startswith(CAVEAT)


def test_run_missing_roster_warns_and_still_writes_output(tmp_path, monkeypatch):
    records = [motion(proposer="Cllr. Clifford Kelly")]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records,
        [reg_entry("clifford kelly", "Clifford Kelly")], None)
    process.run(str(input_path), str(output_path), step_dir)

    out = json.loads(output_path.read_text(encoding="utf-8"))
    assert out["results"][0]["proposer"] == "Clifford Kelly"
    assert out["metadata"]["roster"]["pack_written"] is False
    assert not (step_dir / "roster-review.json").exists()
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["RosterMissing"]


def test_run_stale_roster_warns_but_writes_pack(tmp_path, monkeypatch):
    fetched = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    records = [motion()]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records,
        build_entries(records),
        [roster_rec("Clifford", "Kelly", fetched_at=fetched)])
    process.run(str(input_path), str(output_path), step_dir)

    out = json.loads(output_path.read_text(encoding="utf-8"))
    assert out["metadata"]["roster"]["roster_stale"] is True
    assert (step_dir / "roster-review.json").exists()
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["StaleRoster"]


def test_regeneration_preserves_approvals_but_resets_approve_links(
        tmp_path, monkeypatch):
    records = [motion()]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records,
        build_entries(records), [roster_rec("Clifford", "Kelly")])
    process.run(str(input_path), str(output_path), step_dir)

    pack_path = step_dir / "roster-review.json"
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    pack["suggestions"][0]["approved"] = True
    pack["approve_links"] = True
    pack_path.write_text(json.dumps(pack), encoding="utf-8")

    process.run(str(input_path), str(output_path), step_dir)
    new_pack = json.loads(pack_path.read_text(encoding="utf-8"))
    assert new_pack["suggestions"][0]["approved"] is True
    assert new_pack["approve_links"] is False


def test_scoped_run_preserves_existing_pack(tmp_path, monkeypatch):
    records = [motion()]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records,
        build_entries(records), [roster_rec("Clifford", "Kelly")])
    pack_path = step_dir / "roster-review.json"
    pack_path.write_text("sentinel", encoding="utf-8")

    process.run(str(input_path), str(output_path), step_dir, public_body=1)
    out = json.loads(output_path.read_text(encoding="utf-8"))
    assert pack_path.read_text(encoding="utf-8") == "sentinel"
    assert out["metadata"]["scope"] == "scoped"
    assert out["metadata"]["roster"] == {"pack_written": False, "scope": "scoped"}
    assert json.loads((step_dir / "errors.json").read_text()) == []


def test_run_reports_stale_link_and_still_emits_it(tmp_path, monkeypatch):
    records = [motion()]
    registry = [reg_entry("clifford kelly", "Clifford Kelly",
                          councillor_id="x/clifford-kelley")]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records, registry,
        [roster_rec("Clifford", "Kelly")])
    process.run(str(input_path), str(output_path), step_dir)

    out = json.loads(output_path.read_text(encoding="utf-8"))
    assert out["results"][0]["proposer_councillor_id"] == "x/clifford-kelley"
    assert out["metadata"]["roster"]["stale_links"] == 1
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["StaleCouncillorLink"]
    assert errors[0]["context"] == {
        "public_body_slug": "x", "councillor_ids": ["x/clifford-kelley"]}
    pack = json.loads((step_dir / "roster-review.json").read_text(encoding="utf-8"))
    assert pack["stale_links"] == [{
        "public_body_slug": "x", "key": "clifford kelly",
        "councillor_id": "x/clifford-kelley"}]


def test_run_malformed_roster_is_fail_soft(tmp_path, monkeypatch):
    records = [motion(proposer="Cllr. Clifford Kelly")]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records,
        [reg_entry("clifford kelly", "Clifford Kelly")], None,
        roster_raw="{not json")
    process.run(str(input_path), str(output_path), step_dir)

    out = json.loads(output_path.read_text(encoding="utf-8"))
    assert out["results"][0]["proposer"] == "Clifford Kelly"
    assert out["metadata"]["roster"]["pack_written"] is False
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["RosterSuggestFailed"]


def test_run_unreadable_existing_pack_is_preserved_and_warned(tmp_path, monkeypatch):
    records = [motion()]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records,
        build_entries(records), [roster_rec("Clifford", "Kelly")])
    pack_path = step_dir / "roster-review.json"
    pack_path.write_text("{broken json", encoding="utf-8")
    process.run(str(input_path), str(output_path), step_dir)

    assert pack_path.read_text(encoding="utf-8") == "{broken json"
    assert json.loads(output_path.read_text(encoding="utf-8"))["metadata"]["roster"]["pack_written"] is False
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["RosterSuggestFailed"]


def test_run_missing_roster_fetched_at_is_stale_warn(tmp_path, monkeypatch):
    rec = roster_rec("Clifford", "Kelly")
    rec["provenance"].pop("fetched_at")
    records = [motion()]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records, build_entries(records), [rec])
    process.run(str(input_path), str(output_path), step_dir)

    out = json.loads(output_path.read_text(encoding="utf-8"))
    assert out["metadata"]["roster"]["roster_stale"] is True
    assert (step_dir / "roster-review.json").exists()
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["StaleRoster"]


def test_run_unparseable_roster_fetched_at_is_stale_warn(tmp_path, monkeypatch):
    rec = roster_rec("Clifford", "Kelly", fetched_at="not-a-date")
    records = [motion()]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records, build_entries(records), [rec])
    process.run(str(input_path), str(output_path), step_dir)

    out = json.loads(output_path.read_text(encoding="utf-8"))
    assert out["metadata"]["roster"]["roster_stale"] is True
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["StaleRoster"]


def test_run_roster_dict_without_results_is_fail_soft(tmp_path, monkeypatch):
    records = [motion()]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records, build_entries(records), None,
        roster_raw=json.dumps({"unexpected": []}))
    process.run(str(input_path), str(output_path), step_dir)

    out = json.loads(output_path.read_text(encoding="utf-8"))
    assert out["metadata"]["roster"]["pack_written"] is False
    errors = json.loads((step_dir / "errors.json").read_text())
    assert [e["error_type"] for e in errors] == ["RosterSuggestFailed"]


def test_regeneration_approval_identity_includes_display_and_roster_id(
        tmp_path, monkeypatch):
    records = [motion(proposer="Horgan")]
    roster = [roster_rec("Peter", "Horgan")]
    step_dir, input_path, output_path = _setup(
        tmp_path, monkeypatch, records, build_entries(records), roster)
    roster_path = tmp_path / "roster.json"
    pack_path = step_dir / "roster-review.json"

    process.run(str(input_path), str(output_path), step_dir)
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    assert [(s["kind"], s["display"]) for s in pack["suggestions"]] == [
        ("display_change", "Peter Horgan")]
    pack["suggestions"][0]["approved"] = True
    pack_path.write_text(json.dumps(pack), encoding="utf-8")

    # Same keys and councillor_id, changed display: approval must not carry.
    changed_display = {**roster[0], "name": "Peter A. Horgan"}
    roster_path.write_text(
        json.dumps({"results": [changed_display]}), encoding="utf-8")
    process.run(str(input_path), str(output_path), step_dir)
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    assert pack["suggestions"][0]["display"] == "Peter A. Horgan"
    assert pack["suggestions"][0]["approved"] is False
    pack["suggestions"][0]["approved"] = True
    pack_path.write_text(json.dumps(pack), encoding="utf-8")

    # Same keys and display, changed councillor_id: approval must not carry.
    changed_id = {**changed_display,
                  "councillor_id": "x/peter-horgan-2"}
    roster_path.write_text(
        json.dumps({"results": [changed_id]}), encoding="utf-8")
    process.run(str(input_path), str(output_path), step_dir)
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    assert pack["suggestions"][0]["roster"]["councillor_id"] == "x/peter-horgan-2"
    assert pack["suggestions"][0]["approved"] is False


def test_build_review_shape_and_parity_with_hand_review():
    records = [
        motion(proposer="C. Kelly"),
        motion(proposer="Clifford Kelly"),
        motion(proposer="Cathal Kelly"),
    ]
    review = process.build_review(records)
    assert set(review) == {"initial_full", "surname_only", "surname_spelling"}
    assert isinstance(review["initial_full"]["candidates"], list)
    assert isinstance(review["initial_full"]["ambiguous"], list)
    assert isinstance(review["surname_only"]["candidates"], list)
    assert isinstance(review["surname_only"]["ambiguous"], list)
    assert isinstance(review["surname_spelling"], list)
    assert [a["initial_key"] for a in review["initial_full"]["ambiguous"]] == [
        "c kelly"]
    assert review["surname_only"]["ambiguous"] == []
    assert review["surname_spelling"] == []

    roster = [roster_rec("Clifford", "Kelly")]
    registry = [reg_entry("c kelly", "C. Kelly"),
                reg_entry("clifford kelly", "Clifford Kelly"),
                reg_entry("cathal kelly", "Cathal Kelly")]
    built = build_suggestions(roster, records, registry, review)
    hand = build_suggestions(roster, records, registry, {
        "initial_full": {"candidates": [], "ambiguous": [
            {"public_body_slug": "x", "initial_key": "c kelly"}]},
        "surname_only": {"candidates": [], "ambiguous": []},
        "surname_spelling": [],
    })
    assert built["suggestions"] == hand["suggestions"]
    assert built["unsettled"] == hand["unsettled"]
