"""Regression tests for the data-integrity defects found in the 0.9.1 release audit."""

from __future__ import annotations

import openpyxl
import pandas as pd
import pytest

from baba import BABA
from baba.cleaning import CleaningOperation, CleaningPlan
from baba.exceptions import BABAError, ConfigurationError
from baba.expressions import evaluate_condition
from baba.features import FeatureStep, pipeline_from_json
from baba.validation.rules import ValidationRule

BIG = 2**53 + 1  # the first whole number a float cannot hold


def workbook(path, rows, formats=None):
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    for cell, number_format in (formats or {}).items():
        book.active[cell].number_format = number_format
    book.save(path)
    return path


def clean(series, operation, **params):
    engine = BABA(data=pd.DataFrame({"a": series, "k": range(len(series))}))
    step = CleaningOperation(operation=operation, columns=["a"], params=params, approved=True)
    record = engine.clean(CleaningPlan([step])).records[0]
    return engine.data["a"], record


def check(df, kind, columns=(), **params):
    engine = BABA(data=df)
    engine.set_rules([ValidationRule(kind, list(columns), params)])
    return next(iter(engine.validate_rules()))


# --- import -----------------------------------------------------------------
@pytest.mark.parametrize(
    "cells",
    [
        ["00123", "04567"],
        ["+441234", "+44555"],
        ["99999999999999999999", "99999999999999999998"],
        ["9007199254740993", None],
        ["1e400", "2"],
    ],
)
def test_excel_text_that_a_number_would_change_stays_text(tmp_path, cells):
    path = workbook(tmp_path / "a.xlsx", [["code", "n"], *[[c, 1] for c in cells]])
    engine = BABA(path)
    assert [None if pd.isna(v) else v for v in engine.data["code"]] == cells
    assert any("Kept as text" in w for w in engine.source_info.warnings)


def test_excel_columns_keep_the_type_of_their_cells(tmp_path):
    rows = [["whole", "text number", "both", "mixed", "flag"]]
    rows += [[1, "12", 5, "00123", True], [2, "13", "6", 5, False], [None, "14", 7, 1.5, True]]
    data = BABA(workbook(tmp_path / "a.xlsx", rows)).data
    assert data["whole"].dropna().tolist() == [1, 2]
    assert data["text number"].tolist() == [12, 13, 14]
    assert data["both"].tolist() == [5, 6, 7]
    assert data["mixed"].tolist() == ["00123", 5, 1.5]
    assert data["flag"].dtype == bool


def test_excel_numbers_shown_with_leading_zeros_are_reported(tmp_path):
    path = workbook(tmp_path / "a.xlsx", [["zip"], [123]], {"A2": "00000"})
    assert any("leading zeros" in w and "zip" in w for w in BABA(path).source_info.warnings)


@pytest.mark.parametrize(
    ("text", "warned"),
    [
        ("0.1234567890123456789", True),
        ("12345678901234567.89", True),
        ("0.30000000000000004", False),
        ("0.1000000000000000055511", False),  # 0.1 written out: nothing is lost
        ("1.25", False),
    ],
)
def test_csv_numbers_with_too_many_digits_are_reported(tmp_path, text, warned):
    (tmp_path / "a.csv").write_text(f"a\n{text}\n2.5\n", encoding="utf-8")
    warnings = BABA(tmp_path / "a.csv").source_info.warnings
    assert any("more digits" in w for w in warnings) is warned


def test_csv_number_larger_than_any_float_stays_text(tmp_path):
    (tmp_path / "a.csv").write_text("a\n1e400\n2\n", encoding="utf-8")
    assert BABA(tmp_path / "a.csv").data["a"].tolist() == ["1e400", "2"]


def test_csv_codes_that_look_like_exponents_are_reported(tmp_path):
    (tmp_path / "a.csv").write_text("a\n12E5\n13E4\n", encoding="utf-8")
    assert any("12E5" in w for w in BABA(tmp_path / "a.csv").source_info.warnings)


# --- export -----------------------------------------------------------------
def test_excel_export_keeps_every_digit_of_a_float(tmp_path):
    values = [0.1 + 0.2, 0.16757427151615736, -1 / 3, 1e-300, 5.0]
    BABA(data=pd.DataFrame({"a": values})).export(tmp_path / "a.xlsx")
    assert BABA(tmp_path / "a.xlsx").data["a"].tolist() == values


@pytest.mark.parametrize("dtype", ["int64", "Int64"])
def test_excel_export_writes_long_integers_as_text(tmp_path, dtype):
    data = pd.DataFrame({"id": pd.Series([BIG, 1234567890123456789], dtype=dtype)})
    result = BABA(data=data).export(tmp_path / "a.xlsx")
    assert any("written as text" in w for w in result.warnings)
    assert [str(v) for v in BABA(tmp_path / "a.xlsx").data["id"]] == [str(v) for v in data["id"]]


@pytest.mark.parametrize("name", ["../evil", "a/b", "a\\b", "C:evil", "", " ", "x."])
def test_project_name_cannot_leave_the_folder(tmp_path, name):
    folder = tmp_path / "out"
    folder.mkdir()
    with pytest.raises(ConfigurationError, match="not a file name"):
        BABA(data=pd.DataFrame({"a": [1]})).export_project(folder, ["csv"], name=name)
    assert list(tmp_path.rglob("*.csv")) == []


# --- cleaning ---------------------------------------------------------------
@pytest.mark.parametrize(
    ("operation", "params"),
    [
        ("replace_with_missing", {"values": [1]}),
        ("invalid_to_missing", {"min": 100}),
        ("replace_values", {"mapping": {"1": ""}}),
        ("treat_outliers", {"action": "set_missing"}),
    ],
)
def test_blanking_a_value_does_not_round_the_other_integers(operation, params):
    before = [BIG + 2 * i for i in range(20)] + [1]
    after, record = clean(before, operation, **params)
    assert after.iloc[:-1].tolist() == before[:-1]
    assert after.isna().sum() == 1
    assert record.affected_cells == 1


def test_large_integers_are_never_rounded_by_a_fractional_replacement():
    after, record = clean([BIG, 5], "replace_values", mapping={"5": "5.5"})
    assert record.status == "failed"
    assert after.tolist() == [BIG, 5]


@pytest.mark.parametrize("target", ["integer", "numeric"])
def test_long_integer_text_converts_exactly(target):
    after, _ = clean([str(BIG), None], "convert_type", target=target)
    assert after[0] == BIG


def test_conversion_that_drops_digits_is_reported():
    _, record = clean([str(BIG), "1.5"], "convert_type", target="numeric")
    assert any("more digits" in w for w in record.warnings)


def test_numbers_become_text_as_they_are_shown():
    after, _ = clean([12345.0, 1e-7, None], "convert_type", target="string")
    assert after.dropna().tolist() == ["12345", "0.0000001"]


def test_pattern_reads_whole_numbers_without_a_decimal_point():
    after, record = clean([12345.0, None, 54321.0], "invalid_to_missing", pattern=r"\d{5}")
    assert after.dropna().tolist() == [12345.0, 54321.0]
    assert record.affected_cells == 0


def test_old_dates_are_read_with_several_formats():
    values = ["1500-01-02", "03/02/2024"]
    after, record = clean(values, "parse_dates_mixed", formats=["%Y-%m-%d", "%d/%m/%Y"])
    if int(pd.__version__.split(".")[0]) < 3:  # pandas 2 cannot hold these dates: refused
        assert record.status == "failed" and after.tolist() == values
        return
    assert [str(d.date()) for d in after] == ["1500-01-02", "2024-02-03"]


# --- validation rules and formulas ------------------------------------------
def test_decimal_arithmetic_does_not_break_an_equality_rule():
    data = pd.DataFrame({"price": [19.99, 0.1, 4.35], "qty": [3, 3, 100]})
    data["total"] = [59.97, 0.3, 435.0]
    for sign in ("==", ">=", "<="):
        assert evaluate_condition(data, f"`total` {sign} `price` * `qty`").all()
    for sign in ("!=", ">", "<"):
        assert not evaluate_condition(data, f"`total` {sign} `price` * `qty`").any()
    data.loc[0, "total"] = 59.98
    assert check(data, "expression", expression="`total` == `price` * `qty`").violations == 1


def test_equality_of_whole_numbers_stays_exact():
    data = pd.DataFrame({"a": [BIG, 10**15], "b": [BIG - 1, 10**15 + 1]})
    assert not evaluate_condition(data, "`a` == `b`").any()


@pytest.mark.parametrize("limit", ["nan", float("nan"), float("inf")])
def test_a_limit_that_is_no_number_is_refused(limit):
    assert check(pd.DataFrame({"a": [1, 300]}), "range", ["a"], max=limit).status == "ERROR"


@pytest.mark.parametrize(
    ("kind", "params"),
    [("pattern", {"pattern": r"\d{5}"}), ("text_length", {"max": 5}),
     ("allowed_values", {"values": ["12345", "54321.0"]})],
)  # fmt: skip
def test_rules_read_whole_numbers_without_a_decimal_point(kind, params):
    data = pd.DataFrame({"zip": [12345.0, None, 54321.0]})
    assert check(data, kind, ["zip"], **params).status == "PASS"


# --- feature engineering ----------------------------------------------------
def test_long_numbers_stay_separate_categories():
    data = pd.DataFrame({"account": [1234567.0, 1234568.0, None, float("inf")]})
    outputs = BABA(data=data).add_feature("label_encode", ["account"])
    assert len(outputs.step.fitted["account"]["categories"]) == 3
    one_hot = BABA(data=data).add_feature("one_hot", ["account"]).outputs
    assert {"account_1234567", "account_1234568"} <= set(one_hot)


def test_two_sources_never_share_one_new_column():
    data = pd.DataFrame({"a": ["b_c", "x", "x"], "a_b": ["c", "y", "c"]})
    engine = BABA(data=data)
    outputs = engine.add_feature("one_hot", ["a", "a_b"]).outputs
    assert len(outputs) == 4
    assert engine.data[outputs].sum().sum() == 6


def test_bin_labels_of_close_limits_stay_different():
    data = pd.DataFrame({"a": 1_700_000_000 + pd.Series(range(10)) * 0.5})
    result = BABA(data=data).preview_feature(FeatureStep("bin_width", ["a"], {"bins": 5}))
    assert result.data.iloc[:, 0].nunique() == 5


def test_saved_parameters_that_do_not_fit_are_explained():
    step = FeatureStep("standard_scale", ["a"], {}, {"other": 1})
    with pytest.raises(BABAError, match="do not fit"):
        BABA(data=pd.DataFrame({"a": [1.0, 2.0]})).apply_features([step])


def test_a_saved_pipeline_fills_dates_again(tmp_path):
    data = pd.DataFrame({"d": pd.to_datetime(["2024-01-01", None, "2024-01-01"])})
    engine = BABA(data=data)
    engine.add_feature("fill_statistic", ["d"], statistic="most frequent")
    engine.export_feature_pipeline(tmp_path / "p.json")
    again = BABA(data=data)
    again.apply_features(pipeline_from_json((tmp_path / "p.json").read_text("utf-8")))
    assert again.data["d_filled"].tolist() == engine.data["d_filled"].tolist()


def test_validation_report_has_a_neutral_title(tmp_path):
    BABA(data=pd.DataFrame({"a": [1, 2]})).export_validation_report(tmp_path / "v.html")
    assert "<title>Validation report</title>" in (tmp_path / "v.html").read_text("utf-8")


def test_dates_cannot_become_booleans_and_say_so():
    _, record = clean(pd.to_datetime(["2024-01-01", None]), "convert_type", target="boolean")
    assert record.status == "failed"
    assert "true/false" in record.error


def test_an_operation_that_changes_nothing_leaves_nothing_to_undo():
    engine = BABA(data=pd.DataFrame({"a": ["x", "y"]}))
    step = CleaningOperation(operation="trim_whitespace", columns=["a"], approved=True)
    result = engine.clean(CleaningPlan([step]))
    assert result.records[0].status == "skipped"
    assert engine.undo_label is None
    assert len(engine.history) == 1  # the attempt is still on record


@pytest.mark.parametrize(
    "step",
    ['{"feature": ["a"]}', '{"feature": "power", "columns": 5}',
     '{"feature": "power", "columns": "a", "params": []}',
     '{"feature": "standard_scale", "columns": ["a"], "fitted": [1]}'],
)  # fmt: skip
def test_a_damaged_pipeline_file_is_refused_with_a_reason(step):
    with pytest.raises(BABAError):
        pipeline_from_json(f'{{"steps": [{step}]}}')


def test_a_formula_with_a_wrong_argument_is_refused():
    with pytest.raises(BABAError, match="Wrong arguments"):
        BABA(data=pd.DataFrame({"a": [1.0]})).add_feature("expression", formula="round(`a`, 'x')")
