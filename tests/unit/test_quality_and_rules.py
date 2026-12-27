"""Quality dimensions and score, extended checks, and user-defined validation rules."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from baba import BABA
from baba.exceptions import BABAError
from baba.expressions import evaluate, evaluate_condition
from baba.quality.dimensions import CHECK_DIMENSIONS, STATISTICAL
from baba.validation.rules import (
    RuleError,
    ValidationRule,
    load_rules,
    rules_from_json,
    rules_to_json,
)


def problems(n: int = 200) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    df = pd.DataFrame(
        {
            "id": range(n),
            "weight": rng.choice(["1 kg", "2 kg", "900 g"], n, p=[0.5, 0.4, 0.1]),
            "city": rng.choice(["Rome", "Paris"], n),
            "x": rng.lognormal(size=n) ** 3,
            "flag": ["yes"] * (n - 4) + ["no"] * 4,
        }
    )
    df["copy"] = df["x"]
    df.loc[5, "id"] = 4
    df.loc[0:3, ["weight", "city", "x", "copy"]] = np.nan
    return df


# -- findings ------------------------------------------------------------------------
def test_extended_checks_find_the_planted_problems() -> None:
    report = BABA(data=problems()).check_quality()
    found = {i.check for i in report}
    assert {"mixed_units", "repeated_identifiers", "duplicate_columns", "sparse_rows"} <= found
    for issue in report:
        assert issue.dimension == CHECK_DIMENSIONS.get(issue.check, STATISTICAL)
        assert issue.recommendation and issue.description


def test_duplicate_columns_are_found_across_types_and_only_when_equal() -> None:
    rng = np.random.default_rng(3)
    df = pd.DataFrame({f"c{i}": rng.integers(0, 2, 60) for i in range(40)})
    df["whole"] = range(60)
    df["decimal"] = df["whole"].astype(float)
    df["nearly"] = df["whole"].where(df["whole"] != 41, 41.5)
    df["text"] = [f"t{i % 7}" for i in range(60)]
    df["text copy"] = df["text"].astype(object)
    groups = BABA(data=df).check_quality().by_check("duplicate_columns")
    assert sorted(sorted(i.columns) for i in groups) == [
        ["decimal", "whole"],
        ["text", "text copy"],
    ]


def test_issue_rows_returns_the_records_behind_a_finding() -> None:
    engine = BABA(data=problems())
    issue = engine.check_quality().by_check("repeated_identifiers")[0]
    rows = engine.issue_rows(issue)
    assert rows is not None and rows.index.tolist() == [5]  # the repeat, not the first


def test_a_binary_indicator_is_not_called_skewed() -> None:
    df = pd.DataFrame({"flag": [0] * 95 + [1] * 5, "v": range(100)})
    assert not BABA(data=df).check_quality().by_check("skewed_distribution")


# -- score -----------------------------------------------------------------------------
def test_score_is_the_weighted_mean_of_its_dimensions() -> None:
    score = BABA(data=problems()).quality_score()
    assessed = score.assessed()
    weights = sum(d.weight for d in assessed)
    expected = sum((d.score or 0) * d.weight for d in assessed) / weights
    assert score.overall == pytest.approx(expected)
    assert score["Accuracy (your rules)"].score is None  # nothing is assumed without rules


def test_a_cell_lowers_only_one_dimension() -> None:
    df = pd.DataFrame({"a": ["x ", None, "?", "y"] * 10, "n": range(40)})
    score = BABA(data=df).quality_score()
    affected = {d.name: d.affected for d in score.dimensions}
    assert affected["Completeness"] == 10
    assert affected["Validity"] == 10
    assert affected["Consistency"] == 10


def test_clean_data_scores_one_hundred() -> None:
    df = pd.DataFrame({"n": range(30), "g": ["a", "b", "c"] * 10})
    assert BABA(data=df).quality_score().overall == pytest.approx(100)


def test_rules_feed_the_accuracy_dimension() -> None:
    engine = BABA(data=pd.DataFrame({"age": [10, 20, 30, 400]}))
    engine.set_rules([ValidationRule("range", ["age"], {"max": 120})])
    assert engine.quality_score()["Accuracy (your rules)"].score == pytest.approx(75)


# -- rules -------------------------------------------------------------------------------
SALES = pd.DataFrame(
    {
        "code": ["A1", "A2", "A2", "b9", None],
        "price": [1.0, 5.0, -2.0, 8.0, None],
        "cost": [0.5, 6.0, -3.0, 8.0, 1.0],
        "start": ["2024-01-01", "2024-02-01", "2024-03-01", "2024-04-01", "2024-05-01"],
        "end": ["2024-01-02", "2024-01-01", "2024-03-05", "2024-04-01", "2024-06-01"],
    }
)


@pytest.mark.parametrize(
    ("rule", "violations"),
    [
        (ValidationRule("not_missing", ["code"]), 1),
        (ValidationRule("unique", ["code"]), 1),  # the first occurrence is not a violation
        (ValidationRule("range", ["price"], {"min": 0, "max": 6}), 2),
        (ValidationRule("date_range", ["start"], {"min": "2024-02-01"}), 1),
        (ValidationRule("allowed_values", ["code"], {"values": ["A1", "A2"]}), 1),
        (ValidationRule("pattern", ["code"], {"pattern": r"[A-Z]\d"}), 1),
        (ValidationRule("data_type", ["price"], {"type": "numeric"}), 0),
        (ValidationRule("text_length", ["code"], {"max": 1}), 4),
        (ValidationRule("compare_columns", ["cost", "price"], {"operator": "<="}), 1),
        (ValidationRule("compare_columns", ["start", "end"], {"operator": "<="}), 1),
        (ValidationRule("expression", params={"expression": "`price` > 0"}), 1),
        (ValidationRule("reference", ["code"], {"values": ["A1", "A2"]}), 1),
        (ValidationRule("row_count", params={"min": 5}), 0),
        (ValidationRule("schema", params={"expected": ["code", "vat"]}), 1),
    ],
)
def test_every_rule_kind_counts_real_violations(rule: ValidationRule, violations: int) -> None:
    engine = BABA(data=SALES)
    engine.set_rules([rule])
    result = engine.validate_rules().results[0]
    assert result.violations == violations, result.message
    assert result.status == ("FAIL" if violations else "PASS")
    if result.mask is not None:
        assert int(result.mask.sum()) == violations


def test_tolerance_severity_and_missing_columns() -> None:
    engine = BABA(data=SALES)
    engine.set_rules(
        [
            ValidationRule("range", ["price"], {"min": 0}, tolerance=30),
            ValidationRule("range", ["price"], {"min": 0}, severity="warning"),
            ValidationRule("range", ["gone"], {"min": 0}),
        ]
    )
    report = engine.validate_rules()
    assert [r.status for r in report] == ["WARNING", "WARNING", "ERROR"]
    assert report.status == "FAIL"  # a rule that cannot be checked is never a pass


def test_rules_are_checked_against_the_current_data_after_cleaning() -> None:
    engine = BABA(data=pd.DataFrame({"v": ["a ", "b", "b"]}))
    engine.set_rules([ValidationRule("pattern", ["v"], {"pattern": r"\S+"})])
    assert engine.validate_rules().status == "FAIL"
    engine.clean()
    assert engine.validate_rules().status == "PASS"
    assert engine.validate_rules("original").status == "FAIL"


def test_reference_file(tmp_path: Path) -> None:
    listing = tmp_path / "codes.csv"
    listing.write_text("code,name\nA1,x\nb9,y\n", encoding="utf-8")
    engine = BABA(data=SALES)
    engine.set_rules([ValidationRule("reference", ["code"], {"file": str(listing)})])
    assert engine.validate_rules().results[0].violations == 2


def test_rules_round_trip_and_bad_files_are_refused(tmp_path: Path) -> None:
    rules = BABA(data=SALES).suggest_rules()
    assert rules
    assert rules_from_json(rules_to_json(rules)) == rules
    with pytest.raises(RuleError):
        rules_from_json('{"rules": [{"kind": "exec", "columns": []}]}')
    with pytest.raises(RuleError):
        load_rules(tmp_path / "absent.json")
    with pytest.raises(RuleError):
        ValidationRule("range", ["a"], {"step": 2})


def test_suggested_rules_pass_on_the_data_they_describe(messy_df: pd.DataFrame) -> None:
    for frame in (SALES, problems(), messy_df):  # two of them have a repeated identifier
        engine = BABA(data=frame)
        engine.set_rules(engine.suggest_rules())
        assert engine.validate_rules().status == "PASS"


# -- expressions ---------------------------------------------------------------------------
def test_expressions_compute_and_propagate_gaps() -> None:
    df = pd.DataFrame({"unit price": [2.0, 3.0, None], "q": [2, 0, 4]})
    assert evaluate(df, "`unit price` * q").tolist()[:2] == [4, 0]
    assert evaluate(df, "`unit price` / q").isna().tolist() == [False, True, True]
    assert evaluate_condition(df, "q > 1 and `unit price` < 5").tolist()[:2] == [True, False]


@pytest.mark.parametrize(
    "text",
    ["__import__('os')", "q.values", "q[0]", "lambda: 1", "open('x')", "(q for q in q)", "nope"],
)
def test_expressions_cannot_reach_python(text: str) -> None:
    with pytest.raises(BABAError):
        evaluate(pd.DataFrame({"q": [1, 2]}), text)
