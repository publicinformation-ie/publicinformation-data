import json
import subprocess

import pytest

from steps.keep_published_motions.process import (
    keep_published, load_published, similar,
)


def motion(n, url="https://x.ie/a.pdf", text="That the council repair the road at Main Street",
           meeting="kerry/2024-07-08", **kw):
    return {
        "motion_id": f"{meeting}/m{n:03d}", "public_body_id": 1449,
        "public_body_slug": "kerry", "public_body_name": "Kerry County Council",
        "municipal_district": None, "committee": None,
        "meeting_date": meeting.rsplit("/", 1)[1], "meeting_type": "council",
        "source_file_url": url, "motion_text": text, "proposer": "A B",
        "seconder": None, "status": "carried", **kw,
    }


def keep(published, canonical, texts=None, duplicates=(), held=({}, {})):
    return keep_published(published, canonical, texts or {}, list(duplicates), held)


def test_reworded_extraction_does_not_change_a_published_file():
    published = [motion(1), motion(2, text="That a footpath be built at the school")]
    reworded = [motion(1, text="Repair Main Street road", status="deferred")]
    records, errors, meta = keep(published, reworded)
    assert records == published
    assert errors == []
    assert meta["published_files_with_different_pipeline_output"] == ["https://x.ie/a.pdf"]


def test_published_motion_stays_when_the_pipeline_no_longer_has_its_file():
    published = [motion(1)]
    assert keep(published, [])[0] == published


def test_new_file_is_added_and_numbered_after_the_published_motions():
    published = [motion(1), motion(4, text="That a footpath be built at the school")]
    new = motion(1, url="https://x.ie/b.pdf", text="That the library open on Sundays")
    records, _, meta = keep(published, [new])
    assert [r["motion_id"] for r in records] == [
        "kerry/2024-07-08/m001", "kerry/2024-07-08/m004", "kerry/2024-07-08/m005"]
    assert records[-1]["motion_text"] == new["motion_text"]
    assert meta["added"] == 1


def test_new_meeting_keeps_its_own_numbers():
    new = [motion(1, url="https://x.ie/b.pdf", meeting="kerry/2026-11-16")]
    assert keep([motion(1)], new)[0][1:] == new


def test_result_is_stable_once_the_new_motions_are_published():
    canonical = [motion(1), motion(1, url="https://x.ie/b.pdf", text="That the library open on Sundays")]
    first = keep([motion(1)], canonical)[0]
    assert keep(first, canonical)[0] == first


def test_new_upload_of_a_published_document_is_left_out():
    dup = {"context": {"file_url": "https://x.ie/a.pdf", "kept_file_url": "https://x.ie/a_0.pdf"}}
    new = motion(1, url="https://x.ie/a_0.pdf", text="Entirely different words here now")
    records, _, meta = keep([motion(1)], [new], duplicates=[dup])
    assert records == [motion(1)]
    assert meta["left_out"] == {"CopyOfPublishedDocument": 1}


def test_repeat_in_another_copy_of_the_minutes_is_logged_not_published():
    new = motion(1, url="https://x.ie/signed.pdf",
                 text="That the council repair the road at Main Street.")
    records, errors, _ = keep([motion(1)], [new])
    assert records == [motion(1)]
    assert [e["error_type"] for e in errors] == ["RepeatedMotion"]
    assert errors[0]["context"]["file_url"] == "https://x.ie/signed.pdf"


@pytest.mark.parametrize("field", ["motion_text", "proposer", "seconder"])
def test_garbled_text_is_logged_not_published(field):
    new = motion(1, url="https://x.ie/b.pdf", meeting="kerry/2026-11-16", **{field: "Oâ€™Shea"})
    records, errors, _ = keep([], [new])
    assert records == []
    assert [e["error_type"] for e in errors] == ["GarbledText"]


def test_committee_motion_must_be_found_in_the_minutes():
    kw = dict(url="https://x.ie/c.pdf", meeting="kerry/housing/2026-11-16", meeting_type="committee")
    found = motion(1, text="That the housing report be adopted today", **kw)
    absent = motion(2, text="Committee members agreed something else entirely", **kw)
    short = motion(3, text="Housing report", **kw)
    texts = {"https://x.ie/c.pdf": "It was agreed that the housing report be adopted today. Housing report"}
    records, errors, _ = keep([], [found, absent, short], texts=texts)
    assert records == [found]
    assert [e["error_type"] for e in errors] == ["CommitteeMotionNotConfirmed"] * 2


def test_held_back_file_is_not_added_and_cannot_block_the_real_minutes():
    transcript = motion(1, url="https://x.ie/transcript.pdf")
    minutes = motion(2, url="https://x.ie/minutes.pdf")
    held = ({}, {"https://x.ie/transcript.pdf": {}})
    records, _, meta = keep([], [transcript, minutes], held=held)
    assert records == [minutes]
    assert meta["left_out"] == {"HeldBack": 1}


def test_similar_needs_more_than_seventy_percent_overlap():
    assert similar({"a", "b", "c", "d"}, {"a", "b", "c", "d"})
    assert not similar({"a", "b", "c", "d"}, {"a", "b", "x", "y"})


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.org",
                    "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "public/motions").mkdir(parents=True)
    (tmp_path / "public/latest/motions").mkdir(parents=True)
    write_release(tmp_path, [motion(1)])
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "release")
    return tmp_path


def write_release(repo, motions, total=None):
    (repo / "public/motions/kerry.json").write_text(json.dumps({"motions": motions}))
    (repo / "public/motions/index.json").write_text(json.dumps({"authorities": ["kerry"]}))
    (repo / "public/latest/motions/manifest.json").write_text(
        json.dumps({"total_motions": len(motions) if total is None else total}))


def test_published_motions_come_from_the_commit_not_the_working_tree(repo):
    write_release(repo, [motion(1, text="uncommitted pipeline output")])
    assert load_published(repo) == [motion(1)]


def test_incomplete_published_set_is_fatal(repo):
    write_release(repo, [motion(1)], total=2)
    git(repo, "commit", "-qam", "bad")
    with pytest.raises(ValueError, match="manifest"):
        load_published(repo)


def test_lfs_pointer_is_fatal(repo):
    (repo / "public/motions/kerry.json").write_text("version https://git-lfs.github.com/spec/v1\n")
    git(repo, "commit", "-qam", "pointer")
    with pytest.raises(ValueError, match="git lfs pull"):
        load_published(repo)
