"""Regression tests for the 0.8.9 audit bugs BUG-001 ... BUG-014 (library side).

Each test names the bug it covers. GUI-side bugs (BUG-004, 005, 007, 013) are tested in
``tests/gui/test_gui_bugfix_089.py``.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from baba import BABA, BABAConfig
from baba._numbers import plain_float, plain_json_numbers, significant
from baba.cleaning import CleaningOperation, CleaningPlan
from baba.eda.missing import missing_distribution
from baba.eda.statistics import numeric_statistics

EXPONENT = re.compile(r"\d[eE][+-]?\d")


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8", newline="")
    return path


# --- BUG-001: CSV values keep their written form ----------------------------------------


@pytest.fixture
def codes_csv(tmp_path: Path) -> Path:
    return _write(
        tmp_path / "codes.csv",
        "zip,phone,ver,flag,qty,price\n"
        "00123,+441234,1.10,TRUE,5,2.50\n"
        "04567,+449999,2.00,FALSE,7,10.25\n"
        "90210,+15551234,3.25,TRUE,9,3.00\n",
    )


def test_bug001_leading_zeros_and_plus_signs_stay_text(codes_csv: Path) -> None:
    b = BABA(codes_csv)
    assert b.data["zip"].tolist() == ["00123", "04567", "90210"]
    assert b.data["phone"].tolist() == ["+441234", "+449999", "+15551234"]
    assert any("Kept as text" in w and "zip" in w for w in b.source_info.warnings)


def test_bug001_numbers_stay_numeric_for_analysis(codes_csv: Path) -> None:
    b = BABA(codes_csv)
    assert pd.api.types.is_integer_dtype(b.data["qty"])
    assert pd.api.types.is_float_dtype(b.data["ver"])
    assert pd.api.types.is_float_dtype(b.data["price"])
    assert b.data["qty"].mean() == 7
    assert pd.api.types.is_bool_dtype(b.data["flag"])


def test_bug001_csv_round_trip_writes_the_source_text(codes_csv: Path, tmp_path: Path) -> None:
    b = BABA(codes_csv)
    out = tmp_path / "out.csv"
    b.export(out, protect_formulas=False)
    assert (
        out.read_text(encoding="utf-8").splitlines()
        == codes_csv.read_text(encoding="utf-8").splitlines()
    )


def test_bug001_default_export_keeps_phone_numbers_unprefixed(
    codes_csv: Path, tmp_path: Path
) -> None:
    # "+441234" is a plain number written as text, which formula protection leaves alone.
    b = BABA(codes_csv)
    out = tmp_path / "out.csv"
    b.export(out)
    assert "00123,+441234,1.10,TRUE" in out.read_text(encoding="utf-8")


def test_bug001_plain_zero_and_decimals_below_one_are_numbers(tmp_path: Path) -> None:
    b = BABA(_write(tmp_path / "z.csv", "a,b\n0,0.5\n-0,-0.25\n10,1.5\n"))
    assert pd.api.types.is_numeric_dtype(b.data["a"])
    assert b.data["b"].tolist() == [0.5, -0.25, 1.5]


def test_bug001_varying_decimals_with_trailing_zeros_are_reported(tmp_path: Path) -> None:
    b = BABA(_write(tmp_path / "v.csv", "v\n1.10\n2.5\n3.125\n"))
    assert b.data["v"].tolist() == [1.1, 2.5, 3.125]  # values unchanged
    assert any("trailing decimal zeros" in w for w in b.source_info.warnings)


def test_bug001_pandas_written_floats_load_without_warnings(tmp_path: Path) -> None:
    # "52000.0" is how pandas writes a whole float; it round-trips, so no warning
    b = BABA(_write(tmp_path / "w.csv", "v\n52000.0\n41368.42\n100.5\n"))
    assert not any("trailing" in w for w in b.source_info.warnings)
    out = tmp_path / "out.csv"
    b.export(out)
    assert out.read_text(encoding="utf-8").splitlines() == ["v", "52000.0", "41368.42", "100.5"]


def test_bug001_mixed_boolean_spellings_and_text_columns(tmp_path: Path) -> None:
    b = BABA(_write(tmp_path / "b.csv", "f,t\nTRUE,yes\nfalse,no\ntrue,maybe\n"))
    assert b.data["f"].tolist() == [True, False, True]
    assert b.data["t"].tolist() == ["yes", "no", "maybe"]  # never converted


def test_bug001_integers_beyond_float_precision_with_gaps_stay_exact(tmp_path: Path) -> None:
    b = BABA(_write(tmp_path / "big.csv", "id\n9007199254740993\n\n9007199254740995\n"))
    values = b.data["id"].dropna().tolist()
    assert [str(v) for v in values] == ["9007199254740993", "9007199254740995"]


def test_bug001_missing_values_and_text_still_load(tmp_path: Path) -> None:
    b = BABA(_write(tmp_path / "m.csv", "a,b\n1,x\n,y\n3,\n"))
    assert b.data["a"].isna().tolist() == [False, True, False]
    assert b.data["b"].isna().tolist() == [False, False, True]


# --- BUG-002: Unicode joiners and emoji sequences ---------------------------------------

PERSIAN = "می‌خواهم"  # ZWNJ inside a Persian word
FAMILY = "👨‍👩‍👧"  # ZWJ emoji sequence
HINDI = "क्‍ष"  # ZWJ in Devanagari
ENGLAND = "\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f"


def test_bug002_safe_clean_keeps_joiners_and_emoji_sequences() -> None:
    values = [PERSIAN, FAMILY, HINDI, ENGLAND, "مرحبا", "नमस्ते"]
    b = BABA(data=pd.DataFrame({"t": values}))
    assert not any(i.check == "invisible_characters" for i in b.check_quality().issues)
    b.clean()
    assert b.data["t"].tolist() == values


def test_bug002_real_invisible_characters_are_still_removed() -> None:
    b = BABA(data=pd.DataFrame({"t": [FAMILY + "\u200b", "a\u202eb", "x\U000e0041y", "ok"]}))
    assert any(i.check == "invisible_characters" for i in b.check_quality().issues)
    b.clean()
    assert b.data["t"].tolist() == [FAMILY, "ab", "xy", "ok"]


# --- BUG-003: Excel formulas without stored results -------------------------------------


@pytest.fixture
def formula_xlsx(tmp_path: Path) -> Path:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["a", "b"])
    for i in range(1, 5):
        ws.append([i, f"=A{i + 1}*2"])
    path = tmp_path / "f.xlsx"
    wb.save(path)
    return path


def test_bug003_uncached_formulas_are_reported(formula_xlsx: Path) -> None:
    b = BABA(formula_xlsx)
    assert b.source_info.uncached_formula_columns == ["b"]
    assert any("Formula cells without a stored result" in w for w in b.source_info.warnings)


def test_bug003_safe_clean_does_not_delete_the_formula_column(formula_xlsx: Path) -> None:
    b = BABA(formula_xlsx)
    plan = b.suggest_cleaning()
    assert not any(op.operation == "drop_empty_columns" for op in plan.operations)
    assert any("formula" in note for note in plan.notes)
    b.clean()
    assert list(b.data.columns) == ["a", "b"]


def test_bug003_other_empty_columns_are_still_removed(tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["a", "b", "empty"])
    for i in range(1, 4):
        ws.append([i, f"=A{i + 1}+1", None])
    path = tmp_path / "f2.xlsx"
    wb.save(path)
    b = BABA(path)
    b.clean()
    assert list(b.data.columns) == ["a", "b"]


def test_bug003_cached_formulas_and_normal_workbooks_load_unchanged(tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["a", "b"])
    ws.append([1, 2])
    ws.append([3, None])
    path = tmp_path / "plain.xlsx"
    wb.save(path)
    b = BABA(path)
    assert b.source_info.uncached_formula_columns == []
    assert not any("Formula" in w for w in b.source_info.warnings)
    assert b.data["a"].tolist() == [1, 3]


# --- BUG-006: whole-number columns with gaps --------------------------------------------


@pytest.fixture
def gap_csv(tmp_path: Path) -> Path:
    return _write(tmp_path / "ids.csv", "customer_id,score\n1000,1.5\n,2.25\n1002,\n")


def test_bug006_csv_export_writes_whole_numbers(gap_csv: Path, tmp_path: Path) -> None:
    b = BABA(gap_csv)
    assert pd.api.types.is_float_dtype(b.data["customer_id"])  # usable for statistics
    out = tmp_path / "out.csv"
    b.export(out)
    assert out.read_text(encoding="utf-8").splitlines() == [
        "customer_id,score",
        "1000,1.5",
        ",2.25",
        "1002,",
    ]


def test_bug006_excel_export_writes_integers(gap_csv: Path, tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    b = BABA(gap_csv)
    out = tmp_path / "out.xlsx"
    b.export(out)
    ws = openpyxl.load_workbook(out).active
    column = [ws.cell(row=r, column=1).value for r in range(2, 5)]
    assert column == [1000, None, 1002]
    assert all(isinstance(v, int) for v in column if v is not None)


def test_bug006_excel_source_integer_gaps_round_trip(tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["id", "name"])
    for value in (1000, None, 1002):
        ws.append([value, "x"])
    src = tmp_path / "src.xlsx"
    wb.save(src)
    out = tmp_path / "out.csv"
    BABA(src).export(out)
    assert out.read_text(encoding="utf-8").splitlines() == ["id,name", "1000,x", ",x", "1002,x"]


def test_bug006_imputed_fractions_are_not_forced_to_integers(gap_csv: Path, tmp_path: Path) -> None:
    b = BABA(gap_csv)
    plan = CleaningPlan([CleaningOperation("impute_mean", ["customer_id"], approved=True)])
    b.clean(plan)
    out = tmp_path / "out.csv"
    b.export(out)
    assert out.read_text(encoding="utf-8").splitlines()[2].startswith("1001,")
    # a genuine float column is untouched
    plan = CleaningPlan([CleaningOperation("impute_mean", ["score"], approved=True)])
    b.clean(plan)
    b.export(out)
    assert out.read_text(encoding="utf-8").splitlines()[3] == "1002,1.875"


def test_bug006_dataframe_input_is_written_as_before(tmp_path: Path) -> None:
    out = tmp_path / "out.csv"
    BABA(data=pd.DataFrame({"x": [1.0, np.nan, 2.0], "n": ["a", "b", "c"]})).export(out)
    assert out.read_text(encoding="utf-8").splitlines() == ["x,n", "1.0,a", ",b", "2.0,c"]


# --- BUG-008: duplicate preview agrees with execution -----------------------------------


def test_bug008_preview_reports_the_rows_the_clean_removes() -> None:
    b = BABA(data=pd.DataFrame({"k": ["a", "a ", "a"], "v": [1, 1, 1]}))
    issue = next(i for i in b.check_quality().issues if i.check == "duplicate_rows")
    plan_op = next(
        op for op in b.suggest_cleaning().operations if op.operation == "drop_duplicates"
    )
    result = b.clean()
    removed = next(r for r in result.records if r.operation == "drop_duplicates").removed_rows
    assert issue.affected_count == removed == 2
    assert "removes 2" in plan_op.rationale


def test_bug008_exact_duplicates_report_unchanged() -> None:
    b = BABA(data=pd.DataFrame({"k": ["a", "b", "a"], "v": [1, 2, 1]}))
    issue = next(i for i in b.check_quality().issues if i.check == "duplicate_rows")
    assert issue.affected_count == 1
    assert issue.description == "1 row(s) (33.3%) exactly repeat an earlier row."


def test_bug008_no_duplicates_no_proposal() -> None:
    b = BABA(data=pd.DataFrame({"k": ["a", "a ", "b"]}))
    assert not any(i.check == "duplicate_rows" for i in b.check_quality().issues)


# --- BUG-009: booleans are not written into numeric columns -----------------------------


@pytest.mark.parametrize("value", [True, False, np.True_])
def test_bug009_bool_fill_into_numeric_column_is_rejected(value: object) -> None:
    b = BABA(data=pd.DataFrame({"c": [1.0, np.nan, 3.0]}))
    plan = CleaningPlan(
        [CleaningOperation("fill_value", ["c"], params={"value": value}, approved=True)]
    )
    result = b.clean(plan)
    assert result.records[0].status == "failed"
    assert np.isnan(b.data["c"].iloc[1])


def test_bug009_boolean_columns_keep_boolean_fills() -> None:
    b = BABA(data=pd.DataFrame({"f": [True, None, False, None]}))
    plan = CleaningPlan(
        [CleaningOperation("fill_value", ["f"], params={"value": False}, approved=True)]
    )
    b.clean(plan)
    assert b.data["f"].tolist() == [True, False, False, False]
    assert all(isinstance(v, (bool, np.bool_)) for v in b.data["f"])


def test_bug009_numbers_still_fill_numeric_columns() -> None:
    b = BABA(data=pd.DataFrame({"c": [1.0, np.nan, 3.0]}))
    plan = CleaningPlan(
        [CleaningOperation("fill_value", ["c"], params={"value": 0}, approved=True)]
    )
    b.clean(plan)
    assert b.data["c"].tolist() == [1.0, 0.0, 3.0]


# --- BUG-010: exact statistics for large int64 values -----------------------------------


def test_bug010_min_max_range_are_exact_above_2_to_53() -> None:
    stats = numeric_statistics(pd.Series([9007199254740993, 9007199254740995], dtype="int64"))
    assert stats.min == 9007199254740993 and isinstance(stats.min, int)
    assert stats.max == 9007199254740995
    assert stats.range == 2
    assert stats.median == 9007199254740994


def test_bug010_int64_boundaries() -> None:
    low, high = np.iinfo(np.int64).min, np.iinfo(np.int64).max
    stats = numeric_statistics(pd.Series([low, 0, high, high], dtype="int64"))
    assert stats.min == low and stats.max == high
    assert stats.range == high - low  # larger than int64 itself, still exact
    assert stats.mode == high and stats.mode_frequency == 2


def test_bug010_distinct_large_ids_are_not_merged_into_one_mode() -> None:
    stats = numeric_statistics(pd.Series([2**53, 2**53 + 1, 2**53 + 3], dtype="int64"))
    assert stats.mode is None  # three different IDs: no repeated value


def test_bug010_small_integers_and_floats_unchanged() -> None:
    stats = numeric_statistics(pd.Series([1, 2, 3, 4]))
    assert stats.min == 1.0 and stats.median == 2.5 and stats.mean == 2.5


# --- BUG-011: cleaning never empties the dataset ----------------------------------------


def test_bug011_safe_clean_keeps_an_all_empty_dataset() -> None:
    b = BABA(data=pd.DataFrame({"a": [None, None], "b": [np.nan, np.nan]}))
    result = b.clean()
    assert b.shape[1] == 2 and b.shape[0] >= 1  # never 0 x 0 (one repeated row may go)
    warnings = [w for r in result.records for w in r.warnings]
    assert any("none was removed" in w for w in warnings)
    assert all(r.status != "failed" for r in result.records)


def test_bug011_partially_empty_data_is_still_cleaned() -> None:
    b = BABA(data=pd.DataFrame({"a": [1, None, 3], "e": [None, None, None]}))
    b.clean()
    assert list(b.data.columns) == ["a"]


def test_bug011_an_approved_step_that_removes_every_row_is_refused() -> None:
    b = BABA(data=pd.DataFrame({"a": [1.0, np.nan], "b": [np.nan, 2.0]}))
    plan = CleaningPlan([CleaningOperation("drop_missing_rows", ["a", "b"], approved=True)])
    result = b.clean(plan)
    assert result.records[0].status == "failed"
    assert "would remove every row" in (result.records[0].error or "")
    assert b.shape == (2, 2)


# --- BUG-012: changelog release status --------------------------------------------------


def test_bug012_changelog_records_the_released_version() -> None:
    changelog = Path(__file__).resolve().parents[2] / "CHANGELOG.md"
    text = changelog.read_text(encoding="utf-8")
    section = text.split("\n## 0.8.9\n", 1)[1].split("\n## ", 1)[0]
    assert "Not yet released" not in section
    assert re.search(r"Release date: \d{1,2} \w+ \d{4}\.", section)


# --- BUG-014: missing-value bands follow the configuration ------------------------------


def test_bug014_default_bands_are_unchanged() -> None:
    bands = missing_distribution([0, 4.99, 5, 29.99, 30, 49.99, 50, 100], BABAConfig())
    assert bands == {"0%": 1, "0-5%": 1, "5-30%": 2, "30-50%": 2, ">=50%": 2}


def test_bug014_bands_use_configured_thresholds() -> None:
    config = BABAConfig(moderate_missing_threshold=20, high_missing_threshold=40)
    bands = missing_distribution([10, 19.9, 20, 39.9, 40, 45], config)
    assert bands == {"0%": 0, "0-5%": 0, "5-20%": 2, "20-40%": 2, ">=40%": 2}


def test_bug014_report_and_quality_agree() -> None:
    config = BABAConfig(moderate_missing_threshold=10, high_missing_threshold=20)
    df = pd.DataFrame({"a": [1.0] * 8 + [np.nan] * 2, "b": range(10)})  # 20% missing
    b = BABA(data=df, config=config)
    assert b.missing_values().distribution[">=20%"] == 1
    assert b.missing_values().columns[0].suggested_operation == "drop_columns"


# --- No scientific notation anywhere -----------------------------------------------------


@pytest.mark.parametrize(
    ("value", "text"),
    [(1e-07, "0.0000001"), (1.5e16, "15000000000000000"), (1234567.891, "1234567.891")],
)
def test_plain_float(value: float, text: str) -> None:
    assert plain_float(value) == text
    assert float(plain_float(value)) == value


def test_significant_never_uses_an_exponent() -> None:
    assert significant(1234567.0) == "1235000"
    assert significant(0.000012345) == "0.00001234"
    assert significant(None) == ""


def test_json_numbers_are_plain_and_parse_back() -> None:
    import json

    text = plain_json_numbers(json.dumps({"a": 1e-05, "b": "1e-05", "c": 1e16}))
    assert text == '{"a": 0.00001, "b": "1e-05", "c": 10000000000000000.0}'
    assert json.loads(text) == {"a": 1e-05, "b": "1e-05", "c": 1e16}


def test_csv_export_has_no_exponents(tmp_path: Path) -> None:
    out = tmp_path / "out.csv"
    df = pd.DataFrame({"tiny": [1e-07, -2.5e-08], "huge": [1.5e16, 2e20]})
    BABA(data=df).export(out)
    text = out.read_text(encoding="utf-8")
    assert not EXPONENT.search(text)
    assert pd.read_csv(out).equals(df)
    assert BABA(out).data.equals(df)  # Baba reads its own export back as the same floats


def test_report_and_plan_text_have_no_exponents(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"x": np.r_[rng.normal(0, 1e-6, 60), [5e-4]], "y": rng.normal(1e9, 1e7, 61)})
    b = BABA(data=df)
    plan_text = " ".join(op.rationale for op in b.suggest_cleaning().operations)
    assert not EXPONENT.search(plan_text)
    report = Path(b.generate_report(tmp_path / "r.html", include_charts=False))
    body = re.sub(
        r"<style.*?</style>|data:[^\"')]+", "", report.read_text(encoding="utf-8"), flags=re.S
    )
    assert not EXPONENT.search(body)
