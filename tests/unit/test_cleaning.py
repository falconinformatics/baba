from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from baba.cleaning import (
    CleaningOperation,
    CleaningPlan,
    available_operations,
    execute_plan,
)
from baba.cleaning.engine import run_operation
from baba.exceptions import ApprovalRequiredError, CleaningError, ColumnNotFoundError
from baba.history.operations import CleaningHistory


def run(df: pd.DataFrame, operation: str, columns: list[str] | None = None, **params):
    op = CleaningOperation(operation=operation, columns=columns or [], params=params, approved=True)
    return run_operation(df, op)


# --- safe operations -----------------------------------------------------


def test_trim_whitespace() -> None:
    df = pd.DataFrame({"a": [" x", "y ", "z", None], "n": [1, 2, 3, 4]})
    out = run(df, "trim_whitespace")
    assert out.data["a"].tolist()[:3] == ["x", "y", "z"]
    assert out.affected_cells == 2 and out.affected_rows == 2
    assert out.modified_columns == ["a"]
    assert df.loc[0, "a"] == " x"  # input untouched


def test_whitespace_to_missing_mixed_object_column() -> None:
    df = pd.DataFrame({"a": pd.Series(["  ", "x", 5, "\t"], dtype=object)})
    out = run(df, "whitespace_to_missing")
    assert out.data["a"].isna().tolist() == [True, False, False, True]
    assert out.data["a"].iloc[2] == 5
    assert out.affected_cells == 2


def test_normalize_unicode_spaces() -> None:
    df = pd.DataFrame({"a": ["a\u200bb", "c d", "plain"]})
    out = run(df, "normalize_unicode_spaces")
    assert out.data["a"].tolist() == ["ab", "c d", "plain"]
    assert out.affected_cells == 2


def test_drop_empty_rows_and_columns() -> None:
    df = pd.DataFrame({"a": [1, np.nan, 3], "b": [np.nan] * 3, "c": ["x", None, "z"]})
    rows = run(df, "drop_empty_rows")
    assert rows.data.index.tolist() == [0, 2] and rows.removed_rows == 1
    partial = pd.DataFrame({"a": [1, np.nan], "c": [None, "z"]})
    assert len(run(partial, "drop_empty_rows").data) == 2  # partly-filled rows are kept
    cols = run(df, "drop_empty_columns")
    assert list(cols.data.columns) == ["a", "c"] and cols.removed_columns == ["b"]


def test_drop_duplicates_keeps_first() -> None:
    df = pd.DataFrame({"a": [1, 1, 2, 1], "b": ["x", "x", "y", "x"]}, index=[10, 11, 12, 13])
    out = run(df, "drop_duplicates")
    assert out.data.index.tolist() == [10, 12]
    assert out.removed_rows == 2 and out.affected_rows == 2
    with pytest.raises(CleaningError):
        run(df, "drop_duplicates", ["a"])


def test_drop_duplicates_unhashable() -> None:
    df = pd.DataFrame({"a": [[1], [1], [2]]})
    assert len(run(df, "drop_duplicates").data) == 2


# --- approval operations -------------------------------------------------


def test_impute_mean_median_mode() -> None:
    df = pd.DataFrame({"n": [1.0, 2.0, np.nan, 9.0], "c": ["a", "a", None, "b"]})
    assert run(df, "impute_mean", ["n"]).data["n"].iloc[2] == pytest.approx(4.0)
    median = run(df, "impute_median", ["n"])
    assert median.data["n"].iloc[2] == 2.0 and median.affected_cells == 1
    assert run(df, "impute_mode", ["c"]).data["c"].iloc[2] == "a"
    with pytest.raises(CleaningError, match="not numeric"):
        run(df, "impute_mean", ["c"])


def test_impute_integer_column_widens() -> None:
    df = pd.DataFrame({"n": pd.array([1, 2, None], dtype="Int64")})
    out = run(df, "impute_mean", ["n"])
    assert out.data["n"].iloc[2] == 1.5
    assert any("float" in w for w in out.warnings)


def test_impute_ignores_infinite() -> None:
    df = pd.DataFrame({"n": [1.0, 3.0, np.inf, np.nan]})
    out = run(df, "impute_mean", ["n"])
    assert out.data["n"].iloc[3] == 2.0
    assert any("infinite" in w for w in out.warnings)


def test_fill_value_type_checks() -> None:
    df = pd.DataFrame(
        {"n": [1.0, np.nan], "c": ["a", None], "d": pd.to_datetime(["2020-01-01", None])}
    )
    assert run(df, "fill_value", ["n"], value=0).data["n"].tolist() == [1.0, 0.0]
    with pytest.raises(CleaningError):
        run(df, "fill_value", ["n"], value="zero")
    assert run(df, "fill_value", ["c"], value="none").data["c"].tolist() == ["a", "none"]
    assert run(df, "fill_value", ["d"], value="2021-05-05").data["d"].iloc[1].year == 2021
    assert run(df, "fill_missing_category", ["c"]).data["c"].iloc[1] == "Missing"
    with pytest.raises(CleaningError):
        run(df, "fill_missing_category", ["n"])
    cat = pd.DataFrame({"k": pd.Categorical(["a", None])})
    assert run(cat, "fill_value", ["k"], value="z").data["k"].iloc[1] == "z"


def test_drop_missing_rows() -> None:
    df = pd.DataFrame({"a": [1, None, 3], "b": [None, 2, 3]})
    out = run(df, "drop_missing_rows", ["a"])
    assert out.data.index.tolist() == [0, 2] and out.removed_rows == 1


def test_standardize_case_and_mapping() -> None:
    df = pd.DataFrame({"c": ["London", "london", "LONDON", None]})
    assert run(df, "standardize_case", ["c"], case="title").data["c"].tolist()[:3] == ["London"] * 3
    mapped = run(df, "map_categories", ["c"], mapping={"london": "London", "LONDON": "London"})
    assert mapped.data["c"].tolist()[:3] == ["London"] * 3 and mapped.affected_cells == 2
    with pytest.raises(CleaningError):
        run(df, "standardize_case", ["c"], case="weird")
    with pytest.raises(CleaningError):
        run(df, "map_categories", ["c"], mapping={})


def test_replace_with_missing_text_and_numeric() -> None:
    df = pd.DataFrame({"c": ["a", " ? ", "unknown"], "n": [1.0, -999.0, np.inf]})
    out = run(df, "replace_with_missing", ["c"], values=["?", "unknown"])
    assert out.data["c"].isna().tolist() == [False, True, True]
    num = run(df, "replace_with_missing", ["n"], values=[-999, "inf"])
    assert num.data["n"].isna().tolist() == [False, True, True]


def test_convert_type_numeric_raise_and_coerce() -> None:
    df = pd.DataFrame({"t": ["1", "2,500", "x"]})
    with pytest.raises(CleaningError, match="could not be converted"):
        run(df, "convert_type", ["t"], target="numeric", thousands_separator=",")
    out = run(df, "convert_type", ["t"], target="numeric", errors="coerce", thousands_separator=",")
    assert out.data["t"].tolist()[:2] == [1.0, 2500.0] and pd.isna(out.data["t"].iloc[2])
    assert any("became missing" in w for w in out.warnings)


def test_convert_type_integer_boolean_string_category() -> None:
    df = pd.DataFrame(
        {
            "i": ["1", "2", None],
            "f": ["1.5", "2", "3"],
            "b": ["Yes", "no", None],
            "m": pd.Series([1, "a", 2.5], dtype=object),
        }
    )
    ints = run(df, "convert_type", ["i"], target="integer")
    assert str(ints.data["i"].dtype) == "Int64"
    with pytest.raises(CleaningError, match="fractional"):
        run(df, "convert_type", ["f"], target="integer")
    bools = run(df, "convert_type", ["b"], target="boolean")
    assert bools.data["b"].tolist()[:2] == [True, False] and pd.isna(bools.data["b"].iloc[2])
    strings = run(df, "convert_type", ["m"], target="string")
    assert strings.data["m"].tolist() == ["1", "a", "2.5"]
    cats = run(df, "convert_type", ["b"], target="category")
    assert isinstance(cats.data["b"].dtype, pd.CategoricalDtype)


def test_parse_dates() -> None:
    df = pd.DataFrame(
        {
            "d": ["2023-01-05", "2023-02-17"],
            "amb": ["01/02/2023", "03/04/2023"],
            "bad": ["2023-01-01", "nope"],
        }
    )
    out = run(df, "parse_dates", ["d"])
    assert pd.api.types.is_datetime64_any_dtype(out.data["d"])
    with pytest.raises(CleaningError, match="ambiguous"):
        run(df, "parse_dates", ["amb"])
    explicit = run(df, "parse_dates", ["amb"], format="%d/%m/%Y")
    assert explicit.data["amb"].iloc[0].month == 2
    with pytest.raises(CleaningError):
        run(df, "parse_dates", ["bad"], format="%Y-%m-%d")
    coerced = run(df, "parse_dates", ["bad"], format="%Y-%m-%d", errors="coerce")
    assert coerced.data["bad"].isna().sum() == 1


def test_treat_outliers_actions() -> None:
    values = [10.0, 11, 12, 13, 14, 15, 16, 17, 18, 19, 100]
    df = pd.DataFrame({"v": values, "other": range(11)})
    clipped = run(df, "treat_outliers", ["v"], method="iqr", action="clip")
    assert clipped.data["v"].max() == pytest.approx(25.0) and clipped.affected_cells == 1
    blank = run(df, "treat_outliers", ["v"], action="set_missing")
    assert blank.data["v"].isna().sum() == 1
    removed = run(df, "treat_outliers", ["v"], action="remove_rows")
    assert len(removed.data) == 10 and removed.removed_rows == 1
    const = run(pd.DataFrame({"v": [1.0] * 12}), "treat_outliers", ["v"])
    assert any("skipped" in w for w in const.warnings)


def test_drop_columns_protects_last_column() -> None:
    df = pd.DataFrame({"a": [1], "b": [2]})
    out = run(df, "drop_columns", ["a"])
    assert list(out.data.columns) == ["b"] and out.removed_columns == ["a"]
    with pytest.raises(CleaningError):
        run(df, "drop_columns", ["a", "b"])
    with pytest.raises(ColumnNotFoundError):
        run(df, "drop_columns", ["zzz"])


def test_drop_duplicates_by_keys() -> None:
    df = pd.DataFrame({"id": [1, 1, 2], "v": ["a", "b", "c"]})
    out = run(df, "drop_duplicates_by_keys", ["id"], keep="last")
    assert out.data["v"].tolist() == ["b", "c"]
    assert out.warnings


# --- plans and the engine --------------------------------------------------


def test_registry_categories() -> None:
    ops = available_operations()
    safe = {n for n, s in ops.items() if s.is_safe}
    assert safe == {
        "trim_whitespace",
        "whitespace_to_missing",
        "normalize_unicode_spaces",
        "drop_empty_rows",
        "drop_empty_columns",
        "drop_duplicates",
    }
    assert {"impute_mean", "treat_outliers", "parse_dates", "drop_columns"} <= set(ops) - safe


def test_plan_approval_defaults_and_serialisation() -> None:
    plan = CleaningPlan()
    safe = plan.add("trim_whitespace")
    risky = plan.add("impute_mean", "x")
    assert safe.approved and not risky.approved
    assert plan.pending_operations == [risky]
    plan.approve(risky.op_id)
    assert risky.approved
    plan.reject(risky.op_id)
    restored = CleaningPlan.from_json(plan.to_json())
    assert [o.operation for o in restored] == ["trim_whitespace", "impute_mean"]
    assert restored.operations[1].approved is False
    assert len(plan.to_frame()) == 2
    with pytest.raises(CleaningError):
        CleaningOperation(operation="not_real")
    with pytest.raises(CleaningError):
        CleaningOperation(operation="impute_mean").validate()
    with pytest.raises(CleaningError):
        CleaningOperation(operation="map_categories", columns=["a"]).validate()


def test_unapproved_operation_refused_directly() -> None:
    op = CleaningOperation(operation="impute_mean", columns=["a"])
    with pytest.raises(ApprovalRequiredError):
        run_operation(pd.DataFrame({"a": [1.0, None]}), op)


def test_execute_plan_skips_unapproved_and_isolates_failures() -> None:
    df = pd.DataFrame({"a": [" x", "y", "y", None], "n": [1.0, np.nan, np.nan, 4.0]})
    plan = CleaningPlan()
    plan.add("trim_whitespace")
    plan.add("impute_mean", ["n"])  # not approved
    plan.add("drop_columns", ["missing_col"], approved=True)  # will fail
    plan.add("drop_duplicates")
    history = CleaningHistory()
    result = execute_plan(df, plan, history)
    assert len(result.skipped) == 1
    assert [r.status for r in result.records] == ["success", "failed", "success"]
    assert "ColumnNotFoundError" in (result.failed[0].error or "")
    assert result.data.index.tolist() == [0, 1, 3]  # row 2 duplicated row 1
    assert result.data["n"].isna().sum() == 1  # imputation did not run
    assert len(history) == 3
    assert all(r.verified for r in result.succeeded)
    stopped = execute_plan(df, plan, stop_on_error=True)
    assert len(stopped.records) == 2
    pd.testing.assert_frame_equal(
        df, pd.DataFrame({"a": [" x", "y", "y", None], "n": [1.0, np.nan, np.nan, 4.0]})
    )


def test_history_log_frame() -> None:
    df = pd.DataFrame({"a": [" SECRETVALUE", "y"]})
    plan = CleaningPlan()
    plan.add("trim_whitespace")
    history = CleaningHistory()
    execute_plan(df, plan, history)
    frame = history.to_frame()
    assert frame.loc[0, "operation"] == "trim_whitespace"
    assert frame.loc[0, "affected_cells"] == 1
    assert frame.loc[0, "status"] == "success"
    assert "SECRETVALUE" not in frame.to_csv()  # no cell contents in the log
