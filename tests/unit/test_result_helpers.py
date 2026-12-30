"""Convenience helpers on result objects, and branding in the HTML report."""

from __future__ import annotations

import re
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


def test_report_is_the_users_document_without_a_brand(
    messy_df: pd.DataFrame, tmp_path: Path
) -> None:
    engine = BABA(data=messy_df)
    html = Path(engine.generate_report(tmp_path / "r.html")).read_text("utf-8")
    assert "<h1>Data analysis report</h1>" in html
    path = tmp_path / "shop sales.csv"
    messy_df.to_csv(path, index=False)
    of_file = BABA(path)
    assert of_file.report_title() == "shop sales Report"
    for text in (of_file.render_report(), of_file.render_report(simple=True)):
        band = text[text.index("<body>") : text.index("<section")]
        assert "shop sales Report" in band and "Generated: " in band
        assert "Rows" not in band and "Columns" not in band  # they stand in the sections
    for text in (html, engine.render_report(simple=True)):
        words = re.sub(r"base64,[^\"]*", "", text)
        assert "baba" not in words.casefold() and "<svg" not in words
        assert TAGLINE not in words and SUBLINE not in words
    # self-contained: no remote images, fonts or stylesheets
    assert "http://" not in html and "https://" not in html
    assert "<link" not in html and "@import" not in html
    assert "@media print" in html


def test_brand_assets_are_packaged() -> None:
    for name in (LOGO_SVG, ICON_SVG):
        assert asset_text(name).lstrip().startswith("<svg")
    for name in (LOGO_PNG, ICON_PNG):
        assert asset_bytes(name)[:8] == b"\x89PNG\r\n\x1a\n"


def test_report_layout_centres_charts_and_aligns_numbers(messy_df: pd.DataFrame) -> None:
    engine = BABA(data=messy_df)
    full = engine.render_report(include_charts=True)
    assert re.search(r"\.charts\{[^}]*justify-content:center", full.replace(" ", ""))
    assert 'class="num"' in full and "@media print" in full
    simple = engine.render_report(include_charts=True, simple=True)
    # Qt lays a picture out before it is decoded, so each one carries its size
    pictures = re.findall(r"<img [^>]*?src=", simple)
    assert pictures and all("width=" in p and "height=" in p for p in pictures)
    # in the preview and the PDF a wide table is split; every part names its rows
    for table in re.findall(r"<thead>.*?</thead>", simple, re.S):
        assert table.count("<th") - 1 <= 8


def test_report_shows_no_markup_as_text(messy_df: pd.DataFrame) -> None:
    engine = BABA(data=messy_df)
    engine.clean()
    for simple in (False, True):
        text = engine.render_report(include_charts=False, simple=simple)
        assert "&lt;span" not in text
        assert text.count('class="sev-') > len(engine.results().issues) / 2
