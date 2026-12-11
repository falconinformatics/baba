"""Convenience helpers on result objects, and branding in the HTML report."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from baba import BABA, CleaningPlan
from baba._brand import (
    ICON_PNG,
    ICON_SVG,
    LOGO_PNG,
    LOGO_SVG,
    SUBLINE,
    TAGLINE,
    asset_bytes,
    asset_text,
)


def test_profile_by_type(messy_df: pd.DataFrame) -> None:
    profile = BABA(data=messy_df).profile()
    numeric = profile.by_type("numeric")
    assert numeric and all(p.semantic_type == "numeric" for p in numeric)


def test_quality_report_filters(messy_df: pd.DataFrame) -> None:
    report = BABA(data=messy_df).check_quality()
    issue = report.issues[0]
    assert issue in report.by_check(issue.check)
    assert issue in report.by_severity(issue.severity)


def test_plan_and_history_helpers(messy_df: pd.DataFrame) -> None:
    b = BABA(data=messy_df)
    assert b.last_cleaning_result is None
    plan = CleaningPlan()
    plan.add("trim_whitespace").approve()
    plan.add("impute_median", ["age"])  # approval-required, left unapproved
    assert [op.operation for op in plan.approved_operations] == ["trim_whitespace"]
    assert [op.operation for op in plan.pending_operations] == ["impute_median"]
    result = b.clean(plan)
    assert b.last_cleaning_result is result
    assert [r.operation for r in b.history.successful()] == ["trim_whitespace"]


def test_report_carries_logo_and_tagline(messy_df: pd.DataFrame, tmp_path: Path) -> None:
    html = Path(BABA(data=messy_df).generate_report(tmp_path / "r.html")).read_text("utf-8")
    assert TAGLINE in html and SUBLINE in html
    assert 'aria-label="BABA logo"' in html and "<svg " in html
    # the original logo artwork colour, not a recoloured variant
    assert 'fill="#0f013c"' in html
    # self-contained: no remote images, fonts or stylesheets
    assert "http://" not in html and "https://" not in html
    assert "<link" not in html and "@import" not in html
    assert "@media print" in html


def test_brand_assets_are_packaged() -> None:
    for name in (LOGO_SVG, ICON_SVG):
        assert asset_text(name).lstrip().startswith("<svg")
    for name in (LOGO_PNG, ICON_PNG):
        assert asset_bytes(name)[:8] == b"\x89PNG\r\n\x1a\n"
