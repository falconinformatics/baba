"""0.6.9 security regressions: formula injection, HTML injection, resource limits, log hygiene."""

from __future__ import annotations

import sys
import zipfile
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

from baba import BABA, DataLoadError, ExportError
from baba.cleaning import CleaningPlan
from baba.exceptions import safe_error_text
from baba.io import exporter, reader
from baba.io.exporter import export_dataframe, is_formula_risk

PAYLOADS = [
    "=1+1",
    "+1+1",
    "-1+1",
    "@SUM(A1:A2)",
    '=HYPERLINK("http://example.invalid","x")',
    " =1+1",  # leading space
    "\t=1+1",  # leading tab
    "\r=1+1",  # leading carriage return
    "\u200b=1+1",  # zero-width space in front
    "\u00a0+1+1",  # non-breaking space in front
    "\u202e=1+1",  # right-to-left override in front
    "\u2066@x",  # bidi isolate in front
    "\u3000=1+1",  # ideographic space in front
    "\u180e-1+1",  # Mongolian vowel separator in front
    "\u2028=1+1",  # line separator in front
]
SAFE_TEXT = ["plain", "Zoë ☃ 日本語", "a=b", "email@example.com", "x-y", "", "-5", "+3.2", "-1e5"]


# --- is_formula_risk ---------------------------------------------------------------------


@pytest.mark.parametrize("value", PAYLOADS)
def test_dangerous_text_is_detected(value: str) -> None:
    assert is_formula_risk(value)


def test_nul_before_a_formula_is_detected_and_csv_is_protected(tmp_path: Path) -> None:
    # NUL can not be stored in XLSX at all (that raises a clear ExportError); in CSV it
    # must not hide a formula.
    assert is_formula_risk("\x00=1+1")
    target = tmp_path / "zero_byte.csv"
    frame = pd.DataFrame({"a": ["\x00=1+1"]})
    if sys.version_info < (3, 11):
        # The csv module of Python 3.10 cannot write NUL at all; Baba reports that clearly.
        with pytest.raises(ExportError, match="control characters"):
            export_dataframe(frame, target)
        assert not target.exists()
        assert not list(tmp_path.glob(".baba-*"))
        return
    export_dataframe(frame, target)
    assert target.read_text(encoding="utf-8").splitlines()[1].startswith("'")


@pytest.mark.parametrize("value", SAFE_TEXT)
def test_ordinary_text_and_numbers_as_text_are_not_flagged(value: str) -> None:
    assert not is_formula_risk(value)


@pytest.mark.parametrize("value", [-5, -2.5, 3, None, float("nan"), pd.Timestamp("2024-01-01")])
def test_non_text_is_never_flagged(value: object) -> None:
    assert not is_formula_risk(value)


# --- CSV ---------------------------------------------------------------------------------


# A bare carriage return is not quoted by older Python versions when the file uses LF line
# ends, and a reader then starts a new row at it, so it is checked in the raw file below.
READABLE = [p for p in PAYLOADS if "\r" not in p]


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "=bad_header": READABLE,
            "amount": [-1.5] * len(READABLE),
        }
    )


def test_csv_export_neutralises_formulas_in_values_and_headers(tmp_path: Path) -> None:
    b = BABA(data=_frame())
    result = b.export(tmp_path / "out.csv")
    written = pd.read_csv(tmp_path / "out.csv", keep_default_na=False, dtype=str)
    assert written.columns[0] == "'=bad_header"
    assert len(written) == len(READABLE)
    assert all(value.startswith("'") for value in written.iloc[:, 0])
    # the original text is intact after the apostrophe
    assert [v[1:] for v in written.iloc[:, 0]] == READABLE
    assert any("protected" in w for w in result.warnings)
    assert not any("1+1" in w for w in result.warnings)  # warnings never quote values


def test_csv_export_protects_a_value_that_starts_with_a_carriage_return(tmp_path: Path) -> None:
    export_dataframe(pd.DataFrame({"a": ["\r=1+1"]}), tmp_path / "cr.csv")
    assert b"'\r=1+1" in (tmp_path / "cr.csv").read_bytes()


def test_csv_export_keeps_negative_numbers_and_numeric_text(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {"n": [-1, -2.5, 3], "t": ["-5", "+3.2", "-1e5"], "u": ["Zoë", "日本語", "☃"]}
    )
    BABA(data=df).export(tmp_path / "out.csv")
    text = (tmp_path / "out.csv").read_text(encoding="utf-8")
    assert "'" not in text
    back = pd.read_csv(tmp_path / "out.csv", dtype=str)
    assert back["n"].tolist() == ["-1.0", "-2.5", "3.0"]
    assert back["t"].tolist() == ["-5", "+3.2", "-1e5"]
    assert back["u"].tolist() == ["Zoë", "日本語", "☃"]


def test_csv_protection_can_be_disabled(tmp_path: Path) -> None:
    df = pd.DataFrame({"a": ["=1+1"]})
    result = BABA(data=df).export(tmp_path / "raw.csv", protect_formulas=False)
    assert (tmp_path / "raw.csv").read_text(encoding="utf-8").splitlines()[1] == "=1+1"
    assert result.warnings == []


def test_csv_protection_handles_categorical_string_dtype_and_index(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "cat": pd.Categorical(["=a", "b", "=a"]),
            "s": pd.array(["@x", "y", None], dtype="string"),
        },
        index=["=idx", "ok", "-"],
    )
    export_dataframe(df, tmp_path / "t.csv", index=True)
    lines = (tmp_path / "t.csv").read_text(encoding="utf-8").splitlines()
    assert lines[1].startswith("'=idx,'=a,'@x")
    assert lines[3].startswith("'-,")  # a lone "-" is not a number


def test_caller_dataframe_is_not_modified_by_protection(tmp_path: Path) -> None:
    df = pd.DataFrame({"=h": ["=1+1"]})
    before = df.copy(deep=True)
    export_dataframe(df, tmp_path / "x.csv")
    export_dataframe(df, tmp_path / "x.xlsx")
    pd.testing.assert_frame_equal(df, before)


def test_cleaning_log_export_is_protected(tmp_path: Path) -> None:
    b = BABA(data=pd.DataFrame({"a": [" x", "y"]}))
    plan = CleaningPlan()
    plan.add("trim_whitespace", ["a"])
    b.clean(plan)
    b.export_cleaning_log(tmp_path / "log.csv")
    assert (tmp_path / "log.csv").exists()


# --- XLSX --------------------------------------------------------------------------------


def test_xlsx_export_stores_formula_text_as_strings(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "=bad_header": PAYLOADS,
            "amount": [-1.5] * len(PAYLOADS),
            "when": pd.to_datetime(["2024-01-02"] * len(PAYLOADS)),
        }
    )
    result = BABA(data=df).export(tmp_path / "out.xlsx")
    sheet = load_workbook(tmp_path / "out.xlsx").active
    header = sheet.cell(row=1, column=1)
    assert header.value == "=bad_header" and header.data_type == "s" and header.quotePrefix
    for row, payload in enumerate(PAYLOADS, start=2):
        cell = sheet.cell(row=row, column=1)
        assert cell.data_type == "s", payload  # never "f" (formula)
        # the text is kept exactly (XML itself turns a carriage return into a line feed)
        assert cell.value == payload.replace("\r", "\n")
        assert cell.quotePrefix
    amount = sheet.cell(row=2, column=2)
    assert amount.value == -1.5 and amount.data_type == "n"
    assert sheet.cell(row=2, column=3).is_date
    assert any("protected" in w for w in result.warnings)


def test_xlsx_formula_protection_can_be_disabled(tmp_path: Path) -> None:
    df = pd.DataFrame({"a": ["=1+1"]})
    BABA(data=df).export(tmp_path / "raw.xlsx", protect_formulas=False)
    assert load_workbook(tmp_path / "raw.xlsx").active["A2"].data_type == "f"


def test_xlsx_negative_numbers_and_unicode_are_unchanged(tmp_path: Path) -> None:
    df = pd.DataFrame({"n": [-1, -2.5], "u": ["日本語", "Zoë"]})
    result = BABA(data=df).export(tmp_path / "ok.xlsx")
    sheet = load_workbook(tmp_path / "ok.xlsx").active
    assert [sheet["A2"].value, sheet["A3"].value] == [-1, -2.5]
    assert [sheet["B2"].value, sheet["B3"].value] == ["日本語", "Zoë"]
    assert result.warnings == []


def test_xlsx_with_index_protects_labels(tmp_path: Path) -> None:
    df = pd.DataFrame({"a": [1, 2]}, index=["=x", "y"])
    export_dataframe(df, tmp_path / "i.xlsx", index=True)
    sheet = load_workbook(tmp_path / "i.xlsx").active
    assert sheet["A2"].data_type == "s" and sheet["A2"].value == "=x"


def test_xlsx_control_characters_give_a_clear_error_without_leaking_values(
    tmp_path: Path,
) -> None:
    df = pd.DataFrame({"a": ["secret\x00value"]})
    with pytest.raises(ExportError) as caught:
        BABA(data=df).export(tmp_path / "bad.xlsx")
    assert "secret" not in str(caught.value)
    assert "Remove invisible characters" in str(caught.value)
    assert not (tmp_path / "bad.xlsx").exists()
    assert not list(tmp_path.glob(".baba-*"))  # no temporary file left behind
    # ... and the documented remedy works
    b = BABA(data=df)
    b.clean()
    b.export(tmp_path / "good.xlsx")
    assert load_workbook(tmp_path / "good.xlsx").active["A2"].value == "secretvalue"


def test_invalid_sheet_name_is_an_export_error(tmp_path: Path) -> None:
    with pytest.raises(ExportError):
        export_dataframe(pd.DataFrame({"a": [1]}), tmp_path / "s.xlsx", sheet_name="a/b")


# --- HTML report -------------------------------------------------------------------------

EVIL = [
    "<script>alert(1)</script>",
    '"><img src=x onerror=alert(1)>',
    "<svg onload=alert(1)><circle/></svg>",
    "<a href='javascript:alert(1)'>x</a>",
    "</td></tr></table><script>bad()</script>",
]


class _Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []
        self.attrs: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        self.attrs.extend((name, value or "") for name, value in attrs)


def _parse(html: str) -> _Tags:
    parser = _Tags()
    parser.feed(html)
    return parser


def test_html_report_escapes_column_names_values_and_title(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            EVIL[0]: EVIL * 4,
            EVIL[1]: [1.0, 2.0, 3.0, 4.0, 5.0] * 4,
            EVIL[2]: ["a", "b", "c", "d", None] * 4,
            "plain": range(20),
        }
    )
    b = BABA(data=df)
    b.clean()
    path = Path(b.generate_report(tmp_path / "r.html", title=EVIL[2]))
    html = path.read_text(encoding="utf-8")
    parsed = _parse(html)
    baseline = _parse(_benign_report(tmp_path))
    assert "script" not in parsed.tags
    assert set(parsed.tags) <= set(baseline.tags) | {"img", "span"}
    names = {name for name, _ in parsed.attrs}
    assert not {n for n in names if n.startswith("on")}
    assert not [v for _, v in parsed.attrs if "javascript:" in v.lower()]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html  # shown, as text
    assert "<script" not in html.lower()


def _benign_report(tmp_path: Path) -> str:
    b = BABA(data=pd.DataFrame({"a": [1.0, 2.0, 3.0, 4.0, None] * 4, "b": list("abcde") * 4}))
    b.clean()
    return Path(b.generate_report(tmp_path / "benign.html")).read_text(encoding="utf-8")


def test_html_report_contains_no_script_or_external_resources(tmp_path: Path) -> None:
    html = _benign_report(tmp_path)
    assert "<script" not in html.lower()
    assert "http://" not in html.lower().replace("http://www.w3.org/2000/svg", "")
    assert "https://" not in html.lower()


# --- XLSX archives (ZIP bombs) -----------------------------------------------------------


def _fake_xlsx(path: Path, member_size: int) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/worksheets/sheet1.xml", b"0" * member_size)
    return path


def test_highly_compressed_workbook_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reader, "_RATIO_CHECK_FROM_BYTES", 1024)
    path = _fake_xlsx(tmp_path / "bomb.xlsx", 5_000_000)
    with pytest.raises(DataLoadError, match="ZIP bomb"):
        reader.read_excel(path)
    with pytest.raises(DataLoadError):
        reader.list_sheets(path)


def test_oversized_workbook_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reader, "MAX_XLSX_UNCOMPRESSED_BYTES", 1000)
    path = _fake_xlsx(tmp_path / "big.xlsx", 5_000)
    with pytest.raises(DataLoadError, match="safety limit"):
        reader.read_excel(path)


def test_normal_workbook_passes_the_archive_check(messy_xlsx: Path) -> None:
    df, _ = reader.read_excel(messy_xlsx)
    assert len(df) > 0


# --- logs and messages never carry cell values -------------------------------------------


def test_foreign_error_messages_are_scrubbed() -> None:
    text = safe_error_text(ValueError("Unable to parse string 'SECRET-123' at position 0"))
    assert "SECRET" not in text and text.startswith("ValueError:")
    assert len(safe_error_text(ValueError("x" * 5000))) <= 300


def test_baba_error_messages_keep_column_names() -> None:
    from baba import ColumnNotFoundError

    assert "'age'" in safe_error_text(ColumnNotFoundError(["age"]))


def test_failed_operation_record_does_not_quote_cell_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baba.cleaning.base import OPERATIONS

    spec = OPERATIONS["trim_whitespace"]

    def boom(df: pd.DataFrame, columns: list[str] | None = None) -> object:
        raise ValueError("cannot handle 'TOP-SECRET-CELL'")

    import dataclasses

    monkeypatch.setitem(OPERATIONS, "trim_whitespace", dataclasses.replace(spec, func=boom))
    b = BABA(data=pd.DataFrame({"a": ["TOP-SECRET-CELL", "y"]}))
    plan = CleaningPlan()
    plan.add("trim_whitespace", ["a"])
    result = b.clean(plan)
    assert result.failed and "TOP-SECRET-CELL" not in (result.failed[0].error or "")
    assert "TOP-SECRET-CELL" not in b.history.to_frame().to_csv()


def test_baba_does_not_use_the_logging_module_or_the_network() -> None:
    root = Path(exporter.__file__).resolve().parents[1]
    forbidden = (
        "import logging",
        "import socket",
        "import urllib",
        "import requests",
        "import http",
    )
    for source in root.rglob("*.py"):
        text = source.read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, f"{needle!r} in {source.relative_to(root)}"


# --- temporary files and overwrite protection --------------------------------------------


def test_failed_write_leaves_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(self: pd.DataFrame, *args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(pd.DataFrame, "to_csv", explode)
    with pytest.raises(ExportError):
        export_dataframe(pd.DataFrame({"a": [1]}), tmp_path / "x.csv")
    assert list(tmp_path.iterdir()) == []


def test_source_file_is_still_protected(tmp_path: Path) -> None:
    source = tmp_path / "data.csv"
    pd.DataFrame({"a": [1, 2]}).to_csv(source, index=False)
    b = BABA(source)
    with pytest.raises(ExportError, match="source dataset"):
        b.export(source)
    assert source.read_text(encoding="utf-8").startswith("a")


def test_failed_export_over_a_read_only_file_cleans_up_and_raises_export_error(
    tmp_path: Path,
) -> None:
    """The temporary file inherits the read-only mode; deleting it must still work."""
    import os
    import stat

    if os.name != "nt":
        pytest.skip("on POSIX a read-only file is replaced, so there is no failure to test")
    target = tmp_path / "locked.csv"
    target.write_text("KEEP", encoding="utf-8")
    os.chmod(target, stat.S_IREAD)
    try:
        with pytest.raises(ExportError):
            export_dataframe(pd.DataFrame({"a": [1]}), target)
    finally:
        os.chmod(target, stat.S_IWRITE | stat.S_IREAD)
    assert target.read_text(encoding="utf-8") == "KEEP"
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".baba")] == []
