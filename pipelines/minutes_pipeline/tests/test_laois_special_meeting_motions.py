"""GAP-17: Laois motions of 25 May and 9 June 2026 with identical wording.

Each was a decision on a different public submission, so each published motion
gives the submission number, and the name only of a public body or organisation."""
import csv
from collections import Counter
from pathlib import Path

from steps.keep_published_motions.process import keep_published

CSV = Path(__file__).parents[3] / "public/latest/motions/bodies/laois-county-council.csv"


def published():
    with CSV.open(encoding="utf-8", newline="") as f:
        return [{**row, "public_body_id": int(row["public_body_id"])}
                for row in csv.DictReader(f)]


def meeting(rows, date):
    return {r["motion_id"].rsplit("/", 1)[1]: r for r in rows
            if r["motion_id"].startswith(f"laois/{date}/")}


def test_every_decision_of_the_two_meetings_is_published():
    rows = published()
    for date, count in (("2026-05-25", 45), ("2026-06-09", 50)):
        found = meeting(rows, date)
        assert sorted(found) == [f"m{n:03d}" for n in range(1, count + 1)]
        assert not [t for t, n in Counter(r["motion_text"] for r in found.values()).items()
                    if n > 1]


def test_motions_name_the_submission_they_decided():
    rows = published()
    may, june = meeting(rows, "2026-05-25"), meeting(rows, "2026-06-09")
    unchanged = "No changes to the Variation as presented"
    for row, text, proposer, seconder in (
        (may["m004"], f"LS-C150-9 OPR: {unchanged}", "Paschal McEvoy", "Elva Kelly"),
        (may["m024"], f"LS-C150-6 NTA: {unchanged}", "Elva Kelly", "Paschal McEvoy"),
        (may["m038"], "LS-C152-3 OPO: Minor Change recommended to Section 2.2.2 of SFRA",
         "Elva Kelly", "Paddy Buggy"),
        (june["m015"], "LS-C154-13 McGill Planning Ltd obo Solus Developments Ltd: "
         f"{unchanged}", "Paschal McEvoy", "Ollie Clooney"),
        # A private individual is not named: the submission number only.
        (june["m034"], f"LS-C154-12: {unchanged}", "Paddy Buggy", "John King"),
        (june["m050"], f"LS-C154-73: {unchanged}", "Paddy Buggy", "Barry Walsh"),
    ):
        assert (row["motion_text"], row["proposer"], row["seconder"]) == (text, proposer, seconder)


def test_every_june_submission_motion_gives_its_submission():
    june = meeting(published(), "2026-06-09")
    del june["m029"]  # the motion to adopt the variation
    assert all(r["motion_text"].startswith("LS-C154-") for r in june.values())


def test_every_may_submission_motion_gives_its_submission():
    may = meeting(published(), "2026-05-25")
    submissions = [may[f"m{n:03d}"] for n in (4, 5, 6, 7, 9, *range(24, 46))]
    assert len(submissions) == 27
    assert all(r["motion_text"].startswith(("LS-C150-", "LS-C152-")) for r in submissions)


def test_keep_published_motions_keeps_them_when_the_old_wording_comes_back():
    rows = published()
    # The pipeline still extracts the unheaded wording from the same files.
    canonical = [
        {**meeting(rows, date)[number], "motion_text": text}
        for date, number, text in (
            ("2026-05-25", "m004", "No changes to the Variation as presented"),
            ("2026-06-09", "m028", "This was agreed on the proposition of Councillor Paddy "
                                   "Buggy and seconded by Councillor Barry Walsh."),
        )
    ]
    records, errors, meta = keep_published(rows, canonical, {}, [], ({}, {}))
    assert records == rows
    assert (meta["added"], errors) == (0, [])
