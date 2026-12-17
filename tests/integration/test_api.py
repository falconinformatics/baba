"""The full workflow through the public API (no GUI imports)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

import baba as baba_pkg
from baba import BABA, BABAError, CleaningPlan, ColumnNotFoundError


def test_core_import_does_not_load_qt_or_matplotlib() -> None:
    code = (
        "import sys, baba; from baba import BABA; "
        "assert not any(m.startswith('PySide6') for m in sys.modules), 'Qt imported'; "
        "assert 'matplotlib' not in sys.modules, 'matplotlib imported'; "
        "assert 'scipy' not in sys.modules, 'scipy imported'"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
    assert hasattr(baba_pkg, "__version__")
    assert baba_pkg.__version__ == "0.8.91"


def test_constructor_validation(messy_df: pd.DataFrame, messy_csv: Path) -> None:
    with pytest.raises(BABAError):
        BABA()
    with pytest.raises(BABAError):
        BABA(messy_csv, data=messy_df)
    assert BABA(messy_df).shape == messy_df.shape  # positional DataFrame works too


def test_csv_workflow(messy_csv: Path, tmp_path: Path) -> None:
    baba = BABA(messy_csv)
    overview = baba.overview()
    assert (overview.rows, overview.columns) == (63, 9)
    profile = baba.profile()
    assert profile["age"].numeric is not None
    eda = baba.analyze()
    assert set(eda.correlations) == {"pearson", "spearman"}
    assert set(eda.outliers) == {"iqr", "zscore"}
    assert eda.to_dict()["overview"]["rows"] == 63
    missing = baba.missing_values()
    assert missing.total_missing > 0
    quality = baba.check_quality()
    assert len(quality) > 5

    plan = baba.suggest_cleaning()
    assert plan.safe_operations and plan.approval_operations
    assert all(op.approved for op in plan.safe_operations)
    assert not any(op.approved for op in plan.approval_operations)

    result = baba.clean()  # safe only
    assert result.ok
    assert all(r.category == "safe" for r in result.records)
    assert baba.shape == (60, 8)
    assert baba.original.shape == (63, 9)

    validation = baba.validate()
    assert validation.passed

    data = baba.export(tmp_path / "cleaned_dataset.csv")
    assert Path(data.path).exists() and pd.read_csv(data.path).shape == (60, 8)
    xlsx = baba.export(tmp_path / "cleaned_dataset.xlsx")
    assert pd.read_excel(xlsx.path).shape == (60, 8)
    log = baba.export_cleaning_log(tmp_path / "cleaning_log.csv")
    assert len(pd.read_csv(log.path)) == len(baba.history)
    report = baba.generate_report(tmp_path / "eda_report.html")
    html = Path(report).read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>")
    for heading in (
        "Dataset overview",
        "Column-level profiling",
        "Missing-value analysis",
        "Duplicate analysis",
        "Data quality findings",
        "Statistical summary",
        "Visualizations",
        "Outlier analysis",
        "Cleaning recommendations",
        "Cleaning operations performed",
        "Before-and-after comparison",
        "Validation results",
        "data:image/png;base64",
    ):
        assert heading in html, heading
    assert "http://" not in html and "https://" not in html  # fully self-contained


def test_xlsx_workflow(messy_xlsx: Path, tmp_path: Path) -> None:
    baba = BABA(messy_xlsx, sheet="customers")
    assert baba.source_info.sheet_name == "customers"
    baba.clean()
    assert baba.validate().passed
    assert Path(baba.generate_report(tmp_path / "r.html", include_charts=False)).exists()


def test_approval_workflow_and_reset(messy_df: pd.DataFrame) -> None:
    baba = BABA(data=messy_df)
    plan = baba.suggest_cleaning()
    impute = next(op for op in plan if op.operation == "impute_median" and op.columns == ["age"])
    result = baba.clean(plan)
    assert baba.data["age"].isna().sum() > 0  # unapproved -> not applied
    assert impute in result.skipped
    plan2 = CleaningPlan()
    plan2.add("impute_median", ["age"]).approve()
    baba.clean(plan2)
    assert baba.data["age"].isna().sum() == 0
    assert baba.validate().passed
    assert len(baba.history) == len(result.records) + 1
    baba.reset()
    assert len(baba.history) == 0
    pd.testing.assert_frame_equal(baba.data, baba.original)


def test_caching_and_invalidation(messy_df: pd.DataFrame) -> None:
    baba = BABA(data=messy_df)
    first = baba.overview()
    assert baba.overview() is first
    baba.clean()
    assert baba.overview() is not first
    assert baba.overview("original").rows == 63


def test_plots_via_api(messy_df: pd.DataFrame) -> None:
    baba = BABA(data=messy_df)
    for kind, col in (("histogram", "age"), ("boxplot", "income"), ("bar", "city")):
        assert baba.plot(kind, col).axes  # type: ignore[arg-type]
    assert baba.plot("scatter", "age", y="income").axes
    assert baba.plot("correlation").axes
    assert baba.plot("missing").axes
    with pytest.raises(ColumnNotFoundError):
        baba.plot("histogram", "nope")
    with pytest.raises(BABAError):
        baba.plot("scatter", "age")


def test_preview_metadata_repr(messy_csv: Path) -> None:
    baba = BABA(messy_csv)
    assert len(baba.preview(5)) == 5
    assert baba.metadata()["original_shape"] == [63, 9]
    assert "messy.csv" in repr(baba)
    with pytest.raises(BABAError):
        baba.overview("other")  # type: ignore[arg-type]
