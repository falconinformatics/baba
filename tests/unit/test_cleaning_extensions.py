"""New cleaning operations, previews, undo and reset."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest

from baba import BABA, CleaningPlan
from baba.cleaning import CleaningOperation, available_operations
from baba.cleaning.base import GROUPS
from baba.exceptions import BABAError


def run(df: pd.DataFrame, operation: str, columns: list[str], **params: Any) -> BABA:
    engine = BABA(data=df)
    op = CleaningOperation(operation, columns, params, approved=True)
    predicted = engine.preview_cleaning(op)
    pd.testing.assert_frame_equal(engine.data, engine.original)  # a preview changes nothing
    result = engine.clean(CleaningPlan([op]))
    assert not result.failed, [r.error for r in result.failed]
    record = result.records[0]
    if not predicted.removed_rows:
        assert predicted.changed_cells == record.affected_cells
    assert predicted.removed_rows == record.removed_rows
    return engine


def test_every_operation_belongs_to_a_group() -> None:
    grouped = [name for names in GROUPS.values() for name in names]
    assert sorted(grouped) == sorted(available_operations())


@pytest.mark.parametrize(
    ("operation", "params", "before", "after"),
    [
        ("replace_values", {"mapping": {"a": "z"}}, ["a", "b", None], ["z", "b", None]),
        ("find_replace_text", {"find": "-", "replacement": "/"}, ["1-2", "3"], ["1/2", "3"]),
        ("invalid_to_missing", {"min": 0, "max": 9}, [1.0, 50.0, -1.0], [1.0, None, None]),
        ("standardize_units", {"factors": {"kg": 1, "g": 0.001}}, ["2 kg", "500 g"], [2.0, 0.5]),
        ("clean_identifier", {"width": 5}, ["a-1", "b 22"], ["000A1", "00B22"]),
        ("round_numbers", {"decimals": 1}, [1.26, 2.0], [1.3, 2.0]),
    ],
)
def test_value_operations(
    operation: str, params: dict[str, Any], before: list[Any], after: list[Any]
) -> None:
    engine = run(pd.DataFrame({"v": before, "k": range(len(before))}), operation, ["v"], **params)
    got = engine.data["v"].tolist()
    for value, expected in zip(got, after, strict=True):
        assert pd.isna(value) if expected is None else value == pytest.approx(expected)
    assert engine.original["v"].isna().tolist() == [v is None for v in before]


def test_impute_by_group_leaves_unknown_groups_missing() -> None:
    df = pd.DataFrame({"g": ["a", "a", "b", None], "v": [2.0, None, None, None]})
    assert run(df, "impute_by_group", ["v"], group_by="g").data["v"].isna().tolist() == [
        False,
        False,
        True,
        True,
    ]


def test_mixed_date_formats_are_parsed_without_guessing() -> None:
    df = pd.DataFrame({"d": ["2024-01-31", "28.02.2024"]})
    data = run(df, "parse_dates_mixed", ["d"], formats=["%Y-%m-%d", "%d.%m.%Y"]).data
    assert data["d"].dt.strftime("%Y%m%d").tolist() == ["20240131", "20240228"]


def test_preview_of_removed_rows_lists_them() -> None:
    engine = BABA(data=pd.DataFrame({"a": [1.0, None, 3.0], "b": [1, 2, 3]}))
    preview = engine.preview_cleaning(CleaningOperation("drop_missing_rows", ["a"]))
    assert preview.removed_rows == 1 and preview.removed.index.tolist() == [1]
    assert "1 row(s) would be removed" in preview.describe()
    assert len(engine.history) == 0


def test_preview_reports_a_step_that_cannot_run() -> None:
    engine = BABA(data=pd.DataFrame({"a": ["x", "1"]}))
    preview = engine.preview_cleaning(CleaningOperation("convert_type", ["a"]))
    assert not preview.ok and "cannot run" in preview.describe()


def test_preview_does_not_approve_operations() -> None:
    op = CleaningOperation("drop_columns", ["a"], approved=False)
    engine = BABA(data=pd.DataFrame({"a": [1], "b": [2]}))
    assert engine.preview_cleaning(op).removed_columns == ["a"]
    assert op.approved is False and engine.columns == ["a", "b"]


def test_undo_returns_data_and_histories_step_by_step() -> None:
    engine = BABA(data=pd.DataFrame({"t": ["a ", "b", "b"], "n": [1.0, 2.0, 2.0]}))
    engine.clean()
    after_cleaning = engine.data
    engine.add_feature("power", ["n"], exponent=2)
    assert engine.undo_label == "Power"
    engine.undo()
    pd.testing.assert_frame_equal(engine.data, after_cleaning)
    assert not engine.feature_history and len(engine.history)
    engine.undo()
    pd.testing.assert_frame_equal(engine.data, engine.original)
    assert len(engine.history) == 0 and engine.undo_label is None
    with pytest.raises(BABAError):
        engine.undo()


def test_reset_clears_features_too() -> None:
    engine = BABA(data=pd.DataFrame({"n": [1.0, 2.0]}))
    engine.add_feature("power", ["n"])
    engine.reset()
    assert engine.columns == ["n"] and not engine.feature_history and engine.undo_label is None


def test_analysis_follows_the_data_after_undo() -> None:
    engine = BABA(data=pd.DataFrame({"n": [1.0, None, 3.0]}))
    assert engine.missing_values().total_missing == 1
    engine.clean(CleaningPlan([CleaningOperation("impute_mean", ["n"], approved=True)]))
    assert engine.missing_values().total_missing == 0
    engine.undo()
    assert engine.missing_values().total_missing == 1
    assert np.isnan(engine.data["n"].iloc[1])
