from src.lib.error_categories import CATEGORIES, category_for


def test_categories_are_exactly_fault_finding_review():
    assert CATEGORIES == ("fault", "finding", "review")


def test_mapped_types_get_their_reviewed_category():
    assert category_for("DeadlineDivergedAtFirstReport") == "finding"
    assert category_for("OutOfEditionReference") == "finding"
    assert category_for("DueDateDisagreement") == "finding"
    assert category_for("RelationshipCandidate") == "review"
    assert category_for("JoinedRowTextMismatch") == "review"
    assert category_for("ActionTextMismatch") == "review"


def test_unmapped_and_unknown_types_fall_back_to_fault():
    assert category_for("TextInDateColumn") == "fault"
    assert category_for("Other") == "fault"
    assert category_for("SomeFutureType") == "fault"
    assert category_for("") == "fault"
