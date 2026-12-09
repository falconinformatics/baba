from __future__ import annotations

import numpy as np
import pandas as pd

from baba.quality.checks import run_quality_checks


def _checks(df: pd.DataFrame) -> dict[str, list]:
    report = run_quality_checks(df)
    out: dict[str, list] = {}
    for issue in report.issues:
        out.setdefault(issue.check, []).append(issue)
    return out


def test_messy_dataset_findings(messy_df: pd.DataFrame) -> None:
    found = _checks(messy_df)
    assert found["duplicate_rows"][0].affected_count == 2
    assert found["duplicate_rows"][0].safe_to_automate
    assert found["empty_rows"][0].affected_count == 1
    assert found["empty_columns"][0].columns == ["empty"]
    assert found["whitespace_only"][0].affected_count == 2
    assert found["leading_trailing_whitespace"][0].columns == ["city"]
    assert found["inconsistent_casing"][0].params["mapping"] == {"london": "London"}
    assert "New-York" in found["inconsistent_representation"][0].params["mapping"]
    assert found["numeric_as_text"][0].columns == ["score_text"]
    assert found["dates_as_text"][0].columns == ["signup_date"]
    assert "constant" in found["constant_columns"][0].columns
    assert "customer_id" in found["potential_identifiers"][0].columns
    report = run_quality_checks(messy_df)
    ids = [i.issue_id for i in report.issues]
    assert ids == sorted(ids) and ids[0] == "Q001"
    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    assert [order[i.severity] for i in report.issues] == sorted(
        order[i.severity] for i in report.issues
    )
    frame = report.to_frame()
    assert len(frame) == len(report)


def test_every_issue_has_required_fields(messy_df: pd.DataFrame) -> None:
    for issue in run_quality_checks(messy_df).issues:
        assert issue.title and issue.description and issue.recommendation
        assert issue.severity in ("high", "medium", "low", "info")
        assert issue.affected_count >= 0
        if issue.safe_to_automate:
            assert issue.operation is not None and not issue.requires_approval


def test_clean_dataset_has_no_issues() -> None:
    df = pd.DataFrame({"a": [1.0, 2.0, 3.5, 4.1], "b": ["x", "y", "x", "z"]})
    assert len(run_quality_checks(df)) == 0


def test_mixed_types_and_partial_numeric() -> None:
    df = pd.DataFrame(
        {
            "mixed": pd.Series([1, "two", 3.0, "four"], dtype=object),
            "partial": ["1", "2", "3", "x"],
        }
    )
    found = _checks(df)
    cols = {i.columns[0] for i in found["mixed_types"]}
    assert cols == {"mixed", "partial"}


def test_invalid_and_ambiguous_dates() -> None:
    df = pd.DataFrame(
        {
            "iso": ["2023-01-01"] * 18 + ["2023-13-45", "soon"],
            "amb": ["01/02/2023", "03/04/2023", "05/06/2023", "07/08/2023"] * 5,
        }
    )
    found = _checks(df)
    assert found["invalid_dates"][0].affected_count == 2
    assert found["ambiguous_dates"][0].params["format"] is None


def test_placeholders_sentinels_infinite_and_missingness() -> None:
    rng = np.random.default_rng(1)
    values = rng.normal(50, 5, 40)
    values[:3] = -999
    values[3] = np.inf
    df = pd.DataFrame(
        {
            "v": values,
            "cat": ["a", "b", "?", "unknown"] * 10,
            "sparse": [1.0] + [np.nan] * 39,
            "half": [1.0, np.nan, 2.0, np.nan] * 10,
        }
    )
    found = _checks(df)
    assert found["sentinel_values"][0].params["values"] == [-999.0]
    assert found["sentinel_values"][0].affected_count == 3
    assert found["infinite_values"][0].affected_count == 1
    assert set(found["placeholder_values"][0].params["values"]) == {"?", "unknown"}
    high = {i.columns[0] for i in found["high_missingness"]}
    assert high == {"sparse", "half"}  # "half" is exactly at the 50% threshold
    assert "moderate_missingness" not in found


def test_boolean_representation_and_invisible_chars() -> None:
    df = pd.DataFrame(
        {
            "flag": ["Yes", "no", "Y", "N", "yes"] * 4,
            "text": ["a\u200bb", "plain", "nb sp", "plain"] * 5,
        }
    )
    found = _checks(df)
    assert found["inconsistent_boolean"][0].params == {"target": "boolean"}
    assert found["invisible_characters"][0].affected_count == 10
    assert found["invisible_characters"][0].safe_to_automate


def test_high_cardinality_text() -> None:
    df = pd.DataFrame(
        {"comment": [f"free text comment number {i} with words" * 2 for i in range(80)]}
    )
    found = _checks(df)
    assert "high_cardinality" in found
    assert "potential_identifiers" not in found
