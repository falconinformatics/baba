"""Regression tests for defects found in the 0.6.1 release audit."""

from __future__ import annotations

import dataclasses
import warnings

import numpy as np
import pandas as pd
import pytest

from baba import BABA, CleaningPlan
from baba.eda.correlation import correlation_analysis
from baba.eda.outliers import detect_column_outliers
from baba.eda.statistics import arithmetic_overflows, numeric_statistics
from baba.validation.checks import validate_cleaning

HUGE = pd.Series([1e308, 1e308, -1e308, 5.0] * 3, name="huge")


def test_arithmetic_overflow_detection() -> None:
    assert arithmetic_overflows(HUGE.to_numpy())
    assert not arithmetic_overflows(np.array([1.0, 2.0, 3.0]))
    assert not arithmetic_overflows(np.array([]))
    # large but safe values are not flagged
    assert not arithmetic_overflows(np.array([1e150, -1e150, 3e150]))


def test_statistics_on_huge_values_do_not_warn_or_lie() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        stats = numeric_statistics(HUGE)
    assert stats.count == 12
    assert stats.mean is None and stats.std is None and stats.range is None
    assert stats.min == -1e308 and stats.max == 1e308  # order statistics stay exact
    assert any("too large in magnitude" in n for n in stats.notes)


def test_outliers_on_huge_values_are_not_applicable() -> None:
    for method in ("iqr", "zscore"):
        result = detect_column_outliers(HUGE, method)  # type: ignore[arg-type]
        assert not result.applicable
        assert result.lower is None and result.upper is None
        assert "too large" in (result.reason or "")


def test_correlation_excludes_overflowing_columns() -> None:
    df = pd.DataFrame({"huge": HUGE, "a": np.arange(12.0), "b": np.arange(12.0) ** 2})
    result = correlation_analysis(df)
    assert "huge" in result.excluded
    assert list(result.matrix.columns) == ["a", "b"]
    assert not result.matrix.isna().any().any()


def test_charts_on_huge_values_render_a_message() -> None:
    b = BABA(data=pd.DataFrame({"huge": HUGE}))
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        for kind in ("histogram", "boxplot"):
            fig = b.plot(kind, "huge")  # type: ignore[arg-type]
            texts = [t.get_text() for ax in fig.axes for t in ax.texts]
            assert any("too large" in t for t in texts)


def test_report_on_huge_values() -> None:
    b = BABA(data=pd.DataFrame({"huge": HUGE, "x": np.arange(12.0)}))
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        from baba.reporting.html_report import build_report

        html = build_report(b, title="t")
    assert "too large in magnitude" in html


def test_leading_zero_codes_are_not_proposed_for_numeric_conversion() -> None:
    df = pd.DataFrame({"zip": ["01234", "02345", "10001", "04567"] * 5, "v": range(20)})
    b = BABA(data=df)
    issues = b.check_quality().by_check("numeric_as_text")
    assert len(issues) == 1
    assert issues[0].operation is None
    assert "leading zeros" in issues[0].description
    plan = b.suggest_cleaning()
    assert not [op for op in plan if op.operation == "convert_type" and op.columns == ["zip"]]


def test_numeric_text_without_leading_zeros_still_gets_a_conversion_proposal() -> None:
    df = pd.DataFrame({"amount": ["12.5", "3", "40", "7.25"] * 5})
    plan = BABA(data=df).suggest_cleaning()
    ops = [op for op in plan if op.operation == "convert_type"]
    assert ops and ops[0].params["target"] == "numeric" and not ops[0].approved


@pytest.mark.parametrize("operation", ["impute_mean", "impute_median"])
def test_imputing_a_complete_integer_column_changes_nothing(operation: str) -> None:
    df = pd.DataFrame({"n": [1, 2, 4, 7]})
    b = BABA(data=df)
    plan = CleaningPlan()
    plan.add(operation, "n", approved=True)
    result = b.clean(plan)
    record = result.records[0]
    # Nothing needed imputing: the operation ran cleanly but is a no-op, not a success.
    assert record.status == "skipped"
    assert record.affected_cells == 0
    assert b.data["n"].dtype == df["n"].dtype
    assert not record.warnings
    assert b.validate().dtype_changes == []


def test_imputing_integer_column_with_gaps_still_widens_when_needed() -> None:
    df = pd.DataFrame({"n": pd.array([1, 2, None, 4], dtype="Int64")})
    b = BABA(data=df)
    plan = CleaningPlan()
    plan.add("impute_mean", "n", approved=True)
    record = b.clean(plan).records[0]
    assert record.affected_cells == 1
    assert b.data["n"].tolist() == pytest.approx([1, 2, 7 / 3, 4])


def test_validation_accepts_precomputed_types(messy_df: pd.DataFrame) -> None:
    b = BABA(data=messy_df)
    b.clean()
    engine_report = b.validate()
    direct = validate_cleaning(b.original, b.data, b.history.records)
    pd.testing.assert_frame_equal(engine_report.comparison, direct.comparison)
    assert engine_report.dtype_changes == direct.dtype_changes
    assert [c.to_dict() for c in engine_report.checks] == [c.to_dict() for c in direct.checks]


# ---------------------------------------------------------------------------
# Public-release audit (0.6.1)
# ---------------------------------------------------------------------------
def _boom_operation(monkeypatch: pytest.MonkeyPatch, exc: Exception) -> None:
    """Make ``drop_empty_rows`` raise ``exc`` (an error type operations do not expect)."""
    from baba.cleaning.base import OPERATIONS

    spec = OPERATIONS["drop_empty_rows"]

    def boom(df: pd.DataFrame, columns: list[str] | None = None) -> object:
        raise exc

    monkeypatch.setitem(OPERATIONS, "drop_empty_rows", dataclasses.replace(spec, func=boom))


def test_unexpected_operation_error_keeps_history_consistent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    df = pd.DataFrame({"a": ["  x", "y ", None, "z"], "b": [1.0, None, None, 2.0]})
    b = BABA(data=df)
    _boom_operation(monkeypatch, RuntimeError("unexpected"))
    plan = CleaningPlan()
    plan.add("trim_whitespace", ["a"])
    plan.add("drop_empty_rows")
    plan.add("impute_median", ["b"]).approve()
    result = b.clean(plan)
    statuses = [r.status for r in result.records]
    assert statuses == ["success", "failed", "success"]
    assert "RuntimeError: unexpected" in (result.records[1].error or "")
    # the history matches exactly what was applied to the working data
    assert [r.operation for r in b.history.records] == [
        "trim_whitespace",
        "drop_empty_rows",
        "impute_median",
    ]
    assert b.data["a"].tolist()[:2] == ["x", "y"]
    assert b.data["b"].isna().sum() == 0
    assert b.validate().passed


def test_failed_post_condition_check_is_reported_not_raised(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baba.cleaning.base import OPERATIONS

    spec = OPERATIONS["trim_whitespace"]

    def broken_verify(df: pd.DataFrame, columns: list[str], params: dict) -> list[str]:
        raise OverflowError("check failed")

    monkeypatch.setitem(
        OPERATIONS, "trim_whitespace", dataclasses.replace(spec, verify=broken_verify)
    )
    b = BABA(data=pd.DataFrame({"a": ["  x", "y"]}))
    plan = CleaningPlan()
    plan.add("trim_whitespace", ["a"])
    result = b.clean(plan)
    record = result.records[0]
    assert record.status == "success" and record.verified is False
    assert any("Post-condition check could not run" in w for w in record.warnings)
    assert len(b.history) == 1


def test_interrupted_plan_records_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    b = BABA(data=pd.DataFrame({"a": ["  x", None, "y"]}))
    _boom_operation(monkeypatch, KeyboardInterrupt())  # type: ignore[arg-type]
    plan = CleaningPlan()
    plan.add("trim_whitespace", ["a"])
    plan.add("drop_empty_rows")
    with pytest.raises(KeyboardInterrupt):
        b.clean(plan)
    assert len(b.history) == 0  # nothing was applied, so nothing is recorded
    assert b.data["a"].tolist()[0] == "  x"


def test_export_refuses_source_through_a_link(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import os

    from baba.exceptions import ExportError

    source = tmp_path / "data.csv"
    source.write_text("a,b\n1,2\n", encoding="utf-8")
    link = tmp_path / "alias.csv"
    try:
        os.link(source, link)
    except (OSError, NotImplementedError):
        pytest.skip("hard links are not supported here")
    b = BABA(str(source))
    with pytest.raises(ExportError, match="Refusing to overwrite"):
        b.export(link)
    assert source.read_text(encoding="utf-8") == "a,b\n1,2\n"


@pytest.mark.skipif(__import__("os").name != "posix", reason="POSIX permissions")
def test_exported_file_has_normal_permissions(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import os
    import stat

    out = tmp_path / "out.csv"
    BABA(data=pd.DataFrame({"a": [1, 2]})).export(out)
    umask = os.umask(0o022)
    os.umask(umask)
    assert stat.S_IMODE(out.stat().st_mode) == 0o666 & ~umask


@pytest.mark.parametrize(
    "values, dtype",
    [
        ([" a", "b ", None, " a", 3, 4.5, "\u200bx\u00a0", "", "  ", np.nan], object),
        ([" a", "b ", None, " a", "", "Straße", "ǅ"], "string"),
        ([" a", "b ", None, " a"], "category"),
        ([], object),
        ([None, np.nan], object),
    ],
)
def test_transform_strings_matches_per_value_application(values: list, dtype: object) -> None:
    from baba.cleaning.base import transform_strings

    series = pd.Series(values, dtype=dtype, index=[7] * len(values))  # duplicate labels
    for func in (str.strip, str.upper, lambda v: np.nan if v.strip() == "" else v):
        got = transform_strings(series, func)
        expected = [func(v) if isinstance(v, str) else v for v in series.astype(object)]
        if isinstance(series.dtype, pd.CategoricalDtype):  # categories follow the values
            assert isinstance(got.dtype, pd.CategoricalDtype)
        else:
            assert got.dtype == series.dtype
        assert got.index.equals(series.index)
        assert [None if pd.isna(v) else v for v in got.astype(object)] == [
            None if pd.isna(v) else v for v in expected
        ]
