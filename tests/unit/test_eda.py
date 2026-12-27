from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure

from baba.config import BABAConfig
from baba.eda import visualization as viz
from baba.eda.correlation import correlation_analysis
from baba.eda.missing import missing_value_analysis
from baba.eda.outliers import detect_column_outliers, detect_outliers
from baba.eda.profiling import profile_dataset


def test_pearson_and_spearman(numeric_df: pd.DataFrame) -> None:
    pearson = correlation_analysis(numeric_df, "pearson")
    assert pearson.matrix.loc["x", "y"] > 0.99
    assert abs(pearson.matrix.loc["x", "z"]) < 0.3
    assert "const" in pearson.excluded and "const" not in pearson.matrix.columns
    assert pearson.strong_pairs[0][:2] == ("x", "y")
    assert any("cause" in n for n in pearson.notes)
    spearman = correlation_analysis(numeric_df, "spearman")
    expected = numeric_df["x"].rank().corr(numeric_df["y"].rank())
    assert spearman.matrix.loc["x", "y"] == pytest.approx(expected)
    kendall = correlation_analysis(numeric_df, "kendall")
    assert kendall.matrix.loc["x", "y"] > 0.9
    with pytest.raises(ValueError):
        correlation_analysis(numeric_df, "tau")  # type: ignore[arg-type]


def test_correlation_handles_inf_and_too_few() -> None:
    df = pd.DataFrame(
        {
            "a": [1.0, 2.0, np.inf, 4.0, 5.0],
            "b": [2.0, 4.0, 6.0, 8.0, 10.0],
            "c": [np.nan, np.nan, 1.0, 2.0, np.nan],
        }
    )
    result = correlation_analysis(df)
    assert result.matrix.loc["a", "b"] == pytest.approx(1.0)
    assert "c" in result.excluded
    single = correlation_analysis(pd.DataFrame({"a": [1, 2, 3]}))
    assert single.matrix.empty


def test_iqr_outliers_known() -> None:
    s = pd.Series([10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 100], name="v")
    result = detect_column_outliers(s, "iqr")
    assert result.count == 1 and result.indexes == [10]
    assert result.lower == pytest.approx(12.5 - 1.5 * 5)
    assert result.upper == pytest.approx(17.5 + 1.5 * 5)


def test_zscore_outliers_and_skew_note() -> None:
    values = [*np.linspace(0, 1, 50), 50.0]
    result = detect_column_outliers(pd.Series(values), "zscore")
    assert result.count == 1
    assert any("skewed" in n for n in result.notes)


def test_outliers_not_applicable_cases() -> None:
    assert not detect_column_outliers(pd.Series([1.0] * 20)).applicable
    assert not detect_column_outliers(pd.Series([1.0, 2.0, 3.0])).applicable
    binary = detect_column_outliers(pd.Series([0, 1] * 10))
    assert not binary.applicable and "distinct" in (binary.reason or "")
    with_inf = detect_column_outliers(pd.Series([*range(20), np.inf]))
    assert with_inf.applicable and any("infinite" in n for n in with_inf.notes)


def test_outlier_report(messy_df: pd.DataFrame) -> None:
    report = detect_outliers(messy_df, "iqr")
    assert "age" in report.columns and report.columns["age"].count >= 1
    assert 5 in report.columns["age"].indexes
    assert "city" not in report.columns
    assert not report.to_frame().empty
    with pytest.raises(ValueError):
        detect_outliers(messy_df, "dbscan")  # type: ignore[arg-type]


def test_missing_analysis(messy_df: pd.DataFrame) -> None:
    profile = profile_dataset(messy_df)
    report = missing_value_analysis(messy_df, profile)
    assert report.total_missing == int(messy_df.isna().sum().sum())
    by_col = {c.column: c for c in report.columns}
    assert by_col["age"].missing == 4
    assert by_col["age"].suggested_operation == "impute_median"
    assert by_col["empty"].suggested_operation == "drop_empty_columns"
    assert "customer_id" in by_col and by_col["customer_id"].suggested_operation is None
    assert report.complete_rows + report.rows_with_missing == len(messy_df)
    assert sum(report.distribution.values()) == messy_df.shape[1]


def test_missing_patterns() -> None:
    df = pd.DataFrame(
        {
            "a": [1, None, 3, None, 5],
            "b": [1, None, 3, None, 5],
            "c": [1, 2, None, 4, 5],
            "d": [1, 2, 3, 4, 5],
        }
    )
    report = missing_value_analysis(df, profile_dataset(df))
    assert len(report.patterns) == 1
    assert report.patterns[0].columns == ["a", "b"] and report.patterns[0].rows_affected == 2


def test_high_missing_suggestion() -> None:
    df = pd.DataFrame({"a": [1.0, None, None, None], "b": ["x", "y", None, "x"]})
    report = missing_value_analysis(df, profile_dataset(df))
    by_col = {c.column: c for c in report.columns}
    assert by_col["a"].suggested_operation == "drop_columns"
    assert by_col["b"].suggested_operation == "fill_missing_category"


@pytest.mark.parametrize("kind", ["histogram", "boxplot", "bar"])
def test_single_column_charts(kind: str, messy_df: pd.DataFrame) -> None:
    func = {"histogram": viz.histogram, "boxplot": viz.boxplot, "bar": viz.bar_chart}[kind]
    column = "city" if kind == "bar" else "age"
    fig = func(messy_df[column])
    assert isinstance(fig, Figure)
    assert fig.axes and fig.axes[0].get_title()
    assert viz.figure_to_base64(fig)


def test_chart_edge_cases() -> None:
    assert isinstance(viz.histogram(pd.Series([np.nan, np.inf], name="x")), Figure)
    const = viz.histogram(pd.Series([3.0] * 5, name="c"))
    assert "constant" in const.axes[0].get_title()
    assert isinstance(viz.boxplot(pd.Series([], dtype=float, name="e")), Figure)
    assert isinstance(viz.bar_chart(pd.Series([None, None], name="n")), Figure)
    big = pd.Series([f"cat{i}" for i in range(200)], name="big")
    assert "top 20 of 200" in viz.bar_chart(big).axes[0].get_title()


def test_multi_column_charts(numeric_df: pd.DataFrame, messy_df: pd.DataFrame) -> None:
    matrix = correlation_analysis(numeric_df).matrix
    heat = viz.correlation_heatmap(matrix)
    assert heat.axes[0].get_title() == "Correlation"
    assert isinstance(viz.correlation_heatmap(pd.DataFrame()), Figure)
    scatter = viz.scatter_plot(numeric_df, "x", "y", BABAConfig(scatter_sample_size=50))
    assert "sample of 50" in scatter.axes[0].get_title()
    assert scatter.axes[0].get_xlabel() == "x"
    assert isinstance(viz.missing_values_chart(messy_df), Figure)
    assert isinstance(viz.missing_matrix(messy_df), Figure)
    assert isinstance(viz.missing_values_chart(numeric_df), Figure)


@pytest.mark.parametrize("figsize", [(12.0, 5.0), (6.0, 5.0)])
def test_correlation_heatmap_is_centred_in_a_wide_canvas(figsize: tuple[float, float]) -> None:
    rng = np.random.default_rng(0)
    df = pd.DataFrame(rng.normal(size=(50, 5)), columns=list("abcde"))
    fig = viz.correlation_heatmap(df.corr())
    fig.set_size_inches(*figsize)  # the desktop panel is often much wider than tall
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    canvas = FigureCanvasAgg(fig)
    canvas.draw()
    renderer = canvas.get_renderer()
    boxes = [ax.get_tightbbox(renderer) for ax in fig.axes]  # heatmap and colorbar
    left = min(b.x0 for b in boxes)
    right = max(b.x1 for b in boxes)
    width = fig.bbox.width
    # equal space on both sides of heatmap + colorbar (within 3 % of the width)
    assert abs(left - (width - right)) <= 0.03 * width
