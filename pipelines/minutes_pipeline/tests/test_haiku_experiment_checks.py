import importlib.util
from pathlib import Path

import pytest

_E = Path(__file__).parent.parent / "experiments" / "2026-12-07-haiku-vs-deepseek"
_spec = importlib.util.spec_from_file_location("haiku_checks", _E / "checks.py")
checks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checks)

TEXT = ("It was proposed by Cllr A and seconded by Cllr B that the Council repair "
        "the footpath on Main Street. This was agreed.")
MOTION = {"motion_text": "that the Council repair the footpath on Main Street",
          "seconder": "Cllr B", "status_label": "carried"}
FILLER = " ".join(["word"] * 200)


def _motion(text, status="carried", seconder=None):
    return {"motion_text": text, "seconder": seconder, "status_label": status}


def _one(motion, text):
    return checks.check_motions([motion], text)[0]


def test_supported_motion():
    c = _one(MOTION, TEXT)
    assert c["wording_share"] == 1.0 and c["wording_found"]
    assert c["decision_present"] and c["seconder_evidence"]
    assert not (c["status_mismatch"] or c["not_considered"] or c["vague"]
                or c["duplicate"])


def test_wording_share_counts_five_word_sequences():
    # 6 words, two 5-word sequences, only the first is in the text
    c = _one(_motion("that the Council repair the pavement"), TEXT)
    assert c["wording_share"] == 0.5 and not c["wording_found"]


def test_short_motion_scores_on_the_whole_sequence():
    assert _one(_motion("repair the footpath"), TEXT)["wording_share"] == 1.0
    assert _one(_motion("repair the road"), TEXT)["wording_share"] == 0.0


def test_noted_with_not_carried_is_a_mismatch():
    text = "that the report on river water quality testing be received. It was noted."
    motion = _motion("that the report on river water quality testing be received",
                     "not_carried")
    assert _one(motion, text)["status_mismatch"]
    assert not _one({**motion, "status_label": "not_recorded"}, text)["status_mismatch"]


def test_not_carried_phrase_does_not_count_as_carried():
    text = "that the Council close the main road on Sundays. The motion was not carried."
    motion = _motion("that the Council close the main road on Sundays")
    assert _one(motion, text)["status_mismatch"]
    assert not _one({**motion, "status_label": "not_carried"}, text)["status_mismatch"]


def test_not_considered_marker_after_motion():
    text = "that the Council plant trees along the canal. This motion was not reached."
    assert _one(_motion("that the Council plant trees along the canal"),
                text)["not_considered"]


def test_marker_after_the_next_motion_does_not_count():
    first = _motion("that the Council plant trees along the canal")
    second = _motion("that the Council paint the railings at the bridge")
    text = ("that the Council plant trees along the canal. "
            "that the Council paint the railings at the bridge. Not considered.")
    assert [c["not_considered"]
            for c in checks.check_motions([first, second], text)] == [False, True]


def test_evidence_does_not_reach_past_the_window():
    text = (f"that the Council plant trees along the canal {FILLER} "
            "seconded by Cllr B and agreed")
    c = _one(_motion("that the Council plant trees along the canal"), text)
    assert not (c["seconder_evidence"] or c["decision_present"])


def test_evidence_at_a_repeated_occurrence_counts():
    wording = "that the Council plant trees along the canal"
    text = f"Agenda: {wording} {FILLER} Debate: {wording}. Seconded and agreed."
    c = _one(_motion(wording), text)
    assert c["seconder_evidence"] and c["decision_present"]


def test_motion_absent_from_text_has_no_evidence():
    c = _one(_motion("that the airport be moved to the town square at once"), TEXT)
    assert not (c["wording_found"] or c["decision_present"] or c["seconder_evidence"])


@pytest.mark.parametrize("text,expected", [
    ("This was agreed on the proposal of Cllr. A, seconded by Cllr. B.", True),
    ("The report was unanimously noted.", True),
    ("It was agreed that the Council adopt the budget.", False),
    ("That the Council adopt the budget.", False)])
def test_vague_text(text, expected):
    assert checks.vague(text) is expected


def test_duplicate_marks_the_second_and_later():
    again = {**MOTION, "motion_text": "That the Council repair the footpath on Main Street."}
    assert [c["duplicate"] for c in checks.check_motions([MOTION, again], TEXT)] == [
        False, True]


def test_count_gap_ignores_the_form_line():
    assert checks.count_gap([], "Motions must be Proposed,  seconded\nand considered.") == 0
    assert checks.count_gap([], TEXT) == 1
    assert checks.count_gap([MOTION], TEXT) == 0
    assert checks.count_gap([{**MOTION, "seconder": "  "}], TEXT) == 1


def test_match_is_one_to_one():
    assert checks.match([MOTION], [MOTION, MOTION]) == [(0, 0)]
    assert checks.differences([MOTION], [MOTION, MOTION], TEXT) == ([], ["suspect"])


def test_match_takes_the_closest_pair_first():
    near = {**MOTION, "motion_text": MOTION["motion_text"] + " now"}
    assert checks.match([near, MOTION], [MOTION]) == [(1, 0)]


def test_fragment_of_a_matched_motion_is_a_split():
    fragment = _motion("repair the footpath")
    assert checks.differences([MOTION], [MOTION, fragment], TEXT) == ([], ["split"])


def test_unrelated_extra_motion_is_not_a_split():
    extra = _motion("that the airport be moved to the town square at once")
    assert checks.differences([MOTION], [MOTION, extra], TEXT) == ([], ["suspect"])


def test_differences_label_supported_and_unclear():
    assert checks.differences([MOTION], [], TEXT) == (["supported"], [])
    wrong_status = {**MOTION, "status_label": "deferred"}
    assert checks.differences([], [wrong_status], TEXT) == ([], ["unclear"])


REQUEST = "that repairs to the surface of Chapel Lane be done"


@pytest.mark.parametrize("tail", [
    "and be carried out as a matter of urgency",
    "but these were not carried out",
    "and the balance is carried forward to next year",
    "from the sum carried over from 2016",
    "where works are carried on a regular basis"])
def test_carried_in_ordinary_prose_is_not_a_decision(tail):
    c = _one(_motion(REQUEST), f"Cllr A asked {REQUEST} {tail}.")
    assert not c["decision_present"]


@pytest.mark.parametrize("tail", [
    "The motion was carried on the proposal of Cllr B",
    "Carried on the casting vote of the Cathaoirleach",
    "The amended motion was carried on a show of hands",
    "Carried on a vote of ten to six",
    "Carried by ten votes to six"])
def test_carried_by_a_vote_is_still_a_decision(tail):
    c = _one(_motion(REQUEST), f"Cllr A moved {REQUEST}. {tail}.")
    assert c["decision_present"] and not c["status_mismatch"]


@pytest.mark.parametrize("placeholder", ["null", "None", "N/A", "not recorded", "-"])
def test_placeholder_seconder_does_not_count(placeholder):
    assert checks.count_gap([{**MOTION, "seconder": placeholder}], TEXT) == 1
