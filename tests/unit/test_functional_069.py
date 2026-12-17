"""0.6.9 functional regressions (one block per item of the tester audit)."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import zipfile
from pathlib import Path

import matplotlib
import matplotlib.text
import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook

from baba import (
    BABA,
    BABAConfig,
    BABAError,
    CleaningError,
    CleaningPlan,
    ColumnNotFoundError,
    DataLoadError,
    EmptyDatasetError,
    __version__,
    list_sheets,
)
from baba._json import dumps as json_dumps
from baba.exceptions import ConfigurationError, OperationNotFoundError
from baba.io.reader import read_csv, read_excel, sheet_states

# --- 1. invalid BABAConfig values and types -----------------------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("numeric_text_threshold", 1.5),
        ("numeric_text_threshold", 0),
        ("date_text_threshold", -0.1),
        ("high_missing_threshold", 150),
        ("moderate_missing_threshold", 0),
        ("iqr_multiplier", -1),
        ("zscore_threshold", 0),
        ("strong_correlation", 2),
        ("high_cardinality_ratio", 0),
        ("top_categories", 0),
        ("top_categories", 2.5),
        ("top_categories", True),
        ("max_plot_columns", "30"),
        ("scatter_sample_size", -5),
        ("histogram_max_bins", 0),
        ("random_seed", -1),
        ("min_obs_std", 1),
        ("iqr_multiplier", float("nan")),
        ("iqr_multiplier", float("inf")),
        ("iqr_multiplier", None),
        ("extra", []),
    ],
)
def test_invalid_config_values_raise_a_clear_error(field: str, value: object) -> None:
    with pytest.raises(ConfigurationError) as caught:
        BABAConfig(**{field: value})
    assert field in str(caught.value)
    assert isinstance(caught.value, BABAError) and isinstance(caught.value, ValueError)


def test_inconsistent_missing_thresholds_are_rejected() -> None:
    with pytest.raises(ConfigurationError, match="moderate_missing_threshold"):
        BABAConfig(moderate_missing_threshold=60, high_missing_threshold=40)


def test_all_problems_are_reported_together() -> None:
    with pytest.raises(ConfigurationError) as caught:
        BABAConfig(top_categories=0, iqr_multiplier=-1)
    assert "top_categories" in str(caught.value) and "iqr_multiplier" in str(caught.value)


def test_valid_and_default_configs_are_accepted() -> None:
    assert BABAConfig().to_dict()["numeric_text_threshold"] == 0.95
    assert BABAConfig(high_missing_threshold=40, top_categories=5, random_seed=np.int64(3))
    assert BABAConfig(iqr_multiplier=np.float32(2.0))


# --- 2. invalid configuration object types ------------------------------------------------


@pytest.mark.parametrize("config", [{"top_categories": 5}, "default", 5, object()])
def test_config_of_the_wrong_type_is_rejected(config: object) -> None:
    with pytest.raises(ConfigurationError, match="BABAConfig instance"):
        BABA(data=pd.DataFrame({"a": [1, 2]}), config=config)  # type: ignore[arg-type]


def test_none_config_means_defaults() -> None:
    assert BABA(data=pd.DataFrame({"a": [1, 2]}), config=None).config == BABAConfig()


# --- 3. exceptions inside the BABAError hierarchy -----------------------------------------


def test_invalid_options_raise_baba_errors() -> None:
    b = BABA(data=pd.DataFrame({"a": [1.0, 2.0, 3.0, 4.0]}))
    with pytest.raises(BABAError):
        b.correlations("kendall")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="method"):  # still a ValueError for old callers
        b.outliers("mad")  # type: ignore[arg-type]
    with pytest.raises(BABAError):
        b.plot("pie", "a")  # type: ignore[arg-type]
    with pytest.raises(BABAError):
        b.clean("not a plan")  # type: ignore[arg-type]
    with pytest.raises(BABAError):
        b.preview(which="both")  # type: ignore[arg-type]


def test_plan_errors_are_baba_errors() -> None:
    plan = CleaningPlan()
    with pytest.raises(OperationNotFoundError) as caught:
        plan.approve("op-9999")
    assert isinstance(caught.value, (CleaningError, KeyError))  # KeyError kept for compatibility
    assert "op-9999" in str(caught.value) and not str(caught.value).startswith('"')
    for bad in (
        "not json",
        "[]",
        '{"operations": 5}',
        '{"operations": [5]}',
        '{"operations": [{}]}',
    ):
        with pytest.raises(CleaningError):
            CleaningPlan.from_json(bad)


def test_unreadable_inputs_are_data_load_errors(tmp_path: Path) -> None:
    with pytest.raises(DataLoadError):
        BABA(tmp_path)  # a directory
    with pytest.raises(DataLoadError):
        BABA(tmp_path / "missing.csv")
    with pytest.raises(DataLoadError):
        BABA(42)  # type: ignore[arg-type]


# --- 4. successful, failed and skipped (no-op) operations ---------------------------------


def test_noop_operation_is_skipped_not_successful() -> None:
    b = BABA(data=pd.DataFrame({"a": ["x", "y"], "n": [1.0, 2.0]}))
    plan = CleaningPlan()
    plan.add("trim_whitespace", ["a"])  # nothing to trim
    plan.add("drop_columns", ["a"], approved=True)  # does something
    result = b.clean(plan)
    assert [r.status for r in result.records] == ["skipped", "success"]
    assert len(result.no_change) == 1 and len(result.succeeded) == 1 and result.ok
    summary = result.summary()
    assert summary["succeeded"] == 1 and summary["no_change"] == 1 and summary["failed"] == 0
    log = b.history.to_frame()
    assert list(log["status"]) == ["skipped", "success"]
    assert b.validate().passed  # a no-op explains no change and is not a failure


def test_failed_operation_is_still_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    df = pd.DataFrame({"a": ["x", "y"]})
    plan = CleaningPlan()
    plan.add("convert_type", ["a"], target="numeric", approved=True)  # cannot convert
    result = BABA(data=df).clean(plan)
    assert [r.status for r in result.records] == ["failed"]


def test_outlier_treatment_that_skips_every_column_is_not_a_success() -> None:
    b = BABA(data=pd.DataFrame({"n": [1.0, 2.0, 3.0]}))  # too few values for bounds
    plan = CleaningPlan()
    plan.add("treat_outliers", ["n"], approved=True)
    assert b.clean(plan).records[0].status == "skipped"


# --- 5. parameters and column names validated before anything runs ------------------------


def test_unknown_parameter_is_rejected_when_added() -> None:
    with pytest.raises(CleaningError, match="no parameter"):
        CleaningPlan().add("impute_median", ["a"], foo=1)


@pytest.mark.parametrize(
    ("operation", "params"),
    [
        ("standardize_case", {"case": "shout"}),
        ("drop_duplicates_by_keys", {"keep": "middle"}),
        ("convert_type", {"target": "complex"}),
        ("convert_type", {"target": "numeric", "errors": "ignore"}),
        ("parse_dates", {"errors": "maybe"}),
        ("treat_outliers", {"method": "mad"}),
        ("treat_outliers", {"action": "explode"}),
    ],
)
def test_parameter_values_are_checked_early(operation: str, params: dict) -> None:
    with pytest.raises(CleaningError, match="must be one of"):
        CleaningPlan().add(operation, ["a"], **params)


def test_plan_with_unknown_column_changes_nothing() -> None:
    b = BABA(data=pd.DataFrame({"a": ["  x", "y"], "b": [1.0, None]}))
    plan = CleaningPlan()
    plan.add("trim_whitespace", ["a"])
    plan.add("impute_mean", ["nope"], approved=True)
    with pytest.raises(ColumnNotFoundError, match="nope"):
        b.clean(plan)
    assert b.data["a"].tolist() == ["  x", "y"]  # the first operation did not run either
    assert len(b.history) == 0 and b.version == 0


def test_unapproved_operations_are_not_validated_until_approved() -> None:
    b = BABA(data=pd.DataFrame({"a": [1.0, None]}))
    plan = CleaningPlan()
    plan.add("impute_mean", ["missing_col"])  # not approved
    assert b.clean(plan).skipped  # skipped, not an error
    plan.approve(plan.operations[0].op_id)
    with pytest.raises(ColumnNotFoundError):
        b.clean(plan)


def test_non_text_column_list_is_rejected() -> None:
    with pytest.raises(CleaningError, match="column names"):
        CleaningPlan().add("trim_whitespace", [1, 2])  # type: ignore[list-item]


# --- 6. CSV files that start with sep=; ---------------------------------------------------


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"])
def test_sep_directive_is_a_delimiter_not_data(tmp_path: Path, newline: str, bom: bytes) -> None:
    path = tmp_path / "excel.csv"
    path.write_bytes(bom + newline.join(["sep=;", "a;b", "1;2", "3;4", ""]).encode())
    df, info = read_csv(path)
    assert list(df.columns) == ["a", "b"] and df["b"].tolist() == [2, 4]
    assert info.delimiter == ";" and not info.skipped_lines
    assert any("sep=;" in w for w in info.warnings)
    assert BABA(path).shape == (2, 2)


def test_sep_directive_with_other_delimiters_and_explicit_override(tmp_path: Path) -> None:
    tab = tmp_path / "t.csv"
    tab.write_text("sep=\t\na\tb\n1\t2\n", encoding="utf-8")
    assert read_csv(tab)[1].delimiter == "\t"
    pipe = tmp_path / "p.csv"
    pipe.write_text("sep=;\na|b\n1|2\n", encoding="utf-8")
    df, info = read_csv(pipe, delimiter="|")
    assert list(df.columns) == ["a", "b"] and any("requested" in w for w in info.warnings)


def test_file_with_only_a_sep_line_is_empty(tmp_path: Path) -> None:
    path = tmp_path / "only.csv"
    path.write_text("sep=;\n", encoding="utf-8")
    with pytest.raises(EmptyDatasetError):
        read_csv(path)


def test_a_data_column_literally_named_sep_is_not_mistaken_for_a_directive(
    tmp_path: Path,
) -> None:
    path = tmp_path / "sepcol.csv"
    path.write_text("sep=1,b\n1,2\n", encoding="utf-8")  # not "sep=<one char>" on its own line
    df, _ = read_csv(path)
    assert list(df.columns) == ["sep=1", "b"]


# --- 7. hidden Excel worksheets -----------------------------------------------------------


def _workbook(path: Path, states: dict[str, str]) -> Path:
    book = Workbook()
    book.remove(book.active)
    for name, state in states.items():
        sheet = book.create_sheet(name)
        sheet.append(["k", "v"])
        sheet.append([name, 1])
        # openpyxl (like Excel) refuses to save a workbook with no visible sheet
        sheet.sheet_state = state if "visible" in states.values() else "visible"
    book.save(path)
    if "visible" not in states.values():
        _hide_all_sheets(path)
    return path


def _hide_all_sheets(path: Path) -> None:
    """Rewrite the workbook XML so that every sheet is hidden (a file Excel would not write)."""
    rewritten = path.with_suffix(".tmp")
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(rewritten, "w") as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "xl/workbook.xml":
                data = data.replace(b'state="visible"', b'state="hidden"')
            dst.writestr(item, data)
    rewritten.replace(path)


def test_hidden_first_sheet_is_not_loaded_by_default(tmp_path: Path) -> None:
    path = _workbook(tmp_path / "h.xlsx", {"secret": "hidden", "public": "visible"})
    df, info = read_excel(path)
    assert info.sheet_name == "public" and df["k"].tolist() == ["public"]
    assert info.hidden_sheets == ["secret"]
    assert any("hidden" in w and "secret" in w for w in info.warnings)
    assert list_sheets(path) == ["secret", "public"]
    assert list_sheets(path, include_hidden=False) == ["public"]
    assert sheet_states(path) == {"secret": "hidden", "public": "visible"}


def test_hidden_sheet_loads_when_selected_deliberately_with_a_warning(tmp_path: Path) -> None:
    path = _workbook(tmp_path / "h.xlsx", {"secret": "veryHidden", "public": "visible"})
    for choice in ("secret", 0):
        df, info = read_excel(path, sheet=choice)
        assert info.sheet_name == "secret" and df["k"].tolist() == ["secret"]
        assert any("hidden" in w and "selected" in w for w in info.warnings)


def test_workbook_with_only_hidden_sheets_requires_a_choice(tmp_path: Path) -> None:
    path = _workbook(tmp_path / "h.xlsx", {"a": "hidden", "b": "hidden"})
    with pytest.raises(DataLoadError, match="hidden"):
        read_excel(path)
    assert read_excel(path, sheet="b")[1].sheet_name == "b"


def test_workbook_without_hidden_sheets_is_unchanged(messy_xlsx: Path) -> None:
    _, info = read_excel(messy_xlsx)
    assert info.hidden_sheets == [] and not any("hidden" in w for w in info.warnings)


# --- 8. invisible and control characters --------------------------------------------------

INVISIBLE_SAMPLES = {
    "zero width space": "a\u200bb",
    "left-to-right mark": "a\u200eb",
    "right-to-left override": "a\u202eb",
    "bidi isolate": "a\u2066b\u2069",
    "word joiner": "a\u2060b",
    "soft hyphen": "a\u00adb",
    "byte order mark": "a\ufeffb",
    "null byte": "a\x00b",
    "escape": "a\x1bb",
    "delete": "a\x7fb",
    "C1 control": "a\x85b",
    "unicode tag": "a\U000e0041b",
}


@pytest.mark.parametrize("sample", INVISIBLE_SAMPLES.values(), ids=INVISIBLE_SAMPLES.keys())
def test_invisible_characters_are_detected_and_removed(sample: str) -> None:
    b = BABA(data=pd.DataFrame({"t": [sample, "ab", "ab", "ok"]}))
    assert any(i.check == "invisible_characters" for i in b.check_quality().issues)
    b.clean()
    assert b.data["t"].iloc[0] == "ab"


def test_zero_width_joiners_are_kept_and_not_reported() -> None:
    # BUG-002 (0.8.9 audit): ZWJ/ZWNJ are part of Persian, Arabic and Indic spelling and
    # of emoji sequences, so the safe clean keeps them (this sample used to be removed).
    b = BABA(data=pd.DataFrame({"t": ["a\u200db", "a\u200cb", "ab", "ok"]}))
    assert not any(i.check == "invisible_characters" for i in b.check_quality().issues)
    b.clean()
    assert b.data["t"].tolist()[:2] == ["a\u200db", "a\u200cb"]


def test_special_spaces_become_plain_spaces_and_text_is_preserved() -> None:
    values = ["a\u00a0b", "a\u2003b", "a\u3000b", "a\u202fb", "a\u2028b", "Zoë 日本語 ☃", "a\tb\nc"]
    b = BABA(data=pd.DataFrame({"t": values}))
    b.clean()
    assert b.data["t"].tolist() == ["a b"] * 5 + ["Zoë 日本語 ☃", "a\tb\nc"]


def test_cleaning_agrees_with_the_quality_check() -> None:
    b = BABA(data=pd.DataFrame({"t": ["a\u200eb", "a\u00a0b", "plain", "ünï"] * 3}))
    b.clean()
    assert not any(i.check == "invisible_characters" for i in b.check_quality().issues)


# --- 9. font warnings ---------------------------------------------------------------------


def test_title_weight_follows_the_installed_font(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    from baba.eda import visualization as viz

    assert viz._pick_title_weight("No Such Font Family") == "bold"
    assert viz.TITLE_WEIGHT in ("semibold", "bold")
    # DejaVu Sans (the Linux default) has no semibold: charts must not ask for it, because
    # Matplotlib would log "findfont: Failed to find font weight semibold".
    assert viz._pick_title_weight("DejaVu Sans") == "bold"
    monkeypatch.setattr(viz, "FONT_FAMILY", "DejaVu Sans")
    monkeypatch.setattr(viz, "TITLE_WEIGHT", viz._pick_title_weight("DejaVu Sans"))
    with caplog.at_level(logging.WARNING, logger="matplotlib.font_manager"):
        fig = viz.histogram(pd.Series([1.0, 2.0, 3.0, 9.0], name="x"))
        viz.figure_to_base64(fig)
    assert not [r for r in caplog.records if "Failed to find" in r.getMessage()]


def test_genuine_plotting_errors_are_not_hidden() -> None:
    from baba.eda import visualization as viz

    with pytest.raises(Exception, match="boom"):
        fig = viz.histogram(pd.Series([1.0, 2.0, 3.0], name="x"))
        fig.savefig = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))  # type: ignore[method-assign]
        viz.figure_to_base64(fig)


# --- 10. corrupted Excel files and empty datasets -----------------------------------------


def test_corrupted_workbooks_raise_data_load_error(tmp_path: Path) -> None:
    good = _workbook(tmp_path / "good.xlsx", {"s": "visible"})
    payload = good.read_bytes()
    cases = {
        "garbage.xlsx": b"this is not a zip file",
        "truncated.xlsx": payload[: len(payload) // 2],
        "zeros.xlsx": b"\x00" * 2048,
        "oldxls.xlsx": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600,
    }
    for name, content in cases.items():
        path = tmp_path / name
        path.write_bytes(content)
        with pytest.raises(DataLoadError):
            BABA(path)
        with pytest.raises(DataLoadError):
            list_sheets(path)
    broken = tmp_path / "brokenparts.xlsx"
    with zipfile.ZipFile(good) as src, zipfile.ZipFile(broken, "w") as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if "sheet1" in item.filename or "workbook.xml" in item.filename:
                data = b"<not-xml"
            dst.writestr(item, data)
    with pytest.raises(DataLoadError):
        BABA(broken)


def test_empty_inputs_raise_empty_dataset_errors(tmp_path: Path) -> None:
    (tmp_path / "zero.csv").write_bytes(b"")
    (tmp_path / "blank.csv").write_text("\n\n  \n", encoding="utf-8")
    (tmp_path / "header.csv").write_text("a,b,c\n", encoding="utf-8")
    for name in ("zero.csv", "blank.csv", "header.csv"):
        with pytest.raises(EmptyDatasetError):
            BABA(tmp_path / name)
    for frame in (pd.DataFrame(), pd.DataFrame({"a": []}), pd.DataFrame(index=[1, 2])):
        with pytest.raises(EmptyDatasetError):
            BABA(data=frame)
    book = Workbook()
    book.save(tmp_path / "empty.xlsx")
    with pytest.raises(EmptyDatasetError):
        BABA(tmp_path / "empty.xlsx")
    headers_only = Workbook()
    headers_only.active.append(["a", "b"])
    headers_only.save(tmp_path / "headers.xlsx")
    with pytest.raises(EmptyDatasetError):
        BABA(tmp_path / "headers.xlsx")


# --- 11. duplicate columns and Unicode datasets -------------------------------------------


def test_duplicate_column_names_are_made_unique_everywhere(tmp_path: Path) -> None:
    frame = pd.DataFrame([[1, 2, 3], [4, 5, 6]], columns=["a", "a", "a"])
    b = BABA(data=frame)
    assert b.columns == ["a", "a_2", "a_3"]
    csv_path = tmp_path / "dup.csv"
    csv_path.write_text("x,x,y\n1,2,3\n4,5,6\n", encoding="utf-8")
    assert BABA(csv_path).columns == ["x", "x_2", "y"]
    book = Workbook()
    book.active.append(["x", "x", "x_2"])
    book.active.append([1, 2, 3])
    book.save(tmp_path / "dup.xlsx")
    columns = BABA(tmp_path / "dup.xlsx").columns
    assert len(set(columns)) == 3


@pytest.mark.filterwarnings("ignore:Glyph .* missing from font")  # depends on installed fonts
def test_unicode_dataset_full_workflow(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "名前": ["太郎", "花子", "太郎", "Zoë", "😀 emoji", "Ünïcödé", "مرحبا", "עברית"] * 3,
            "città": ["Zürich", "São Paulo", "München", "Kraków", None, "İstanbul", "Łódź", "Ñ"]
            * 3,
            "значение": np.arange(24, dtype=float),
        }
    )
    csv_path = tmp_path / "u.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8")
    b = BABA(csv_path)
    assert b.columns == ["名前", "città", "значение"]
    b.analyze()
    b.clean()
    assert b.validate().passed
    b.plot("bar", "名前").savefig(tmp_path / "bar.png")
    b.plot("histogram", "значение").savefig(tmp_path / "hist.png")
    b.export(tmp_path / "o.csv")
    b.export(tmp_path / "o.xlsx")
    log = b.export_cleaning_log(tmp_path / "log.csv")
    report = Path(b.generate_report(tmp_path / "r.html")).read_text(encoding="utf-8")
    assert "名前" in report and "значение" in report and log.rows >= 0
    again = pd.read_csv(tmp_path / "o.csv")
    assert again["名前"].tolist()[:3] == ["太郎", "花子", "太郎"]
    assert pd.read_excel(tmp_path / "o.xlsx")["città"].iloc[0] == "Zürich"


def test_non_utf8_encodings_are_detected(tmp_path: Path) -> None:
    path = tmp_path / "latin.csv"
    path.write_bytes("nom;ville\nRené;Zürich\nJosé;München\n".encode("cp1252"))
    df, info = read_csv(path)
    assert df["ville"].tolist() == ["Zürich", "München"] and info.encoding == "cp1252"
    utf16 = tmp_path / "u16.csv"
    utf16.write_text("a,b\n日本,2\n", encoding="utf-16")
    assert read_csv(utf16)[0]["a"].tolist() == ["日本"]


# --- 12. constant-value and single-record charts ------------------------------------------

KINDS = ("histogram", "boxplot", "bar", "scatter", "correlation", "missing", "missing_matrix")


def _draw(b: BABA, kind: str) -> None:
    fig = b.plot(kind, "x", y="y") if kind == "scatter" else b.plot(kind, "x")
    from baba.eda.visualization import figure_to_base64

    assert figure_to_base64(fig)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize(
    "frame",
    [
        pd.DataFrame({"x": [5.0] * 10, "y": [1.0] * 10}),  # constant
        pd.DataFrame({"x": [5.0], "y": [1.0]}),  # a single record
        pd.DataFrame({"x": [5.0, np.nan], "y": [np.nan, 1.0]}),  # no complete pair
        pd.DataFrame({"x": [np.nan] * 4, "y": [np.nan] * 4}),  # all missing
        pd.DataFrame({"x": ["a"] * 4, "y": ["b"] * 4}),  # constant text
        pd.DataFrame({"x": [1.0, 2.0], "y": [3.0, 4.0]}),  # two records
    ],
    ids=["constant", "single", "no-pair", "all-missing", "text", "two"],
)
def test_charts_never_fail_on_degenerate_data(kind: str, frame: pd.DataFrame) -> None:
    if frame["x"].isna().all() and kind in {"missing_matrix"}:
        pass
    b = BABA(data=frame, config=BABAConfig())
    _draw(b, kind)


def test_report_for_a_single_record_and_a_constant_dataset(tmp_path: Path) -> None:
    for name, frame in {
        "single": pd.DataFrame({"x": [1.0], "t": ["a"]}),
        "constant": pd.DataFrame({"x": [2.0] * 6, "t": ["a"] * 6}),
    }.items():
        b = BABA(data=frame)
        b.clean()
        assert Path(b.generate_report(tmp_path / f"{name}.html")).stat().st_size > 0


# --- 13. malformed CSV: skipped lines are reported ----------------------------------------


def test_skipped_lines_are_counted_and_located(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("a,b\n1,2\n3,4,5\n6,7\n8,9,10,11\n12,13\n", encoding="utf-8")
    df, info = read_csv(path, on_bad_lines="skip")
    assert len(df) == 3 and info.skipped_lines == 2
    text = " ".join(info.warnings)
    assert "2 malformed line(s)" in text and "3, 5" in text
    assert "SECRET" not in text
    assert BABA(path, on_bad_lines="skip").metadata()["skipped_lines"] == 2


def test_malformed_lines_are_refused_by_default(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("a,b\n1,2\n3,4,5\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="on_bad_lines"):
        read_csv(path)


def test_skipped_lines_are_counted_in_a_large_file(tmp_path: Path) -> None:
    bad = set(range(5, 20_000, 997))
    lines = ["a,b,c"] + [f"{i},x,y,extra" if i in bad else f"{i},x,y" for i in range(1, 20_001)]
    path = tmp_path / "big.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    df, info = read_csv(path, on_bad_lines="skip")
    assert info.skipped_lines == len(bad) and len(df) == 20_000 - len(bad)


def test_sep_directive_and_bad_lines_report_file_line_numbers(tmp_path: Path) -> None:
    path = tmp_path / "both.csv"
    path.write_text("sep=;\na;b\n1;2\n3;4;5\n6;7\n", encoding="utf-8")
    df, info = read_csv(path, on_bad_lines="skip")
    assert len(df) == 2 and info.skipped_lines == 1


# --- 14. JSON with NumPy and pandas values ------------------------------------------------


def test_json_helper_handles_numpy_and_pandas_values() -> None:
    value = {
        "i": np.int64(3),
        "f": np.float32(1.5),
        "nan": float("nan"),
        "inf": np.inf,
        "b": np.bool_(True),
        "ts": pd.Timestamp("2024-05-06 07:08:09"),
        "nat": pd.NaT,
        "na": pd.NA,
        "arr": np.arange(3),
        "ser": pd.Series([1, 2]),
        "td": pd.Timedelta("1D"),
        "set": {2, 1},
        "path": Path("a/b"),
        np.int64(7): "key",
    }
    loaded = json.loads(json_dumps(value))
    assert loaded["i"] == 3 and isinstance(loaded["i"], int)
    assert loaded["f"] == 1.5 and loaded["nan"] is None and loaded["inf"] is None
    assert loaded["b"] is True and loaded["ts"] == "2024-05-06T07:08:09"
    assert loaded["nat"] is None and loaded["na"] is None
    assert loaded["arr"] == [0, 1, 2] and loaded["ser"] == [1, 2]
    assert loaded["set"] == [1, 2] and loaded["7"] == "key"


def test_plan_and_history_json_keep_numpy_parameters_as_numbers(tmp_path: Path) -> None:
    b = BABA(data=pd.DataFrame({"n": [1.0, None, 3.0]}))
    plan = CleaningPlan()
    plan.add("fill_value", ["n"], value=np.float64(2.5), approved=True)
    again = CleaningPlan.from_json(plan.to_json())
    assert again.operations[0].params["value"] == 2.5
    b.clean(plan)
    assert json.loads(json.dumps(b.history.to_dict()))[0]["params"]["value"] == 2.5
    b.export_cleaning_log(tmp_path / "log.csv")
    assert "2.5" in (tmp_path / "log.csv").read_text(encoding="utf-8")


def test_plan_to_json_round_trips_the_suggested_plan(messy_df: pd.DataFrame) -> None:
    plan = BABA(data=messy_df).suggest_cleaning()
    again = CleaningPlan.from_json(plan.to_json())
    assert [o.operation for o in again] == [o.operation for o in plan]


# --- 15. baba --version -------------------------------------------------------------------


def test_version_option_prints_the_version_and_exits(capsys: pytest.CaptureFixture[str]) -> None:
    from baba.gui.main import main

    with pytest.raises(SystemExit) as caught:
        main(["--version"])
    assert caught.value.code == 0
    assert capsys.readouterr().out.strip() == f"baba {__version__}"


def test_version_option_from_the_command_line() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "baba", "--version"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0 and result.stdout.strip() == f"baba {__version__}"
    assert "PySide6" not in result.stderr  # no GUI start-up, no Qt output


# --- encoding handling (independent audit) ------------------------------------------------


def test_unknown_encoding_is_a_data_load_error(tmp_path: Path) -> None:
    target = tmp_path / "a.csv"
    target.write_text("a\n1\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="Unknown encoding"):
        BABA(target, encoding="no-such-encoding")


@pytest.mark.parametrize("codec", ["utf-16-le", "utf-16-be"])
def test_utf16_without_a_bom_is_decoded(tmp_path: Path, codec: str) -> None:
    target = tmp_path / "u16.csv"
    target.write_bytes("name,city\nZoë,Köln\nAna,Oslo\n".encode(codec))
    engine = BABA(target)
    assert engine.columns == ["name", "city"]
    assert engine.data["name"].tolist() == ["Zoë", "Ana"]


def test_binary_file_named_csv_is_refused(tmp_path: Path) -> None:
    target = tmp_path / "binary.csv"
    target.write_bytes(bytes(range(256)) * 16)
    with pytest.raises(DataLoadError, match="control bytes"):
        BABA(target)


def test_a_few_stray_nul_bytes_load_with_a_warning(tmp_path: Path) -> None:
    # 0.6.2 loaded such a file; refusing it would be a regression.
    target = tmp_path / "stray.csv"
    target.write_bytes(b"a,b\n1,2\x00\n3,4\n")
    engine = BABA(target)
    assert engine.shape == (2, 2)
    assert any("NUL byte" in w for w in engine.source_info.warnings)


def test_non_utf8_fallback_warns_that_characters_may_look_wrong(tmp_path: Path) -> None:
    target = tmp_path / "latin.csv"
    target.write_bytes("name,city\nJosé,München\n".encode("latin-1"))
    engine = BABA(target)
    assert engine.data["city"].tolist() == ["München"]
    assert any("not valid UTF-8" in w for w in engine.source_info.warnings)
    explicit = BABA(target, encoding="latin-1")
    assert not any("not valid UTF-8" in w for w in explicit.source_info.warnings)


# --- BABAConfig reaches the cleaning operations (independent audit) -----------------------


def _outlier_frame() -> pd.DataFrame:
    # 0..19 plus one value that is outside 1.5 x IQR but inside 6 x IQR.
    return pd.DataFrame({"x": [float(v) for v in range(20)] + [40.0]})


def _treat(engine: BABA, action: str = "clip") -> None:
    plan = CleaningPlan()
    plan.add("treat_outliers", ["x"], method="iqr", action=action, approved=True)
    engine.clean(plan)


def test_treat_outliers_uses_the_engine_iqr_multiplier() -> None:
    default = BABA(data=_outlier_frame())
    _treat(default)
    assert default.data["x"].max() < 40.0  # the default 1.5 x IQR clips the value

    wide = BABA(data=_outlier_frame(), config=BABAConfig(iqr_multiplier=6.0))
    _treat(wide)
    assert wide.data["x"].max() == 40.0  # 6 x IQR keeps it: same bounds as the detection
    assert wide.history.records[-1].status == "skipped"


def test_treat_outliers_uses_the_engine_zscore_threshold() -> None:
    frame = pd.DataFrame({"x": [10.0] * 30 + [11.0] * 30 + [30.0]})
    strict = BABA(data=frame, config=BABAConfig(zscore_threshold=3.0))
    relaxed = BABA(data=frame, config=BABAConfig(zscore_threshold=20.0))
    for engine in (strict, relaxed):
        plan = CleaningPlan()
        plan.add("treat_outliers", ["x"], method="zscore", action="set_missing", approved=True)
        engine.clean(plan)
    assert strict.data["x"].isna().sum() == 1
    assert relaxed.data["x"].isna().sum() == 0


def test_parse_dates_uses_the_engine_date_threshold() -> None:
    frame = pd.DataFrame({"d": ["2024-01-15", "2024-02-20", "2024-03-25", "oops"]})
    plan = CleaningPlan()
    plan.add("parse_dates", ["d"], errors="coerce", approved=True)
    strict = BABA(data=frame, config=BABAConfig(date_text_threshold=1.0))
    result = strict.clean(plan)
    assert result.failed  # 3 of 4 values parse: below a 100% threshold, so the format is unknown
    relaxed = BABA(data=frame, config=BABAConfig(date_text_threshold=0.5))
    assert relaxed.clean(plan).ok
    assert str(relaxed.data["d"].dtype).startswith("datetime64")


def test_config_is_not_a_plan_parameter() -> None:
    plan = CleaningPlan()
    with pytest.raises(CleaningError):
        plan.add("treat_outliers", ["x"], config=BABAConfig(), approved=True)


def test_plan_add_rejects_columns_of_the_wrong_type() -> None:
    plan = CleaningPlan()
    for bad in (5, 2.5, {"a": 1}, object()):
        with pytest.raises(CleaningError, match="columns must be"):
            plan.add("trim_whitespace", bad)  # type: ignore[arg-type]
    plan.add("trim_whitespace", ("a", "b"))  # a tuple of names is fine
    assert plan.operations[-1].columns == ["a", "b"]


# --- data text in charts is never Matplotlib math markup (independent audit) ---------------

_MATH_NAMES = ["$x$", "$\\frac{1}$", "$\\badcommand$", "price ($)", "$5-$10"]


@pytest.mark.parametrize("name", _MATH_NAMES)
def test_column_names_that_look_like_math_markup_chart_and_report(
    name: str, tmp_path: Path
) -> None:
    rng = np.random.default_rng(0)
    frame = pd.DataFrame(
        {name: rng.normal(size=30), "other": rng.normal(size=30), "cat": ["$5-$10", "$x$"] * 15}
    )
    engine = BABA(data=frame)
    for kind, column, y in [
        ("histogram", name, None),
        ("boxplot", name, None),
        ("scatter", name, "other"),
        ("bar", "cat", None),
        ("correlation", None, None),
        ("missing", None, None),
        ("missing_matrix", None, None),
    ]:
        fig = engine.plot(kind, column, y=y)  # type: ignore[arg-type]
        fig.savefig(tmp_path / f"{kind}.png")  # drawing must not raise
        risky = [
            t.get_text()
            for t in fig.findobj(matplotlib.text.Text)
            if "$" in t.get_text() and t.get_parse_math()
        ]
        assert not risky, (kind, risky)
    engine.generate_report(tmp_path / "report.html")
