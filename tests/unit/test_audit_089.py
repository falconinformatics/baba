"""Regression tests for the problems found in the 0.8.9 release audit.

Each test failed on the code before the fix (see CHANGELOG 0.8.9). The performance
changes of that release are covered by equivalence tests: the fast path must give
exactly the result of the straightforward implementation it replaces.
"""

from __future__ import annotations

import json
import math
import random
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from baba import BABA, CleaningPlan
from baba.cleaning.base import OPERATIONS
from baba.eda.inference import python_value_types, string_values
from baba.exceptions import CleaningError, DataLoadError
from baba.io.exporter import _risky_mask, export_dataframe, is_formula_risk
from baba.quality.checks import CheckContext, run_quality_checks
from baba.validation.checks import dataset_metrics, validate_cleaning

# ---------------------------------------------------------------------------
# Text containing NUL characters (pandas compares such text only up to the NUL)
# ---------------------------------------------------------------------------


def test_trimming_never_replaces_a_value_with_another_that_shares_a_nul_prefix() -> None:
    # pd.factorize merged "" with "\x00secret" and "x" with "x\x00y", so trimming
    # copied one row's text into another row.
    values = ["  keep  ", "\x00secret", "", "x\x00y", "x"]
    b = BABA(data=pd.DataFrame({"t": values}))
    plan = CleaningPlan()
    plan.add("trim_whitespace", "t")
    b.clean(plan)
    assert b.data["t"].tolist() == ["keep", "\x00secret", "", "x\x00y", "x"]


def test_default_safe_cleaning_of_nul_text_keeps_every_row_its_own_value() -> None:
    b = BABA(data=pd.DataFrame({"t": ["\x00secret", "", "x\x00y", "x"], "n": [1, 2, 3, 4]}))
    b.clean()
    assert b.data["t"].tolist()[0] == "secret"
    assert pd.isna(b.data["t"].tolist()[1])
    assert b.data["t"].tolist()[2:] == ["xy", "x"]


def test_formula_protection_catches_a_nul_prefixed_formula_next_to_empty_text(
    tmp_path: Path,
) -> None:
    source = pd.DataFrame({"t": ["", "\x00=HYPERLINK(1)", "plain"]})
    b = BABA(data=source)
    out = tmp_path / "o.csv"
    result = b.export(out)
    # The formula behind the NUL is caught and protected; NUL itself cannot be stored in
    # CSV (Python 3.10's csv module refuses it), so it is removed at the export boundary.
    # Every other row is written unchanged, and the output is the same on every Python.
    assert out.read_text(encoding="utf-8").splitlines() == ["t", '""', "'=HYPERLINK(1)", "plain"]
    assert any("NUL" in w for w in result.warnings)
    assert any("protected" in w for w in result.warnings)
    assert "HYPERLINK" not in " ".join(result.warnings)  # counts only, never values
    assert source["t"].tolist() == ["", "\x00=HYPERLINK(1)", "plain"]  # caller's data
    assert b.data["t"].tolist() == ["", "\x00=HYPERLINK(1)", "plain"]  # working copy
    assert not list(tmp_path.glob(".baba-*"))


def test_csv_export_removes_nul_from_cells_headers_and_row_labels(tmp_path: Path) -> None:
    source = pd.DataFrame(
        {"na\x00me": ["a\x00b", "\x00\x00", None, "clean"], "n": [1, 2, 3, 4]},
        index=pd.Index(["r\x001", "r2", "r3", "r4"], name="row"),
    )
    before = source.copy(deep=True)
    out = tmp_path / "labels.csv"
    result = export_dataframe(source, out, index=True)
    assert out.read_text(encoding="utf-8").splitlines() == [
        "row,name,n",
        "r1,ab,1",
        "r2,,2",  # empty text: the csv module quotes it only when it is the only field
        "r3,,3",
        "r4,clean,4",
    ]
    assert result.warnings == [
        "2 text cell(s) and 2 column header(s)/row label(s) contained NUL characters, which "
        "CSV cannot store; they were removed in the exported file (the data in Baba is "
        "unchanged)."
    ]
    pd.testing.assert_frame_equal(source, before)


@pytest.mark.parametrize("dtype", [object, "string", "category"])
def test_nul_removal_works_for_every_text_dtype(tmp_path: Path, dtype: object) -> None:
    # Values differ before their first NUL: pandas 2.x would merge "\x00a" and "\x00b"
    # while building a categorical, before any export code runs.
    source = pd.DataFrame({"t": pd.Series(["\x00@SUM(A1)", "ok", "x\x00y"], dtype=dtype)})
    out = tmp_path / "dtype.csv"
    export_dataframe(source, out)
    assert out.read_text(encoding="utf-8").splitlines() == ["t", "'@SUM(A1)", "ok", "xy"]


def test_nul_is_removed_even_when_formula_protection_is_off(tmp_path: Path) -> None:
    out = tmp_path / "trusted.csv"
    result = export_dataframe(pd.DataFrame({"t": ["\x00=1+1", "x"]}), out, protect_formulas=False)
    assert out.read_text(encoding="utf-8").splitlines() == ["t", "=1+1", "x"]
    assert len(result.warnings) == 1 and "NUL" in result.warnings[0]


def test_csv_export_preserves_ordinary_values_exactly(tmp_path: Path) -> None:
    source = pd.DataFrame(
        {
            "text": [
                "Zoë – 日本語 🙂",
                "line one\nline two",
                "a,b;c|d",
                'say "hi"',
                "tab\tinside",
                "  padded  ",
            ],
            "control": ["\x01start", "bell\x07", "x", "y", "z", "w"],
            "number": [-5.5, 0.0, 1e-9, 2.25, -1.0, 3.0],
            "integer": [-3, 0, 1, 2, 3, 4],
            "negative_text": ["-5", "+3.2", "1e5", "-0", "7", "8"],
        }
    )
    before = source.copy(deep=True)
    out = tmp_path / "plain.csv"
    result = export_dataframe(source, out)
    assert result.warnings == []  # nothing needed protecting or removing
    back = pd.read_csv(out, dtype={"negative_text": str}, keep_default_na=False)
    pd.testing.assert_frame_equal(back, source)
    pd.testing.assert_frame_equal(source, before)


def test_a_cleaning_log_with_nul_in_parameters_exports(tmp_path: Path) -> None:
    b = BABA(data=pd.DataFrame({"t": ["a", None, "c"]}))
    plan = CleaningPlan()
    plan.add("fill_value", ["t"], value="\x00=1+1").approve()
    b.clean(plan)
    out = tmp_path / "log.csv"
    b.export_cleaning_log(out)
    text = out.read_text(encoding="utf-8")
    assert "\x00" not in text


# ---------------------------------------------------------------------------
# Formula protection fast path == checking every cell
# ---------------------------------------------------------------------------


def _adversarial_values(count: int, seed: int = 0) -> list[object]:
    rng = random.Random(seed)
    starts = [
        chr(c)
        for c in range(0x3100)
        if unicodedata.category(chr(c))[0] in "CZ" and not 0xD800 <= c <= 0xDFFF
    ]
    starts += [*"=+-@ \t\r\n", "a", "1", "é", "名"]
    bodies = ["=SUM(A1)", "+1", "-5", "-1e5", "@x", "cmd|' /C calc'!A0", "hello", "", "+", "-"]
    values: list[object] = []
    for _ in range(count):
        roll = rng.random()
        if roll < 0.05:
            values.append(None)
        elif roll < 0.08:
            values.append(rng.choice([1, 2.5, True, b"=x", float("nan")]))
        else:
            prefix = "".join(rng.choice(starts) for _ in range(rng.choice([0, 0, 1, 2])))
            values.append(prefix + rng.choice(bodies))
    return values


@pytest.mark.parametrize("kind", ["object", "strings", "string_dtype", "category"])
def test_formula_risk_mask_matches_the_per_cell_check(kind: str) -> None:
    values = _adversarial_values(4000)
    texts = [v if isinstance(v, str) else None for v in values]
    series = {
        "object": pd.Series(values, dtype=object),
        "strings": pd.Series([v for v in values if isinstance(v, str)], dtype=object),
        "string_dtype": pd.Series(texts, dtype="string"),
        "category": pd.Series(texts, dtype="category"),
    }[kind]
    expected = series.astype(object).map(is_formula_risk).to_numpy(dtype=bool)
    assert expected.any()
    np.testing.assert_array_equal(_risky_mask(series).to_numpy(), expected)


@pytest.mark.parametrize(
    "series",
    [pd.Series([None, float("nan")], dtype=object), pd.Series([1, 2, 3], dtype=object)],
)
def test_formula_risk_mask_of_columns_without_text(series: pd.Series) -> None:
    assert not _risky_mask(series).any()


# ---------------------------------------------------------------------------
# Type-scan fast path == per-value scan
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        ["a", "b", None, "c"],
        [1, 2, None],
        [1.5, float("nan"), 2.0],
        [True, False, None],
        ["a", 1, 2.5, True, None, pd.Timestamp("2020-01-01")],
        [1, 2.5],
        [np.int64(3), 4],
        [b"x", "y"],
        [None, None],
    ],
)
def test_type_scans_match_the_per_value_scan(values: list[object]) -> None:
    from baba.eda.inference import _type_label

    series = pd.Series(values, dtype=object)
    present = series.dropna()
    slow_types = (
        {str(k): int(v) for k, v in present.map(_type_label).value_counts().items()}
        if len(present)
        else {}
    )
    assert python_value_types(series) == slow_types
    slow_strings = present[present.map(lambda v: isinstance(v, str))].astype(str)
    assert string_values(series).tolist() == slow_strings.tolist()


# ---------------------------------------------------------------------------
# Outlier treatment
# ---------------------------------------------------------------------------


def _treat(df: pd.DataFrame, **params: object) -> BABA:
    b = BABA(data=df)
    plan = CleaningPlan()
    plan.add("treat_outliers", "a", approved=True, **params)
    b.clean(plan)
    return b


def test_clipping_without_outliers_leaves_an_integer_column_alone() -> None:
    b = _treat(pd.DataFrame({"a": list(range(1, 21))}))
    assert str(b.data["a"].dtype) == "int64"
    record = b.history.records[0]
    assert record.status == "skipped"
    assert record.modified_columns == []


@pytest.mark.parametrize("action", ["clip", "set_missing", "remove_rows"])
def test_infinite_values_are_not_treated_as_outliers(action: str) -> None:
    values = [float(i) for i in range(1, 20)] + [math.inf, 500.0]
    b = _treat(pd.DataFrame({"a": values}), action=action)
    data = b.data["a"]
    assert np.isinf(data).sum() == 1  # kept exactly as it was
    assert 500.0 not in data.tolist()  # the finite outlier was treated
    assert any("infinite" in w for w in b.history.records[0].warnings)


# ---------------------------------------------------------------------------
# Plan approval must be an explicit boolean
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["false", "true", "no", 1, 0, [], {}])
def test_plan_files_with_non_boolean_approval_are_refused(value: object) -> None:
    text = json.dumps(
        {"operations": [{"operation": "drop_columns", "columns": ["a"], "approved": value}]}
    )
    with pytest.raises(CleaningError, match="approved"):
        CleaningPlan.from_json(text)


def test_plan_approval_accepts_true_false_null_and_numpy_booleans() -> None:
    for value, expected in [(True, True), (False, False), (None, False), (np.True_, True)]:
        plan = CleaningPlan.from_dict(
            {"operations": [{"operation": "drop_columns", "columns": ["a"], "approved": value}]}
        )
        assert plan.operations[0].approved is expected


# ---------------------------------------------------------------------------
# Error messages
# ---------------------------------------------------------------------------


def test_a_failing_post_condition_check_does_not_log_cell_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = OPERATIONS["drop_columns"]

    def boom(df: pd.DataFrame, columns: list[str], params: dict[str, object]) -> list[str]:
        raise ValueError("cannot compare 'Alice Smith 4111-1111'")

    monkeypatch.setitem(OPERATIONS, "drop_columns", type(spec)(**{**spec.__dict__, "verify": boom}))
    b = BABA(data=pd.DataFrame({"a": [1, 2], "b": [3, 4]}))
    plan = CleaningPlan()
    plan.add("drop_columns", "a", approved=True)
    b.clean(plan)
    warnings = " ".join(b.history.records[0].warnings)
    assert "Post-condition check could not run: ValueError" in warnings
    assert "Alice" not in warnings


def test_integer_conversion_names_infinite_values_as_the_reason() -> None:
    b = BABA(data=pd.DataFrame({"t": [1.0, 2.0, np.inf]}))
    plan = CleaningPlan()
    plan.add("convert_type", "t", approved=True, target="integer")
    result = b.clean(plan)
    assert result.failed
    assert "infinite" in (result.failed[0].error or "")


def test_an_unclosed_quote_gets_advice_that_can_fix_it(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text('a,b\n1,2\n"never closed,3\n4,5\n', encoding="utf-8")
    with pytest.raises(DataLoadError, match=r"never closed|unbalanced quotation") as info:
        BABA(path)
    assert "on_bad_lines='skip'" not in str(info.value)


# ---------------------------------------------------------------------------
# Caches introduced for performance give the same results
# ---------------------------------------------------------------------------


def test_check_context_still_unpacks_like_a_tuple_and_caches_text(messy_df: pd.DataFrame) -> None:
    b = BABA(data=messy_df)
    ctx = CheckContext(b._state.working, b.profile(), b.column_types(), b.config)
    df, profile, types, config = ctx
    assert df is b._state.working and config is b.config
    assert ctx.texts("city") is ctx.texts("city")
    assert ctx.texts("city").tolist() == string_values(df["city"]).tolist()
    report = run_quality_checks(df, config, profile, types)
    assert [i.to_dict() for i in report.issues] == [i.to_dict() for i in b.check_quality().issues]


def test_validation_with_cached_original_metrics_equals_a_full_validation(
    messy_df: pd.DataFrame,
) -> None:
    b = BABA(data=messy_df)
    plan = b.suggest_cleaning().approve_all()
    b.clean(plan)
    cached = b.validate()
    full = validate_cleaning(b.original, b.data, b.history.records, config=b.config)
    assert cached.comparison.equals(full.comparison)
    assert [c.to_dict() for c in cached.checks] == [c.to_dict() for c in full.checks]
    assert cached.warnings == full.warnings
    assert dataset_metrics(b.original, b.config, b.column_types("original"))["Rows"] == len(
        messy_df
    )


# ---------------------------------------------------------------------------
# PyPI presentation: exact wording and order
# ---------------------------------------------------------------------------

TAGLINE = "Make Data Trustworthy. Make Data Reliable."
DESCRIPTION_LINE = (
    "Exploratory Data Analysis, Data Quality Assessment, Controlled Data Cleaning, "
    "Validation & Reporting"
)


def test_readme_opens_with_the_tagline_then_the_descriptive_line() -> None:
    import html
    import re

    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    hero = readme.split("\n---\n", 1)[0]
    texts = [
        html.unescape(re.sub(r"<[^>]+>", "", block)).strip()
        for block in re.findall(r"<p[^>]*>(.*?)</p>", hero, flags=re.S)
    ]
    texts = [t for t in texts if t]
    assert texts[:2] == [TAGLINE, DESCRIPTION_LINE]
    assert f"<strong>{TAGLINE}</strong>" in hero  # the first line is bold
    assert readme.count("Make Data Trustworthy") == 1  # not repeated further down
