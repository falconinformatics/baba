from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from baba import BABA, DataLoadError, EmptyDatasetError, UnsupportedFormatError, list_sheets
from baba.io.reader import (
    detect_delimiter,
    detect_encoding,
    load_dataset,
    normalize_column_names,
    prepare_dataframe,
    read_csv,
    read_excel,
)


def test_valid_csv(messy_csv: Path, messy_df: pd.DataFrame) -> None:
    df, info = read_csv(messy_csv)
    assert df.shape == messy_df.shape
    assert info.delimiter == ","
    assert info.encoding in ("utf-8", "utf-8-sig")
    assert info.has_header


def test_semicolon_delimiter_detected(tmp_path: Path) -> None:
    path = tmp_path / "semi.csv"
    path.write_text("a;b;c\n1;2;3\n4;5;6\n", encoding="utf-8")
    df, info = read_csv(path)
    assert info.delimiter == ";"
    assert list(df.columns) == ["a", "b", "c"]
    assert df["b"].tolist() == [2, 5]


def test_tab_delimiter_and_explicit_override(tmp_path: Path) -> None:
    path = tmp_path / "tab.tsv"
    path.write_text("a\tb\n1\t2\n", encoding="utf-8")
    assert read_csv(path)[1].delimiter == "\t"
    df, _ = read_csv(path, delimiter="\t")
    assert df.shape == (1, 2)


def test_cp1252_encoding_detected(tmp_path: Path) -> None:
    path = tmp_path / "latin.csv"
    path.write_bytes("name,city\nJosé,Málaga\n".encode("cp1252"))
    df, info = read_csv(path)
    assert info.encoding == "cp1252"
    assert df.loc[0, "name"] == "José"


def test_explicit_wrong_encoding_raises(tmp_path: Path) -> None:
    path = tmp_path / "latin.csv"
    path.write_bytes("name\nJosé\n".encode("cp1252"))
    with pytest.raises(DataLoadError):
        read_csv(path, encoding="utf-8")


def test_utf8_bom(tmp_path: Path) -> None:
    path = tmp_path / "bom.csv"
    path.write_bytes("﻿a,b\n1,2\n".encode())
    df, info = read_csv(path)
    assert info.encoding == "utf-8-sig"
    assert list(df.columns) == ["a", "b"]


def test_detect_helpers() -> None:
    assert detect_encoding(b"abc") == "utf-8"
    assert detect_encoding("é".encode("cp1252")) == "cp1252"
    assert detect_delimiter("a|b|c\n1|2|3\n") == "|"
    assert detect_delimiter("") == ","


def test_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "empty.csv"
    path.write_text("")
    with pytest.raises(EmptyDatasetError):
        read_csv(path)
    path.write_text("   \n\n")
    with pytest.raises(EmptyDatasetError):
        read_csv(path)


def test_header_only_file(tmp_path: Path) -> None:
    path = tmp_path / "header.csv"
    path.write_text("a,b,c\n")
    with pytest.raises(EmptyDatasetError, match="no data rows"):
        read_csv(path)


def test_malformed_csv_refused_then_skipped(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("a,b\n1,2\n3,4,5,6\n7,8\n")
    with pytest.raises(DataLoadError, match="Malformed CSV"):
        read_csv(path)
    df, info = read_csv(path, on_bad_lines="skip")
    assert len(df) == 2
    assert info.skipped_lines == 1
    assert any("skipped" in w for w in info.warnings)
    first_row_long = tmp_path / "long.csv"
    first_row_long.write_text("a,b\n1,2,9\n3,4\n")
    for mode in ("error", "skip"):
        with pytest.raises(DataLoadError):
            read_csv(first_row_long, on_bad_lines=mode)  # type: ignore[arg-type]


def test_duplicate_and_missing_headers(tmp_path: Path) -> None:
    path = tmp_path / "dupe.csv"
    path.write_text("a,a,,b\n1,2,3,4\n")
    df, info = read_csv(path)
    assert list(df.columns) == ["a", "a_2", "unnamed_3", "b"]
    assert df["a_2"].tolist() == [2]
    assert len(info.warnings) == 2


def test_headerless_numeric_csv(tmp_path: Path) -> None:
    path = tmp_path / "nohead.csv"
    path.write_text("1,2,3\n4,5,6\n")
    df, info = read_csv(path)
    assert not info.has_header
    assert list(df.columns) == ["column_1", "column_2", "column_3"]
    assert len(df) == 2  # first row kept as data
    df2, _ = read_csv(path, header="first_row")
    assert len(df2) == 1


def test_missing_value_tokens(tmp_path: Path) -> None:
    path = tmp_path / "na.csv"
    path.write_text("a,b\n1,NA\n2,\n3,missing\n")
    df, _ = read_csv(path)
    assert df["b"].isna().sum() == 2
    df2, _ = read_csv(path, na_values=["missing"])
    assert df2["b"].isna().sum() == 3


def test_nrows(messy_csv: Path) -> None:
    df, _ = read_csv(messy_csv, nrows=5)
    assert len(df) == 5


def test_excel_default_and_selected_sheet(messy_xlsx: Path, messy_df: pd.DataFrame) -> None:
    assert list_sheets(messy_xlsx) == ["customers", "small"]
    df, info = read_excel(messy_xlsx)
    assert info.sheet_name == "customers"
    assert df.shape == messy_df.shape
    assert any("2 sheets" in w for w in info.warnings)
    small, _ = read_excel(messy_xlsx, sheet="small")
    assert small.shape == (3, 2)
    assert read_excel(messy_xlsx, sheet=1)[0].shape == (3, 2)
    with pytest.raises(DataLoadError, match="not found"):
        read_excel(messy_xlsx, sheet="nope")
    with pytest.raises(DataLoadError, match="out of range"):
        read_excel(messy_xlsx, sheet=5)


def test_excel_empty_sheet_and_duplicate_headers(tmp_path: Path) -> None:
    from openpyxl import Workbook

    path = tmp_path / "book.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "data"
    ws.append(["x", "x", None, "y"])
    ws.append([1, 2, 3, 4])
    wb.create_sheet("blank")
    wb.save(path)
    df, _ = read_excel(path)
    assert list(df.columns) == ["x", "x_2", "unnamed_3", "y"]
    with pytest.raises(EmptyDatasetError):
        read_excel(path, sheet="blank")


def test_corrupted_workbook(tmp_path: Path) -> None:
    path = tmp_path / "broken.xlsx"
    path.write_bytes(b"this is not a zip file")
    with pytest.raises(DataLoadError, match="not a readable XLSX"):
        read_excel(path)
    with pytest.raises(DataLoadError):
        list_sheets(path)


def test_unsupported_and_invalid_paths(tmp_path: Path) -> None:
    other = tmp_path / "data.json"
    other.write_text("{}")
    with pytest.raises(UnsupportedFormatError):
        load_dataset(other)
    xls = tmp_path / "old.xls"
    xls.write_bytes(b"x")
    with pytest.raises(UnsupportedFormatError, match="xlsx"):
        load_dataset(xls)
    with pytest.raises(DataLoadError, match="not found"):
        load_dataset(tmp_path / "missing.csv")
    with pytest.raises(DataLoadError, match="Not a file"):
        load_dataset(tmp_path)
    with pytest.raises(DataLoadError):
        load_dataset(123)  # type: ignore[arg-type]
    with pytest.raises(DataLoadError, match="Unsupported CSV option"):
        load_dataset(_csv(tmp_path), sheet="a")


def _csv(tmp_path: Path) -> Path:
    path = tmp_path / "ok.csv"
    path.write_text("a\n1\n")
    return path


def test_dataframe_input_is_copied(messy_df: pd.DataFrame) -> None:
    snapshot = messy_df.copy()
    baba = BABA(data=messy_df)
    baba.clean()
    pd.testing.assert_frame_equal(messy_df, snapshot)
    assert baba.source_info.source_type == "dataframe"


def test_dataframe_odd_columns_and_index() -> None:
    df = pd.DataFrame([[1, 2, 3]], columns=["a", "a", 5], index=[7])
    df = pd.concat([df, df])  # non-unique index
    prepared, warnings = prepare_dataframe(df)
    assert list(prepared.columns) == ["a", "a_2", "5"]
    assert prepared.index.is_unique
    assert any("index" in w for w in warnings)
    assert list(df.columns) == ["a", "a", 5]  # caller untouched


def test_empty_dataframe_rejected() -> None:
    with pytest.raises(EmptyDatasetError):
        load_dataset(pd.DataFrame())
    with pytest.raises(EmptyDatasetError):
        load_dataset(pd.DataFrame({"a": []}))


def test_normalize_column_names_collisions() -> None:
    names, warnings = normalize_column_names(["a", "a", "a_2", None, np.nan])
    assert len(set(names)) == 5
    assert names == ["a", "a_3", "a_2", "unnamed_4", "unnamed_5"]
    assert warnings
