"""Evaluator fixtures, with every expected value computed by hand."""
import pytest

from src.lib import metric_eval as me

ROWS = [
    {"id": "1", "body": "A", "date": "2024-03-01", "status": "carried", "amount": "100", "stream": "x"},
    {"id": "2", "body": "A", "date": "2024-05-01", "status": "not_carried", "amount": "50", "stream": "y"},
    {"id": "3", "body": "B", "date": "2025-01-01", "status": "carried_as_amended", "amount": "25.5", "stream": "x"},
    {"id": "4", "body": "B", "date": "2025-02-01", "status": "not_recorded", "amount": "", "stream": "x"},
    {"id": "5", "body": "B", "date": "2025-03-01", "status": "not_recorded", "amount": "10", "stream": ""},
    {"id": "6", "body": "A", "date": "2025-04-01", "status": "carried", "amount": "5", "stream": "y"},
]
MISSING = {"status": {"not_recorded"}}


def f(**kw):
    return kw


def test_count_counts_non_blank_values():
    assert me.evaluate(f(aggregate="count", field="stream"), ROWS) == 5
    assert me.evaluate(f(aggregate="count", field="id"), ROWS) == 6


def test_count_distinct():
    assert me.evaluate(f(aggregate="count_distinct", field="body"), ROWS) == 2


def test_sum_skips_blank_and_keeps_decimals():
    assert me.evaluate(f(aggregate="sum", field="amount"), ROWS) == 190.5


def test_group_by_field_and_year():
    assert me.evaluate(f(aggregate="count", field="id", group_by=["body"]), ROWS) == {("A",): 3, ("B",): 3}
    assert me.evaluate(f(aggregate="sum", field="amount", group_by=["year(date)"]), ROWS) == {("2024",): 150, ("2025",): 40.5}
    two = me.evaluate(f(aggregate="count", field="id", group_by=["year(date)", "body"]), ROWS)
    assert two[("2025", "B")] == 3 and two[("2024", "A")] == 2


@pytest.mark.parametrize("flt,expected", [
    ({"field": "status", "op": "eq", "value": "carried"}, 2),
    ({"field": "status", "op": "in", "value": ["carried", "carried_as_amended"]}, 3),
    ({"field": "status", "op": "not_in", "value": ["carried", "not_recorded"]}, 2),
    ({"field": "amount", "op": "gte", "value": 50}, 2),
    ({"field": "amount", "op": "lte", "value": 25.5}, 3),
    ({"field": "date", "op": "gte", "value": "2025-01-01"}, 4),
    ({"field": "stream", "op": "blank"}, 1),
    ({"field": "stream", "op": "not_blank"}, 5),
])
def test_filter_operators(flt, expected):
    assert me.evaluate(f(aggregate="count", field="id", filters=[flt]), ROWS) == expected


def ratio(num_filters, den_filters=None, **kw):
    return dict(aggregate="ratio", numerator=f(aggregate="count", field="id", filters=num_filters),
                denominator=f(aggregate="count", field="id", filters=den_filters or []), **kw)


CARRIED = [{"field": "status", "op": "in", "value": ["carried", "carried_as_amended"]}]


def test_ratio_excludes_missingness_from_numerator_and_denominator():
    # 6 rows, 2 not_recorded excluded: 3 carried of 4
    assert me.evaluate(ratio(CARRIED), ROWS, missing=MISSING) == 0.75


def test_ratio_include_missing_keeps_them():
    formula = ratio(CARRIED, include_missing=True, include_missing_reason="measures recording")
    assert me.evaluate(formula, ROWS, missing=MISSING) == 0.5


def test_include_missing_needs_a_reason():
    with pytest.raises(me.FormulaError, match="include_missing_reason"):
        me.evaluate(ratio(CARRIED, include_missing=True), ROWS, missing=MISSING)


def test_ratio_by_group_and_empty_denominator():
    out = me.evaluate(ratio(CARRIED, group_by=["body"]), ROWS, missing=MISSING)
    assert out == {("A",): round(2 / 3, 6), ("B",): 1.0}
    assert me.evaluate(ratio([{"field": "id", "op": "eq", "value": "1"}]), [], missing=MISSING) is None


def test_ratio_of_sums():
    formula = dict(aggregate="ratio", numerator=f(aggregate="sum", field="amount", filters=[{"field": "stream", "op": "eq", "value": "x"}]),
                   denominator=f(aggregate="sum", field="amount"))
    assert me.evaluate(formula, ROWS) == round(125.5 / 190.5, 6)


def test_group_by_override():
    assert me.evaluate(f(aggregate="count", field="id"), ROWS, group_by=["body"]) == {("A",): 3, ("B",): 3}


@pytest.mark.parametrize("bad,msg", [
    (f(aggregate="avg", field="x"), "aggregate"),
    (f(aggregate="count"), "needs a 'field'"),
    (f(aggregate="count", field="id", filters=[{"field": "a", "op": "like", "value": 1}]), "operator"),
    (f(aggregate="count", field="id", filters=[{"field": "a", "op": "in", "value": "x"}]), "needs a list"),
])
def test_invalid_formulas(bad, msg):
    with pytest.raises(me.FormulaError, match=msg):
        me.evaluate(bad, ROWS)


def test_formula_fields():
    formula = ratio(CARRIED, group_by=["year(date)"])
    assert me.formula_fields(formula) == {"id", "status", "date"}
