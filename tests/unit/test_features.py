"""Feature engineering: every operation, reproducibility, leakage protection, selection."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest

from baba import BABA
from baba.exceptions import BABAError
from baba.features import FeatureStep, available_features, pipeline_from_json, run_step


def sample(n: int = 80) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    df = pd.DataFrame(
        {
            "x": rng.lognormal(size=n),
            "y": rng.normal(size=n),
            "c": rng.choice(list("abcd"), n, p=[0.5, 0.3, 0.15, 0.05]),
            "text": [f"Mail a{i}@x.org" for i in range(n)],
            "day": pd.date_range("2024-01-01", periods=n).strftime("%Y-%m-%d"),
            "end": pd.date_range("2024-02-01", periods=n, freq="3D"),
        }
    )
    df.loc[3:6, ["x", "c", "day"]] = np.nan
    return df


PARAMS: dict[str, dict[str, Any]] = {
    "bin_custom": {"edges": "0,1,2"},
    "ordinal_encode": {"order": "a,b,c"},
    "consolidate": {"mapping": {"a": "z"}},
    "time_since": {"reference": "2024-01-01"},
    "text_extract": {"pattern": "@(.+)$"},
    "text_contains": {"pattern": "MAIL"},
    "group_statistic": {"group_by": "c"},
    "conditional": {"condition": "`x` > 1", "then": "hi", "otherwise": "lo"},
    "expression": {"formula": "log(x)"},
    "fill_constant": {"value": 0},
    "fill_group": {"group_by": "c"},
}


def columns_for(name: str) -> list[str]:
    spec = available_features()[name]
    if spec.columns[1] == 0:
        return []
    if spec.columns[0] == 2:
        return ["x", "y"] if spec.accepts == "numeric" else ["day", "end"]
    if name in ("fill_statistic", "fill_constant"):
        return ["x"]
    return {"numeric": ["x"], "any": ["c"], "text": ["text"], "date": ["day"]}[spec.accepts]


@pytest.mark.parametrize("name", sorted(available_features()))
def test_every_operation_only_adds_columns_and_can_be_repeated(name: str) -> None:
    df = sample()
    before = df.copy(deep=True)
    engine = BABA(data=df)
    record = engine.add_feature(name, columns_for(name), **PARAMS.get(name, {}))
    pd.testing.assert_frame_equal(df, before)
    data = engine.data
    assert record.outputs and list(data.columns) == [*df.columns, *record.outputs]
    pd.testing.assert_frame_equal(data[df.columns], engine.original)
    again = BABA(data=sample())
    again.apply_features(pipeline_from_json(engine.feature_pipeline()))
    pd.testing.assert_frame_equal(again.data, data)


def test_values_of_the_common_transformations() -> None:
    engine = BABA(data=pd.DataFrame({"n": [1.0, 2.0, 3.0, 6.0], "g": ["a", "a", "b", "b"]}))
    values = pd.Series([1.0, 2.0, 3.0, 6.0])

    def added(name: str, columns: list[str], **params: Any) -> pd.DataFrame:
        return engine.preview_feature(FeatureStep(name, columns, params)).data

    assert added("minmax_scale", ["n"]).iloc[:, 0].tolist() == pytest.approx([0, 0.2, 0.4, 1])
    scaled = (values - 3) / values.std(ddof=0)
    assert added("standard_scale", ["n"]).iloc[:, 0].tolist() == pytest.approx(scaled.tolist())
    assert added("one_hot", ["g"]).sum().tolist() == [2, 2]
    means = added("group_statistic", ["n"], group_by="g").iloc[:, 0]
    assert means.tolist() == pytest.approx([1.5, 1.5, 4.5, 4.5])


def test_undefined_results_become_missing_and_are_reported() -> None:
    outcome = run_step(pd.DataFrame({"n": [-1.0, 0.0, np.e]}), FeatureStep("log_transform", ["n"]))
    assert outcome.data.iloc[:, 0].isna().tolist() == [True, True, False]
    assert any("2 row(s)" in w for w in outcome.warnings)


def test_parameters_are_learned_from_training_rows_only() -> None:
    df = pd.DataFrame({"n": [1.0, 3.0, 100.0], "part": ["train", "train", "test"]})
    engine = BABA(data=df)
    engine.set_modeling(split_column="part", train_values=["train"])
    record = engine.add_feature("minmax_scale", ["n"])
    assert engine.data[record.outputs[0]].tolist() == pytest.approx([0, 1, 49.5])


def test_a_feature_made_from_the_target_is_flagged() -> None:
    engine = BABA(data=sample())
    engine.set_modeling(target="y")
    outcome = engine.preview_feature(FeatureStep("standard_scale", ["y"]))
    assert any("target" in w.lower() for w in outcome.warnings)


def test_names_never_replace_an_existing_column() -> None:
    engine = BABA(data=pd.DataFrame({"n": [1.0, 2.0], "n_squared": [0, 0]}))
    with pytest.raises(BABAError, match="already exists"):
        engine.add_feature("power", ["n"], name="n_squared")
    first = engine.add_feature("power", ["n"]).outputs[0]
    second = engine.add_feature("power", ["n"]).outputs[0]
    assert len({first, second, "n", "n_squared"}) >= 3 and first != second


def test_a_failing_pipeline_changes_nothing() -> None:
    engine = BABA(data=sample())
    steps = [FeatureStep("power", ["x"]), FeatureStep("power", ["gone"])]
    with pytest.raises(BABAError):
        engine.apply_features(steps)
    assert engine.data.equals(engine.original) and not engine.feature_history


def test_bad_steps_and_pipelines_are_refused() -> None:
    with pytest.raises(BABAError):
        FeatureStep("power", ["x"], {"exponent": 2, "eval": "1"})
    with pytest.raises(BABAError):
        FeatureStep("date_difference", ["day"])
    for text in ("no json", "{}", '{"steps": [{"feature": "absent"}]}'):
        with pytest.raises(BABAError):
            pipeline_from_json(text)


def test_selection_explains_and_removes_nothing() -> None:
    df = sample()
    df["twin"] = df["y"] * 2
    df["fixed"] = 1
    df["row_id"] = [f"R{i}" for i in range(len(df))]
    engine = BABA(data=df)
    report = engine.suggest_feature_selection()
    assert report["fixed"].verdict != "keep" and report["fixed"].reasons
    assert report["row_id"].verdict != "keep"
    assert any({"y", "twin"} == {a, b} for a, b, _ in report.correlated_pairs)
    assert engine.columns == list(df.columns)
