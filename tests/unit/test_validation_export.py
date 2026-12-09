from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from baba import BABA, CleaningPlan, ExportError
from baba.history.operations import OperationRecord
from baba.io.exporter import export_dataframe, export_text
from baba.validation.checks import validate_cleaning


def test_validation_after_safe_cleaning(messy_df: pd.DataFrame) -> None:
    baba = BABA(data=messy_df)
    baba.clean()
    report = baba.validate()
    assert report.passed, report.checks_frame()
    comp = report.comparison.set_index("metric")
    assert comp.loc["Rows", "before"] == 63
    assert comp.loc["Rows", "after"] == 60  # 2 duplicates + 1 empty row
    assert comp.loc["Columns", "after"] == 8  # empty column removed
    assert comp.loc["Duplicate rows", "after"] == 0
    assert comp.loc["Empty rows", "after"] == 0
    assert comp.loc["Missing cells", "after"] < comp.loc["Missing cells", "before"]
    names = {c.name for c in report.checks}
    assert {
        "original_unchanged",
        "no_unexpected_row_loss",
        "no_unexpected_column_loss",
        "untouched_columns_unchanged",
        "operations_verified",
    } <= names


def test_validation_detects_unexplained_changes() -> None:
    original = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
    tampered = original.copy()
    tampered.loc[1, "b"] = "CHANGED"
    tampered = tampered.drop(index=2)
    report = validate_cleaning(original, tampered, [])
    failed = {c.name for c in report.failed_checks()}
    assert {"no_unexpected_row_loss", "untouched_columns_unchanged"} <= failed
    assert not report.passed
    report2 = validate_cleaning(original, original.drop(columns="b"), [])
    assert "no_unexpected_column_loss" in {c.name for c in report2.failed_checks()}
    assert not validate_cleaning(original, original, [], original_intact=False).passed


def test_validation_accepts_recorded_changes() -> None:
    original = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
    cleaned = original.drop(index=2).drop(columns="b")
    record = OperationRecord(
        "op",
        "custom",
        "custom",
        ["b"],
        {},
        "approval",
        "success",
        3,
        2,
        2,
        1,
        removed_rows=1,
        removed_columns=["b"],
    )
    assert validate_cleaning(original, cleaned, [record]).passed


def test_validation_warnings_for_imputation_and_types() -> None:
    df = pd.DataFrame(
        {
            "n": [1.0, 10.0, np.nan, np.nan, np.nan, 2.0, 30.0],
            "t": ["1", "2", "x", "4", "5", "6", "7"],
        }
    )
    baba = BABA(data=df)
    plan = CleaningPlan()
    plan.add("impute_mean", ["n"], approved=True)
    plan.add("convert_type", ["t"], approved=True, target="numeric", errors="coerce")
    baba.clean(plan)
    report = baba.validate()
    assert report.passed
    text = " ".join(report.warnings)
    assert "standard deviation" in text
    assert "changed type" in text
    assert "more missing" in text
    assert report.dtype_changes


def test_export_csv_xlsx_roundtrip(tmp_path: Path, messy_df: pd.DataFrame) -> None:
    csv = export_dataframe(messy_df, tmp_path / "out.csv")
    assert csv.rows == len(messy_df) and csv.format == "csv"
    back = pd.read_csv(tmp_path / "out.csv")
    assert back.shape == messy_df.shape
    xlsx = export_dataframe(messy_df, tmp_path / "out.xlsx")
    assert xlsx.format == "xlsx"
    assert pd.read_excel(tmp_path / "out.xlsx").shape == messy_df.shape


def test_export_timezone_warning(tmp_path: Path) -> None:
    df = pd.DataFrame({"t": pd.to_datetime(["2020-01-01"]).tz_localize("Europe/Paris")})
    result = export_dataframe(df, tmp_path / "tz.xlsx")
    assert result.warnings


def test_export_errors(tmp_path: Path) -> None:
    df = pd.DataFrame({"a": [1]})
    with pytest.raises(ExportError, match="does not exist"):
        export_dataframe(df, tmp_path / "nope" / "x.csv")
    with pytest.raises(ExportError, match="directory"):
        export_dataframe(df, tmp_path)
    with pytest.raises(ExportError, match="Unsupported"):
        export_dataframe(df, tmp_path / "x.json")
    with pytest.raises(ExportError):
        export_dataframe(df, "")
    existing = tmp_path / "exists.csv"
    existing.write_text("keep")
    with pytest.raises(ExportError, match="exists"):
        export_dataframe(df, existing, overwrite=False)
    assert existing.read_text() == "keep"
    with pytest.raises(ExportError, match="source"):
        export_dataframe(df, existing, protected=[str(existing)])


def test_export_permission_error_leaves_no_partial_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def deny(*_args: object, **_kwargs: object) -> None:
        raise PermissionError("denied")

    monkeypatch.setattr("os.replace", deny)
    with pytest.raises(ExportError, match="Permission denied"):
        export_text("hello", tmp_path / "r.html")
    assert list(tmp_path.iterdir()) == []


def test_engine_refuses_to_overwrite_source(messy_csv: Path) -> None:
    baba = BABA(messy_csv)
    before = messy_csv.read_bytes()
    with pytest.raises(ExportError, match="source"):
        baba.export(messy_csv)
    assert messy_csv.read_bytes() == before
