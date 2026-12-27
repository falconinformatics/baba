"""Every cleaning operation, the plan/approval model, history and validation."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from baba import (
    BABA,
    ApprovalRequiredError,
    CleaningError,
    CleaningOperation,
    CleaningPlan,
    ColumnNotFoundError,
    OperationNotFoundError,
    available_operations,
)
from baba.cleaning.engine import execute_plan
from baba.history.operations import CleaningHistory


def run(df: pd.DataFrame, op: str, columns=None, **params):
    plan = CleaningPlan()
    plan.add(op, columns, approved=True, **params)
    b = BABA(data=df)
    result = b.clean(plan)
    return b, result


def test_registry_counts_match_readme():
    ops = available_operations()
    safe = [n for n, s in ops.items() if s.is_safe]
    approval = [n for n, s in ops.items() if not s.is_safe]
    assert len(safe) == 6 and len(approval) == 14  # README: "6 safe and 14 approval"


# ---------------------------------------------------------------------------
# Safe operations
# ---------------------------------------------------------------------------


def test_trim_whitespace_only_strings_touched():
    df = pd.DataFrame({"a": ["  x ", "y", None, 5], "n": [1.0, 2.0, 3.0, 4.0]})
    b, r = run(df, "trim_whitespace")
    assert b.data["a"].tolist()[:2] == ["x", "y"] and b.data["a"].iloc[3] == 5
    assert r.records[0].affected_cells == 1 and r.records[0].status == "success"
    assert b.data["n"].equals(df["n"])


def test_whitespace_to_missing():
    df = pd.DataFrame({"a": ["", "   ", "\t", "x"]})
    b, r = run(df, "whitespace_to_missing")
    assert b.data["a"].isna().tolist() == [True, True, True, False]
    assert r.records[0].affected_cells == 3


def test_normalize_unicode_spaces_basic():
    df = pd.DataFrame({"a": ["a b", "zero​width", "plain"]})
    b, _ = run(df, "normalize_unicode_spaces")
    assert b.data["a"].tolist() == ["a b", "zerowidth", "plain"]


def test_normalize_unicode_spaces_keeps_meaningful_joiners():
    """ZWNJ/ZWJ are part of correct spelling in Persian, Urdu, Hindi and in emoji sequences."""
    persian = "می‌خواهم"  # "I want" - the ZWNJ is mandatory orthography
    family = "\U0001f468‍\U0001f469‍\U0001f467"  # one family emoji
    df = pd.DataFrame({"a": [persian, family, "ok"]})
    b = BABA(data=df)
    issues = [i.check for i in b.check_quality()]
    b.clean()  # default: safe operations only
    assert b.data["a"].tolist() == [persian, family, "ok"], (
        f"safe default clean altered text; quality flagged {issues}"
    )


def test_drop_empty_rows_and_columns():
    df = pd.DataFrame({"a": [1, np.nan, 3], "b": [np.nan] * 3, "c": ["x", None, "z"]})
    b = BABA(data=df)
    r = b.clean()
    assert b.columns == ["a", "c"] and b.shape == (2, 2)
    v = b.validate()
    assert v.passed, v.checks_frame()


def test_drop_duplicates_after_trimming_removes_more_than_reported():
    """Quality reports 1 exact duplicate; the safe clean trims first and then removes 2."""
    df = pd.DataFrame({"k": ["a", "a", "b ", "b"], "v": [1, 1, 2, 2]})
    b = BABA(data=df)
    dup_issue = [i for i in b.check_quality() if i.check == "duplicate_rows"][0]
    assert dup_issue.affected_count == 1
    r = b.clean()
    removed = sum(rec.removed_rows for rec in r.records)
    assert removed == dup_issue.affected_count, (
        f"plan said {dup_issue.affected_count} duplicate(s); clean removed {removed}"
    )


def test_drop_duplicates_refuses_columns():
    b, r = run(pd.DataFrame({"a": [1, 1]}), "drop_duplicates", ["a"])
    assert r.records[0].status == "failed" and b.shape == (2, 1)


# ---------------------------------------------------------------------------
# Approval operations
# ---------------------------------------------------------------------------


def test_unapproved_operation_never_runs():
    plan = CleaningPlan()
    op = plan.add("impute_mean", ["x"])
    assert op.approved is False
    b = BABA(data=pd.DataFrame({"x": [1.0, np.nan, 3.0]}))
    r = b.clean(plan)
    assert r.skipped == [op] and b.data["x"].isna().sum() == 1
    from baba.cleaning.engine import run_operation

    with pytest.raises(ApprovalRequiredError):
        run_operation(b.data, op)


def test_impute_mean_median_values():
    df = pd.DataFrame({"x": [1.0, 2.0, np.nan, 10.0, np.inf]})
    b, r = run(df, "impute_mean", ["x"])
    assert b.data["x"].iloc[2] == pytest.approx((1 + 2 + 10) / 3)
    assert np.isinf(b.data["x"].iloc[4])
    assert any("infinite" in w for w in r.records[0].warnings)
    b, _ = run(df, "impute_median", ["x"])
    assert b.data["x"].iloc[2] == pytest.approx(2.0)


def test_impute_on_integer_nullable_with_fraction_widens():
    df = pd.DataFrame({"x": pd.array([1, 2, None], dtype="Int64")})
    b, r = run(df, "impute_mean", ["x"])
    assert b.data["x"].iloc[2] == pytest.approx(1.5)
    assert any("fractional" in w for w in r.records[0].warnings)


def test_impute_text_column_fails_and_data_unchanged():
    df = pd.DataFrame({"t": ["a", None]})
    b, r = run(df, "impute_median", ["t"])
    assert r.records[0].status == "failed" and b.data.equals(df)


def test_impute_mode_tie_warns():
    df = pd.DataFrame({"c": ["a", "b", None]})
    b, r = run(df, "impute_mode", ["c"])
    assert b.data["c"].iloc[2] in ("a", "b")
    assert any("tie" in w for w in r.records[0].warnings)


@pytest.mark.parametrize(
    "col, value, expected",
    [
        (pd.Series([1, np.nan]), 0, 0.0),
        (pd.Series(["a", None]), "Z", "Z"),
        (pd.Series(pd.to_datetime(["2024-01-01", None])), "2024-02-02", pd.Timestamp("2024-02-02")),
        (pd.Series(["a", None], dtype="category"), "new", "new"),
    ],
)
def test_fill_value_types(col, value, expected):
    b, r = run(pd.DataFrame({"c": col}), "fill_value", ["c"], value=value)
    assert r.records[0].status == "success"
    assert b.data["c"].iloc[1] == expected


def test_fill_value_bool_into_numeric_column():
    b, r = run(pd.DataFrame({"c": [1.5, np.nan]}), "fill_value", ["c"], value=True)
    # True silently becomes 1 in a numeric column
    assert r.records[0].status == "failed" or b.data["c"].iloc[1] != 1


def test_fill_missing_category_and_drop_missing_rows():
    df = pd.DataFrame({"c": ["a", None, "b"], "n": [1, 2, np.nan]})
    b, _ = run(df, "fill_missing_category", ["c"])
    assert b.data["c"].tolist() == ["a", "Missing", "b"]
    b, r = run(df, "drop_missing_rows", ["n"])
    assert b.shape == (2, 2) and r.records[0].removed_rows == 1
    assert b.validate().passed


def test_convert_type_numeric_with_separators():
    df = pd.DataFrame({"a": ["1,234.5", " 7 ", "x"], "e": ["1.234,5", "2,5", "3"]})
    b, r = run(df, "convert_type", ["a"], target="numeric", thousands_separator=",")
    assert r.records[0].status == "failed" and b.data["a"].equals(df["a"])  # 'x' -> raise
    b, r = run(df, "convert_type", ["a"], target="numeric", thousands_separator=",", errors="coerce")
    assert b.data["a"].tolist()[:2] == [1234.5, 7.0] and np.isnan(b.data["a"].iloc[2])
    b, _ = run(
        df,
        "convert_type",
        ["e"],
        target="numeric",
        decimal_separator=",",
        thousands_separator=".",
    )
    assert b.data["e"].tolist() == [1234.5, 2.5, 3.0]


def test_convert_type_integer_rejects_fraction_and_inf():
    _, r = run(pd.DataFrame({"a": [1.5, 2.0]}), "convert_type", ["a"], target="integer")
    assert r.records[0].status == "failed"
    _, r = run(pd.DataFrame({"a": [np.inf, 2.0]}), "convert_type", ["a"], target="integer")
    assert r.records[0].status == "failed" and "infinite" in r.records[0].error
    b, _ = run(pd.DataFrame({"a": [1.0, np.nan]}), "convert_type", ["a"], target="integer")
    assert str(b.data["a"].dtype) == "Int64"


def test_convert_type_boolean_mapping():
    df = pd.DataFrame({"b": ["Yes", "no", "TRUE", "0", "1", None, "maybe"]})
    _, r = run(df, "convert_type", ["b"], target="boolean")
    assert r.records[0].status == "failed"  # 'maybe' cannot convert, errors='raise'
    b, _ = run(df, "convert_type", ["b"], target="boolean", errors="coerce")
    assert b.data["b"].tolist()[:5] == [True, False, True, False, True]
    assert b.data["b"].isna().sum() == 2


def test_convert_type_string_and_category():
    df = pd.DataFrame({"m": [1, "a", 2.5, None]})
    b, _ = run(df, "convert_type", ["m"], target="string")
    assert b.data["m"].tolist()[:3] == ["1", "a", "2.5"]
    b, _ = run(df, "convert_type", ["m"], target="category")
    assert isinstance(b.data["m"].dtype, pd.CategoricalDtype)


def test_parse_dates_explicit_and_ambiguous():
    df = pd.DataFrame({"d": ["01/02/2024", "13/02/2024", "05/03/2024"]})
    b, _ = run(df, "parse_dates", ["d"], format="%d/%m/%Y")
    assert b.data["d"].tolist() == list(pd.to_datetime(["2024-02-01", "2024-02-13", "2024-03-05"]))
    amb = pd.DataFrame({"d": ["01/02/2024", "03/04/2024", "05/06/2024"]})
    _, r = run(amb, "parse_dates", ["d"])
    assert r.records[0].status == "failed" and "ambiguous" in r.records[0].error


def test_map_categories_and_standardize_case():
    df = pd.DataFrame({"c": ["NY", "ny", "LA", None]})
    b, r = run(df, "map_categories", ["c"], mapping={"NY": "New York", "ny": "New York"})
    assert b.data["c"].tolist()[:3] == ["New York", "New York", "LA"]
    assert r.records[0].verified is True
    b, _ = run(df, "standardize_case", ["c"], case="title")
    assert b.data["c"].tolist()[:3] == ["Ny", "Ny", "La"]
    _, r = run(pd.DataFrame({"n": [1, 2]}), "standardize_case", ["n"])
    assert r.records[0].status == "failed"


def test_replace_with_missing_numeric_and_text():
    df = pd.DataFrame({"n": [-999, 1, 2, np.inf], "t": ["?", " N/A ", "x", "?x"]})
    b, _ = run(df, "replace_with_missing", ["n"], values=[-999, "inf"])
    assert b.data["n"].isna().tolist() == [True, False, False, True]
    b, _ = run(df, "replace_with_missing", ["t"], values=["?", "N/A"])
    assert b.data["t"].isna().tolist() == [True, True, False, False]


def test_drop_columns_refuses_all_and_logs():
    df = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
    _, r = run(df, "drop_columns", ["a", "b"])
    assert r.records[0].status == "failed"
    b, r = run(df, "drop_columns", ["a"])
    assert b.columns == ["b"] and r.records[0].removed_columns == ["a"]
    assert b.validate().passed


def test_drop_duplicates_by_keys_keep_last():
    df = pd.DataFrame({"k": [1, 1, 2], "v": ["first", "last", "x"]})
    b, r = run(df, "drop_duplicates_by_keys", ["k"], keep="last")
    assert b.data["v"].tolist() == ["last", "x"]
    assert r.records[0].warnings


@pytest.mark.parametrize("action", ["clip", "set_missing", "remove_rows"])
def test_treat_outliers_actions(action):
    vals = [*range(1, 11), 100]
    df = pd.DataFrame({"x": vals})
    b, r = run(df, "treat_outliers", ["x"], method="iqr", action=action)
    # IQR bounds for 1..10,100: Q1 3.5, Q3 8.5 -> upper 16.0
    if action == "clip":
        assert b.data["x"].iloc[10] == pytest.approx(16.0)
        assert b.data["x"].iloc[:10].tolist() == list(range(1, 11))
    elif action == "set_missing":
        assert np.isnan(b.data["x"].iloc[10])
    else:
        assert b.shape == (10, 1)
    assert b.validate().passed


# ---------------------------------------------------------------------------
# Plan model
# ---------------------------------------------------------------------------


def test_plan_json_round_trip_and_strict_approval():
    plan = CleaningPlan()
    plan.add("impute_median", ["x"]).approve()
    plan.add("trim_whitespace")
    again = CleaningPlan.from_json(plan.to_json())
    assert [o.operation for o in again] == ["impute_median", "trim_whitespace"]
    assert [o.approved for o in again] == [True, True]
    bad = json.loads(plan.to_json())
    bad["operations"][0]["approved"] = "false"
    with pytest.raises(CleaningError):
        CleaningPlan.from_dict(bad)
    with pytest.raises(CleaningError):
        CleaningPlan.from_json("{not json")
    with pytest.raises(CleaningError):
        CleaningPlan.from_dict({"operations": [{"operation": "rm_rf"}]})


def test_plan_validation_rejects_bad_parameters_and_columns():
    plan = CleaningPlan()
    with pytest.raises(CleaningError):
        plan.add("standardize_case", ["c"], case="sideways")
    with pytest.raises(CleaningError):
        plan.add("impute_mean", ["c"], bogus=1)
    with pytest.raises(CleaningError):
        plan.add("impute_mean", 42)  # type: ignore[arg-type]
    plan.add("impute_mean", ["nope"]).approve()
    b = BABA(data=pd.DataFrame({"c": [1.0, None]}))
    with pytest.raises(ColumnNotFoundError):
        b.clean(plan)
    assert len(b.history) == 0
    with pytest.raises(OperationNotFoundError):
        plan.approve("op-does-not-exist")


def test_clean_rejects_non_plan():
    b = BABA(data=pd.DataFrame({"c": [1]}))
    with pytest.raises(Exception):
        b.clean([{"operation": "trim_whitespace"}])  # type: ignore[arg-type]


def test_stop_on_error_and_failed_op_leaves_data():
    df = pd.DataFrame({"x": [1.0, None], "t": ["a", None]})
    plan = CleaningPlan()
    plan.add("impute_mean", ["t"]).approve()  # fails: text
    plan.add("impute_mean", ["x"]).approve()
    b = BABA(data=df)
    r = b.clean(plan, stop_on_error=True)
    assert [x.status for x in r.records] == ["failed"]
    assert b.data["x"].isna().sum() == 1
    v = b.validate()
    assert v.passed and any(c.name == "no_failed_operations" and not c.passed for c in v.checks)


def test_no_change_is_recorded_as_skipped():
    b, r = run(pd.DataFrame({"a": ["x"]}), "trim_whitespace")
    assert r.records[0].status == "skipped" and r.summary()["no_change"] == 1


def test_execute_plan_does_not_mutate_input():
    df = pd.DataFrame({"a": [" x", None]})
    before = df.copy()
    plan = CleaningPlan([CleaningOperation("trim_whitespace", approved=True)])
    execute_plan(df, plan, CleaningHistory())
    pd.testing.assert_frame_equal(df, before)


def test_history_and_validation_after_full_workflow(tmp_path):
    from conftest_data import messy  # type: ignore[import-not-found]

    b = BABA(data=messy())
    plan = b.suggest_cleaning().approve_all()
    r = b.clean(plan)
    v = b.validate()
    errors = [c for c in v.checks if c.severity == "error" and not c.passed]
    assert not errors, errors
    assert len(b.history) == len(r.records)
    log = b.history.to_frame()
    assert list(log["operation_id"]) == [rec.operation_id for rec in r.records]
    b.reset()
    assert len(b.history) == 0 and b.data.equals(b.original)


def test_validation_detects_unrecorded_change():
    b = BABA(data=pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]}))
    b.clean()
    b._state.working.loc[0, "b"] = "tampered"  # simulate a change outside the engine
    b._invalidate()
    b._state.version += 1
    v = b.validate()
    assert not v.passed
    assert any(c.name == "untouched_columns_unchanged" and not c.passed for c in v.checks)
