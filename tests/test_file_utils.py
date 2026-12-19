from lib.file_utils import retained_errors


def _err(slug, message="old", field="doc_slug"):
    context = {field: slug} if slug is not None else {}
    return {"step": "s", "error_type": "OldError", "error_message": message,
            "context": context}


def test_retained_errors_keeps_only_skipped_documents_still_in_input():
    previous = [
        _err("a", "a1"),
        _err("b", "b1"),
        _err("gone", "gone1"),
        _err(None, "run-level"),
    ]

    kept = retained_errors(previous, {"a", "b", "c"}, {"b"})

    assert kept == [previous[0]]


def test_retained_errors_drops_run_level_records_so_the_run_recomputes_them():
    previous = [_err(None), _err("a")]

    assert retained_errors(previous, {"a"}, set()) == [previous[1]]
    assert retained_errors(previous, {"a"}, {"a"}) == []


def test_retained_errors_drops_records_without_a_document_key():
    previous = [{"error_type": "NoContext"}, "not-a-dict", _err("a")]

    assert retained_errors(previous, {"a"}, set()) == [previous[2]]


def test_retained_errors_supports_another_document_key():
    previous = [_err("doc-1", field="doc_id"), _err("doc-2", field="doc_id")]

    assert retained_errors(previous, {"doc-1", "doc-2"}, {"doc-2"},
                           document_key="doc_id") == [previous[0]]


def test_retained_errors_accepts_any_iterable_input_and_bad_previous_value():
    previous = [_err("a")]
    assert retained_errors(previous, iter(["a"]), set()) == previous
    assert retained_errors(previous, {"a"}, set(), document_key="doc_slug") == previous
    assert retained_errors(None, {"a"}, set()) == []
