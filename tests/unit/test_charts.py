"""Chart library: every chart draws from awkward data, labels its marks and never uses
scientific notation."""

from __future__ import annotations

import io
import itertools
import re
import warnings
import weakref
from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest
from matplotlib.backend_bases import GraphicsContextBase, MouseEvent
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.path import Path
from matplotlib.transforms import TransformedPath

from baba import BABA, charts
from baba.eda import _hover, temporal, visualization


def data(n: int = 150) -> pd.DataFrame:
    rng = np.random.default_rng(2)
    df = pd.DataFrame(
        {
            "a": rng.normal(1e7, 1e6, n),
            "b $x_1$": rng.lognormal(size=n),
            "c": rng.integers(0, 6, n).astype(float),
            "group <b>": rng.choice(["north", "south", "a very long category name indeed"], n),
            "kind": rng.choice([True, False], n),
            "when": pd.date_range("2023-01-01", periods=n, freq="5D"),
        }
    )
    df.loc[:9, ["a", "group <b>"]] = np.nan
    df.loc[10, "b $x_1$"] = np.inf
    return df


@pytest.fixture(scope="module")
def engine() -> BABA:
    engine = BABA(data=pd.concat([data(), data().iloc[:3]], ignore_index=True))
    engine.clean()
    return engine


CHARTS: dict[str, Callable[[BABA, pd.DataFrame], Figure]] = {
    "density": lambda e, d: charts.density(d["a"]),
    "violin": lambda e, d: charts.violin(d, "a", "group <b>"),
    "grouped_box": lambda e, d: charts.grouped_box(d, "a", "group <b>"),
    "ecdf": lambda e, d: charts.ecdf(d["b $x_1$"]),
    "qq_plot": lambda e, d: charts.qq_plot(d["a"]),
    "density_by_group": lambda e, d: charts.density_by_group(d, "a", "group <b>"),
    "bubble": lambda e, d: charts.bubble(d, "a", "b $x_1$", size="c", color="group <b>"),
    "pair_plot": lambda e, d: charts.pair_plot(d, ["a", "b $x_1$", "c"]),
    "parallel_coordinates": lambda e, d: charts.parallel_coordinates(
        d, ["a", "b $x_1$", "c"], "group <b>"
    ),
    "stacked_bars": lambda e, d: charts.stacked_bars(d, "group <b>", "kind", share=True),
    "group_means": lambda e, d: charts.group_means(d, "a", "group <b>"),
    "group_radar": lambda e, d: charts.group_radar(d, ["a", "b $x_1$", "c"], "group <b>"),
    "calendar_radar": lambda e, d: charts.calendar_radar(
        temporal.calendar_counts(d["when"]), "when", "day of week"
    ),
    "treemap": lambda e, d: charts.treemap(d["group <b>"]),
    "type_composition": lambda e, d: charts.type_composition(e.overview()),
    "data_shares": lambda e, d: charts.data_shares(e.overview()),
    "completeness_by_column": lambda e, d: charts.completeness_by_column(d),
    "score_breakdown": lambda e, d: charts.score_breakdown(e.quality_score()),
    "score_radar": lambda e, d: charts.score_radar(e.quality_score(), e.quality_score("original")),
    "issues_by_severity": lambda e, d: charts.issues_by_severity(e.check_quality()),
    "issues_by_dimension": lambda e, d: charts.issues_by_dimension(e.check_quality()),
    "column_heatmap": lambda e, d: charts.column_heatmap(e.quality_score()),
    "completeness_validity": lambda e, d: charts.completeness_validity(e.quality_score()),
    "period_area": lambda e, d: charts.period_area(
        temporal.period_counts(d["when"], "month"), "when", "month"
    ),
    "trend_line": lambda e, d: charts.trend_line(
        temporal.trend(d["when"], d["a"], "month"), "a", "month", "mean"
    ),
    "calendar_bars": lambda e, d: charts.calendar_bars(
        temporal.calendar_counts(d["when"]), "when", "day of week"
    ),
    "score_change": lambda e, d: charts.score_change(e.results().scores_frame()),
    "missing_change": lambda e, d: charts.missing_change(e.original, d),
    "distribution_change": lambda e, d: charts.distribution_change(e.original["a"], d["a"], "a"),
    "counts_change": lambda e, d: charts.counts_change([("Rows", 1234567, 1234000)], "Size"),
    "issue_change": lambda e, d: charts.issue_change(3, 2, 1),
    "feature_change": lambda e, d: charts.feature_change(d["a"], np.sqrt(d["a"]).rename("root")),
    "scatter_3d": lambda e, d: charts.scatter_3d(d, "a", "b $x_1$", "c", "group <b>"),
    "projection_3d": lambda e, d: charts.projection_3d(
        e.projection(["a", "b $x_1$", "c"]), d["group <b>"]
    ),
    "density_3d": lambda e, d: charts.density_3d(d, "a", "c"),
}


def test_every_chart_of_the_library_is_covered() -> None:
    assert sorted(CHARTS) == sorted(charts.__all__)


def shown_texts(figure: Figure) -> list[str]:
    texts = [t.get_text() for ax in figure.axes for t in ax.texts]
    for ax in figure.axes:
        texts += [ax.get_title(), ax.get_xlabel(), ax.get_ylabel()]
        texts += [t.get_text() for t in (*ax.get_xticklabels(), *ax.get_yticklabels())]
    return texts


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("name", sorted(CHARTS))
def test_chart_draws_with_a_title_and_plain_numbers(name: str, engine: BABA) -> None:
    frame = engine.data
    before = frame.copy(deep=True)
    figure = CHARTS[name](engine, frame)
    figure.savefig(io.BytesIO(), format="png")
    texts = shown_texts(figure)
    assert any(ax.get_title() for ax in figure.axes) or figure.get_suptitle()
    assert not [t for t in texts if re.search(r"\d(\.\d+)?e[+-]?\d", t)], texts
    pd.testing.assert_frame_equal(frame, before)


EMPTY = pd.DataFrame(
    {
        "n": pd.Series([None, None], dtype="float64"),
        "one": [5.0, 5.0],
        "g": pd.Series([None, None], dtype=object),
    }
)


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize(
    "draw",
    [
        lambda d: charts.density(d["n"]),
        lambda d: charts.density(d["one"]),
        lambda d: charts.violin(d, "one", "g"),
        lambda d: charts.grouped_box(d, "n", "g"),
        lambda d: charts.ecdf(d["n"]),
        lambda d: charts.qq_plot(d["one"]),
        lambda d: charts.bubble(d, "n", "one"),
        lambda d: charts.pair_plot(d, ["n", "one"]),
        lambda d: charts.parallel_coordinates(d, ["n", "one"]),
        lambda d: charts.stacked_bars(d, "g", "g"),
        lambda d: charts.group_means(d, "n", "g"),
        lambda d: charts.treemap(d["g"]),
        lambda d: charts.distribution_change(d["n"], d["n"], "n"),
        lambda d: charts.feature_change(None, d["g"]),
        lambda d: charts.scatter_3d(d, "n", "one", "n"),
        lambda d: charts.density_3d(d, "n", "one"),
    ],
)
def test_charts_explain_missing_data_instead_of_failing(draw: Callable[..., Figure]) -> None:
    draw(EMPTY).savefig(io.BytesIO(), format="png")


def test_hovering_a_bar_names_it_and_gives_the_click_target() -> None:
    engine = BABA(data=pd.DataFrame({"full": [1, 2, 3, 4], "gaps": [1, None, None, 4]}))
    figure = charts.completeness_by_column(engine.data)
    canvas = FigureCanvasAgg(figure)
    canvas.draw()
    axes = figure.axes[0]
    found = {}
    for patch in axes.patches:
        box = patch.get_window_extent()
        event = MouseEvent("motion_notify_event", canvas, (box.x0 + box.x1) / 2, box.y0 + 1)
        hit = _hover.hit(figure, event, 5)
        if hit is not None and hit.key:
            found[hit.key] = hit.text
    assert set(found) == {"full", "gaps"}
    assert "50" in found["gaps"]


def test_equal_shortened_labels_do_not_merge_bars() -> None:
    long = "x" * 60
    series = pd.Series([f"{long}1"] * 3 + [f"{long}2"] * 2, name="v")
    figure = BABA(data=pd.DataFrame({"v": series})).plot("bar", "v")
    assert sorted(p.get_width() for p in figure.axes[0].patches) == [2, 3]


def test_plot_offers_the_new_kinds() -> None:
    engine = BABA(data=data())
    for kind in ("density", "violin", "ecdf", "qq"):
        assert isinstance(engine.plot(kind, "a"), Figure)  # type: ignore[arg-type]
    assert isinstance(engine.plot("treemap", "group <b>"), Figure)


# -- appearance ------------------------------------------------------------------------
def test_large_numbers_get_separators_and_years_do_not() -> None:
    from baba.eda.visualization import _PlainFormatter

    fig = Figure()
    ax = fig.add_subplot()
    ax.set_xlim(0, 40_000)
    ax.set_ylim(2015, 2025)
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_formatter(_PlainFormatter())
    fig.canvas.draw()
    assert "20,000" in [t.get_text() for t in ax.get_xticklabels()]
    assert "2020" in [t.get_text() for t in ax.get_yticklabels()]


def test_rounded_bars_keep_their_exact_data_coordinates() -> None:
    from baba.eda import visualization as viz

    fig = viz.bar_chart(pd.Series(["a"] * 5 + ["b"] * 2, name="x"))
    bars = [p for p in fig.axes[0].patches if p.get_width() > 0]
    assert sorted(bar.get_width() for bar in bars) == [2, 5]
    assert all(bar.get_path_effects() for bar in bars)
    fig.canvas.draw()


def test_a_single_series_has_a_single_colour() -> None:
    from baba.eda import visualization as viz

    fig = viz.bar_chart(pd.Series(["a"] * 5 + ["b"] * 2 + ["c"], name="x"))
    assert len({p.get_facecolor() for p in fig.axes[0].patches}) == 1


def test_legends_stay_outside_the_plot() -> None:
    frame = pd.DataFrame({"x": range(40), "y": range(40), "g": ["a", "b"] * 20})
    fig = charts.bubble(frame, "x", "y", color="g")
    fig.canvas.draw()
    box = fig.legends[0].get_window_extent()
    assert not box.overlaps(fig.axes[0].get_window_extent())


def test_a_bars_clip_shape_outlives_the_next_bar(monkeypatch: pytest.MonkeyPatch) -> None:
    """The renderer recognises the last clip shape by its address. If that shape were freed, the
    next one could take its address, and a bar would lose its shading at random."""
    seen: list[weakref.ref[Path]] = []
    freed: list[int] = []
    original = GraphicsContextBase.set_clip_path

    def watched(self: GraphicsContextBase, path: TransformedPath | None) -> None:
        if path is not None:
            if seen and seen[-1]() is None:
                freed.append(len(seen))
            seen.append(weakref.ref(path.get_transformed_path_and_affine()[0]))
        original(self, path)

    monkeypatch.setattr(GraphicsContextBase, "set_clip_path", watched)
    figure = visualization.histogram(pd.Series(np.arange(300.0) ** 1.1, name="age"))
    canvas = FigureCanvasAgg(figure)
    canvas.draw()
    canvas.draw()
    assert len(seen) >= 2 * len(figure.axes[0].patches)
    assert not freed


def test_very_long_names_leave_room_for_the_plot() -> None:
    a, b, group = "a_very_long_column_name_" * 6 + "1", "another long name " * 9, "g" * 200
    rng = np.random.default_rng(1)
    df = pd.DataFrame({a: rng.normal(size=90), b: rng.normal(size=90)})
    df[group] = rng.choice(["x" * 150, "y" * 90, "z"], 90)
    figures = [
        visualization.histogram(df[a]),
        visualization.boxplot(df[a]),
        visualization.bar_chart(df[group]),
        charts.bubble(df, a, b),
        charts.density(df[a]),
        charts.violin(df, a, group),
        charts.ecdf(df[a]),
        charts.qq_plot(df[a]),
        charts.treemap(df[group]),
        charts.grouped_box(df, a, group),
        charts.group_means(df, a, group),
        charts.density_by_group(df, a, group),
        charts.scatter_3d(df, a, b, a),
    ]
    for number, fig in enumerate(figures):
        fig.set_size_inches(4.6, 4.0)  # a chart in a small window
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # "axes sizes collapsed to zero"
            FigureCanvasAgg(fig).draw()
        ax = fig.axes[0]
        assert ax.get_window_extent().width > 0.3 * fig.bbox.width, number
        for text in (ax.title, ax.xaxis.label, ax.yaxis.label):
            assert max(map(len, text.get_text().split("\n"))) <= 80, number


def test_axis_numbers_of_a_small_feature_preview_do_not_touch() -> None:
    income = pd.Series(np.random.default_rng(3).normal(6e4, 2.5e4, 400).clip(5e3), name="income")
    fig = charts.feature_change(income, np.log(income).rename("income_log"))
    fig.set_size_inches(2.6, 2.0)
    FigureCanvasAgg(fig).draw()
    for ax in fig.axes:
        low, high = ax.get_xlim()
        ticks = zip(ax.get_xticks(), ax.get_xticklabels(), strict=True)
        boxes = [t.get_window_extent() for x, t in ticks if low <= x <= high and t.get_text()]
        assert len(boxes) >= 1
        assert all(a.x1 < b.x0 for a, b in itertools.pairwise(boxes))
