"""Import and export behaviour: encodings, delimiters, headers, malformed and hostile files,
Excel workbooks, round trips, formula protection and source protection."""

from __future__ import annotations

import os
import stat
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook

from baba import (
    BABA,
    DataLoadError,
    EmptyDatasetError,
    ExportError,
    UnsupportedFormatError,
    list_sheets,
)
from baba.io import exporter
from baba.io.reader import read_csv, read_excel, sheet_states

# ---------------------------------------------------------------------------
# CSV reading
# ---------------------------------------------------------------------------

TEXT = "name,city,amount\nAnn,Zürich,1.5\nBjörn,São Paulo,2\nÇelik,Москва,3\n"


@pytest.mark.parametrize(
    "encoding, expected",
    [
        ("utf-8", "utf-8"),
        ("utf-8-sig", "utf-8-sig"),
        ("utf-16", "utf-16"),
        ("utf-16-le", "utf-16-le"),  # no BOM
    ],
)
def test_unicode_encodings_detected(tmp_path, encoding, expected):
    p = tmp_path / "u.csv"
    p.write_bytes(TEXT.encode(encoding))
    b = BABA(p)
    assert b.source_info.encoding == expected
    assert b.columns == ["name", "city", "amount"]
    assert b.data["city"].tolist() == ["Zürich", "São Paulo", "Москва"]


def test_cp1252_fallback_warns(tmp_path):
    p = tmp_path / "w.csv"
    p.write_bytes("name,price\nCafé,€5\n".encode("cp1252"))
    b = BABA(p)
    assert b.source_info.encoding == "cp1252"
    assert b.data.loc[0, "name"] == "Café" and b.data.loc[0, "price"] == "€5"
    assert any("not valid UTF-8" in w for w in b.source_info.warnings)


@pytest.mark.parametrize("sep", [",", ";", "\t", "|"])
def test_delimiters_sniffed(tmp_path, sep):
    p = tmp_path / "d.csv"
    p.write_text(sep.join(["a", "b", "c"]) + "\n" + sep.join(["1", "x y", "3"]) + "\n" * 1)
    b = BABA(p)
    assert b.source_info.delimiter == sep
    assert b.shape == (1, 3)


def test_excel_sep_directive(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("sep=;\na;b\n1,5;2\n")
    b = BABA(p)
    assert b.columns == ["a", "b"]
    assert b.data.loc[0, "a"] == "1,5"
    assert any("sep=" in w for w in b.source_info.warnings)


def test_quoted_newlines_and_delimiters_preserved(tmp_path):
    p = tmp_path / "q.csv"
    p.write_text('id,text\n1,"line one\nline two"\n2,"a, b, ""c"""\n', newline="")
    b = BABA(p)
    assert b.data["text"].tolist() == ["line one\nline two", 'a, b, "c"']


def test_numeric_first_row_is_treated_as_data(tmp_path):
    p = tmp_path / "n.csv"
    p.write_text("1,2,3\n4,5,6\n")
    b = BABA(p)
    assert b.columns == ["column_1", "column_2", "column_3"]
    assert b.shape == (2, 3)


def test_numeric_header_names_are_lost_in_auto_mode(tmp_path):
    """Year columns such as 2023,2024 are a legitimate header; auto mode reads them as data."""
    p = tmp_path / "years.csv"
    p.write_text("2023,2024\n10,20\n30,40\n")
    b = BABA(p)
    assert b.shape == (3, 2)  # header became a data row (documented behaviour)
    assert any("No header row" in w for w in b.source_info.warnings)
    assert BABA(p, header="first_row").columns == ["2023", "2024"]


def test_leading_zero_codes_survive_csv_load(tmp_path):
    """ZIP codes / account numbers: '00123' must not silently become 123."""
    p = tmp_path / "zip.csv"
    p.write_text("zip,name\n00123,a\n04567,b\n10001,c\n")
    b = BABA(p)
    assert b.data["zip"].tolist() == ["00123", "04567", "10001"]


def test_integer_ids_with_a_gap_are_exported_unchanged(tmp_path):
    """Found in the real GUI: customer_id 1000 was written back as '1000.0'
    because one ID was missing (pandas widens the column to float64)."""
    p = tmp_path / "ids.csv"
    p.write_text("customer_id,name\n1000,a\n,b\n1002,c\n")
    out = tmp_path / "out.csv"
    BABA(p).export(out)
    assert out.read_text(encoding="utf-8-sig").splitlines()[1].split(",")[0] == "1000"


def test_duplicate_and_blank_headers_renamed(tmp_path):
    p = tmp_path / "h.csv"
    p.write_text("a,a,,b,a_2\n1,2,3,4,5\n")
    b = BABA(p)
    assert b.columns == ["a", "a_3", "unnamed_3", "b", "a_2"]
    assert len(b.source_info.warnings) >= 2


def test_malformed_rows_error_then_skip(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("a,b\n1,2\n3,4,5\n6,7\n")
    with pytest.raises(DataLoadError, match="Malformed"):
        BABA(p)
    b = BABA(p, on_bad_lines="skip")
    assert b.shape == (2, 2) and b.source_info.skipped_lines == 1


def test_first_data_row_wider_than_header_refused(tmp_path):
    p = tmp_path / "wide.csv"
    p.write_text("a,b\n1,2,3\n")
    with pytest.raises(DataLoadError):
        BABA(p)


def test_unclosed_quote(tmp_path):
    p = tmp_path / "uq.csv"
    p.write_text('a,b\n1,"open\n2,3\n')
    with pytest.raises(DataLoadError, match="quot"):
        BABA(p)


@pytest.mark.parametrize(
    "content, exc",
    [
        (b"", EmptyDatasetError),
        (b"   \n\n  \n", EmptyDatasetError),
        (b"a,b,c\n", EmptyDatasetError),
        (bytes(range(256)) * 50, DataLoadError),
    ],
)
def test_empty_and_binary_files(tmp_path, content, exc):
    p = tmp_path / "e.csv"
    p.write_bytes(content)
    with pytest.raises(exc):
        BABA(p)


def test_png_renamed_to_csv_refused(tmp_path):
    src = Path(__file__).resolve().parents[2] / "src" / "baba" / "assets" / "baba-icon.png"
    p = tmp_path / "image.csv"
    p.write_bytes(src.read_bytes())
    with pytest.raises(DataLoadError):
        BABA(p)


@pytest.mark.parametrize("name", ["x.json", "x.xls", "x.parquet", "noext"])
def test_unsupported_extensions(tmp_path, name):
    p = tmp_path / name
    p.write_text("a,b\n1,2\n")
    with pytest.raises(UnsupportedFormatError):
        BABA(p)


def test_missing_path_directory_and_bad_types(tmp_path):
    with pytest.raises(DataLoadError, match="not found"):
        BABA(tmp_path / "nope.csv")
    with pytest.raises(DataLoadError, match="Not a file"):
        BABA(tmp_path)
    with pytest.raises(DataLoadError):
        BABA(12345)  # type: ignore[arg-type]
    with pytest.raises(DataLoadError, match="Unsupported CSV option"):
        BABA(_csv(tmp_path), sheet="x")
    with pytest.raises(DataLoadError, match="Unknown encoding"):
        BABA(_csv(tmp_path), encoding="no-such-codec")


def _csv(tmp_path: Path) -> Path:
    p = tmp_path / "ok.csv"
    p.write_text("a,b\n1,2\n")
    return p


def test_na_values_and_nrows(tmp_path):
    p = tmp_path / "na.csv"
    p.write_text("a,b\n1,MISSING\n2,x\n3,y\n")
    b = BABA(p, na_values=["MISSING"], nrows=2)
    assert b.shape == (2, 2) and b.data["b"].isna().sum() == 1


def test_nul_bytes_warned(tmp_path):
    p = tmp_path / "nulbytes.csv"
    p.write_bytes(b"a,b\nx\x00y,1\n")
    b = BABA(p)
    assert any("NUL" in w for w in b.source_info.warnings)


# ---------------------------------------------------------------------------
# Excel reading
# ---------------------------------------------------------------------------


def _workbook(path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "First"
    ws.append(["name", "when", "amount"])
    ws.append(["a", pd.Timestamp("2024-02-29").to_pydatetime(), 1.25])
    ws.append(["b", pd.Timestamp("2024-03-01").to_pydatetime(), 2])
    ws2 = wb.create_sheet("Second")
    ws2.append(["k"])
    ws2.append([1])
    ws3 = wb.create_sheet("Secret")
    ws3.sheet_state = "hidden"
    ws3.append(["s"])
    ws3.append(["hidden"])
    wb.save(path)
    return path


def test_excel_sheets_hidden_and_dates(tmp_path):
    p = _workbook(tmp_path / "w.xlsx")
    assert list_sheets(p) == ["First", "Second", "Secret"]
    assert list_sheets(p, include_hidden=False) == ["First", "Second"]
    assert sheet_states(p)["Secret"] == "hidden"
    b = BABA(p)
    assert b.source_info.sheet_name == "First"
    assert pd.api.types.is_datetime64_any_dtype(b.data["when"])
    assert b.data["amount"].tolist() == [1.25, 2.0]
    assert any("hidden" in w for w in b.source_info.warnings)
    assert BABA(p, sheet=1).columns == ["k"]
    assert BABA(p, sheet="Secret").data.iloc[0, 0] == "hidden"
    with pytest.raises(DataLoadError):
        BABA(p, sheet=7)
    with pytest.raises(DataLoadError):
        BABA(p, sheet="Nope")


def test_excel_formulas_without_cached_values(tmp_path):
    """Workbooks written by scripts (openpyxl, pandas) store formulas without cached results.

    Baba reads cached values only, so such cells arrive as missing. A user should at least
    be told that formulas were not evaluated.
    """
    p = tmp_path / "f.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["a", "b", "total"])
    for i in range(1, 6):
        ws.append([i, i * 2, f"=A{i + 1}+B{i + 1}"])
    wb.save(p)
    b = BABA(p)
    total = b.data["total"]
    if total.isna().all():
        assert any("formula" in w.lower() for w in b.source_info.warnings), (
            "formula cells were loaded as missing values without any warning"
        )


@pytest.mark.parametrize(
    "payload",
    [b"not a zip at all", b"PK\x03\x04" + b"\x00" * 100],
)
def test_corrupted_xlsx(tmp_path, payload):
    p = tmp_path / "bad.xlsx"
    p.write_bytes(payload)
    with pytest.raises(DataLoadError):
        BABA(p)
    with pytest.raises(DataLoadError):
        list_sheets(p)


def test_truncated_xlsx(tmp_path):
    good = _workbook(tmp_path / "g.xlsx").read_bytes()
    p = tmp_path / "t.xlsx"
    p.write_bytes(good[: len(good) // 2])
    with pytest.raises(DataLoadError):
        BABA(p)


def test_zip_bomb_guard(tmp_path, monkeypatch):
    p = _workbook(tmp_path / "z.xlsx")
    from baba.io import reader

    monkeypatch.setattr(reader, "MAX_XLSX_UNCOMPRESSED_BYTES", 10)
    with pytest.raises(DataLoadError, match="safety limit"):
        BABA(p)


def test_zip_without_workbook(tmp_path):
    p = tmp_path / "z.xlsx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("hello.txt", "hi")
    with pytest.raises(DataLoadError):
        BABA(p)


def test_header_only_sheet(tmp_path):
    p = tmp_path / "h.xlsx"
    wb = Workbook()
    wb.active.append(["a", "b"])
    wb.save(p)
    with pytest.raises(EmptyDatasetError):
        BABA(p)


def test_read_excel_rejects_csv(tmp_path):
    with pytest.raises(UnsupportedFormatError):
        read_excel(_csv(tmp_path))


# ---------------------------------------------------------------------------
# Export and round trips
# ---------------------------------------------------------------------------


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id": [1, 2, 3],
            "name": ["Zoë", "=HYPERLINK(\"http://x\")", "-5"],
            "amount": [-1.5, 0.0, 1e-7],
            "when": pd.to_datetime(["2024-01-01", "2024-06-30", None]),
            "uni": ["日本語", "emoji 👨‍👩‍👧", "tab\tinside"],
        }
    )


def test_csv_round_trip_with_formula_protection(tmp_path):
    b = BABA(data=_frame())
    r = b.export(tmp_path / "o.csv")
    assert r.rows == 3 and r.columns == 5
    assert any("protected" in w for w in r.warnings)
    back = pd.read_csv(tmp_path / "o.csv", dtype=str, keep_default_na=False)
    assert back.loc[1, "name"].startswith("'=HYPERLINK")
    assert back.loc[2, "name"] == "-5"  # a plain negative number is not altered
    assert back.loc[0, "name"] == "Zoë"
    assert back["uni"].tolist() == _frame()["uni"].tolist()
    reopened = BABA(tmp_path / "o.csv")
    assert reopened.shape == (3, 5)


def test_csv_export_without_protection_is_exact(tmp_path):
    b = BABA(data=_frame())
    b.export(tmp_path / "raw.csv", protect_formulas=False)
    back = pd.read_csv(tmp_path / "raw.csv", dtype=str, keep_default_na=False)
    assert back.loc[1, "name"] == '=HYPERLINK("http://x")'


def test_xlsx_round_trip_formula_stored_as_text(tmp_path):
    b = BABA(data=_frame())
    b.export(tmp_path / "o.xlsx")
    wb = load_workbook(tmp_path / "o.xlsx")
    ws = wb.active
    cell = ws.cell(row=3, column=2)
    assert cell.data_type == "s" and cell.value == '=HYPERLINK("http://x")'
    assert cell.quotePrefix
    back = BABA(tmp_path / "o.xlsx")
    assert back.data["name"].tolist() == _frame()["name"].tolist()
    assert back.data["amount"].tolist() == [-1.5, 0.0, 1e-7]
    assert pd.api.types.is_datetime64_any_dtype(back.data["when"])


def test_export_refuses_source_file_including_case_variant(tmp_path):
    src = _csv(tmp_path)
    b = BABA(src)
    with pytest.raises(ExportError, match="source"):
        b.export(src)
    if os.name == "nt":
        with pytest.raises(ExportError, match="source"):
            b.export(tmp_path / "OK.CSV")
        with pytest.raises(ExportError, match="source"):
            b.generate_report(tmp_path / "OK.csv")
    assert src.read_text() == "a,b\n1,2\n"


def test_export_errors(tmp_path):
    b = BABA(data=_frame())
    with pytest.raises(ExportError):
        b.export(tmp_path / "missing_dir" / "x.csv")
    with pytest.raises(ExportError):
        b.export(tmp_path)
    with pytest.raises(ExportError):
        b.export(tmp_path / "x.parquet")
    with pytest.raises(ExportError):
        b.export("")
    (tmp_path / "exists.csv").write_text("keep")
    with pytest.raises(ExportError, match="exists"):
        b.export(tmp_path / "exists.csv", overwrite=False)
    assert (tmp_path / "exists.csv").read_text() == "keep"


def test_export_to_read_only_file_fails_cleanly(tmp_path):
    target = tmp_path / "ro.csv"
    target.write_text("old")
    os.chmod(target, stat.S_IREAD)
    try:
        with pytest.raises(ExportError):
            BABA(data=_frame()).export(target)
        assert target.read_text() == "old"
        leftovers = [p.name for p in tmp_path.iterdir() if p.name.startswith(".baba-")]
        assert leftovers == []
    finally:
        os.chmod(target, stat.S_IREAD | stat.S_IWRITE)


def test_excel_limits_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(exporter, "EXCEL_MAX_ROWS", 3)
    with pytest.raises(ExportError, match="Excel"):
        BABA(data=pd.DataFrame({"a": range(5)})).export(tmp_path / "big.xlsx")
    assert not (tmp_path / "big.xlsx").exists()


def test_timezone_aware_dates_to_excel(tmp_path):
    df = pd.DataFrame({"t": pd.to_datetime(["2024-01-01 10:00"]).tz_localize("Asia/Kolkata")})
    r = BABA(data=df).export(tmp_path / "tz.xlsx")
    assert any("time zone" in w for w in r.warnings)
    back = pd.read_excel(tmp_path / "tz.xlsx")
    assert back.loc[0, "t"] == pd.Timestamp("2024-01-01 04:30")


def test_control_characters_xlsx_export_error_message(tmp_path):
    df = pd.DataFrame({"a": ["ok", "bell\x07char"]})
    with pytest.raises(ExportError, match="invisible"):
        BABA(data=df).export(tmp_path / "c.xlsx")
    assert not (tmp_path / "c.xlsx").exists()


def test_nul_removed_from_csv_export(tmp_path):
    df = pd.DataFrame({"a": ["x\x00y", "\x00=1+1"]})
    r = BABA(data=df).export(tmp_path / "n.csv")
    raw = (tmp_path / "n.csv").read_bytes()
    assert b"\x00" not in raw
    assert any("NUL" in w for w in r.warnings)
    assert "'=1+1" in raw.decode()


def test_cleaning_log_export_and_reopen(tmp_path):
    b = BABA(data=pd.DataFrame({"a": [" x", "x", None], "b": [1, 1, 2]}))
    b.clean()
    r = b.export_cleaning_log(tmp_path / "log.csv")
    log = pd.read_csv(tmp_path / "log.csv")
    assert r.rows == len(b.history) == len(log)
    assert set(log["status"]) <= {"success", "skipped", "failed"}


def test_large_wide_csv_round_trip(tmp_path, rng):
    df = pd.DataFrame(rng.normal(size=(2000, 300)), columns=[f"c{i}" for i in range(300)])
    p = tmp_path / "wide.csv"
    df.to_csv(p, index=False)
    b = BABA(p)
    assert b.shape == (2000, 300)
    b.export(tmp_path / "wide_out.csv")
    back = pd.read_csv(tmp_path / "wide_out.csv")
    np.testing.assert_allclose(back.to_numpy(), df.to_numpy(), rtol=0, atol=0)
