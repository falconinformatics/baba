"""Selectable report sections, logs and the complete project export."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from baba import BABA
from baba.exceptions import BABAError, ConfigurationError, ExportError
from baba.reporting.html_report import section_keys
from baba.validation.rules import ValidationRule, load_rules


@pytest.fixture
def engine(tmp_path: Path) -> BABA:
    source = tmp_path / "in" / "sales.csv"
    source.parent.mkdir()
    source.write_text(
        "id,name,price\n001,<script>alert(1)</script>,1.5\n002,b ,2.5\n002,b ,2.5\n003,c,\n",
        encoding="utf-8",
    )
    engine = BABA(source)
    engine.clean()
    engine.add_feature("power", ["price"])
    engine.set_rules([ValidationRule("range", ["price"], {"min": 2})])
    return engine


def test_every_section_can_be_rendered_alone(engine: BABA) -> None:
    for key in section_keys():
        html = engine.render_report(sections=[key], include_charts=False)
        assert f'<section id="{key}">' in html and html.count("<section id=") == 1
        assert "<script>" not in html
    with pytest.raises(ConfigurationError):
        engine.render_report(sections=["profit"])


def test_title_and_notes_are_escaped(engine: BABA) -> None:
    html = engine.render_report(title="<b>T</b>", notes="<img src=x>", sections=["dataset"])
    assert "<b>T</b>" not in html and "<img src=x>" not in html
    assert "&lt;b&gt;T&lt;/b&gt;" in html and "&lt;img src=x&gt;" in html


def test_report_states_failures_and_what_remains(engine: BABA) -> None:
    html = engine.render_report(sections=["validation", "remaining"], include_charts=False)
    assert "FAIL" in html and "below the minimum" in html


def test_validation_report_in_every_format(engine: BABA, tmp_path: Path) -> None:
    table = pd.read_csv(engine.export_validation_report(tmp_path / "v.csv").path)
    rule = table[table["source"] == "rule"].iloc[0]
    assert (rule["status"], rule["violations"]) == ("FAIL", 1)
    assert "changes" in table["source"].tolist()
    loaded = json.loads(
        Path(engine.export_validation_report(tmp_path / "v.json").path).read_text("utf-8")
    )
    assert loaded["rules"]["status"] == "FAIL"
    assert len(pd.read_excel(engine.export_validation_report(tmp_path / "v.xlsx").path)) == len(
        table
    )
    assert "Validation results" in Path(
        engine.export_validation_report(tmp_path / "v.html").path
    ).read_text("utf-8")


def test_project_export_writes_everything_it_announces(engine: BABA, tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    before = engine.data
    seen: list[str] = []
    written = engine.export_project(out, include_charts=False, progress=seen.append)
    names = engine.project_files()
    assert {Path(p).name for p in written.values()} == set(names.values()) == set(seen)
    assert {p.name for p in out.iterdir()} == set(names.values())
    data = pd.read_csv(out / names["csv"], dtype=str)
    assert data["id"].tolist() == ["001", "002", "003"]  # leading zeros survive
    assert load_rules(out / names["rules"]) == engine.rules
    summary = json.loads((out / names["summary"]).read_text("utf-8"))
    assert summary["status"] == "FAIL" and summary["feature_steps"] == 1
    pd.testing.assert_frame_equal(engine.data, before)


def test_project_export_never_replaces_silently(engine: BABA, tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    mine = out / "cleaning_log.csv"
    mine.write_text("mine", encoding="utf-8")
    with pytest.raises(ExportError, match="Nothing was written"):
        engine.export_project(out, include_charts=False)
    assert [p.name for p in out.iterdir()] == ["cleaning_log.csv"]
    assert mine.read_text("utf-8") == "mine"
    engine.export_project(out, ["cleaning_log"], overwrite=True)
    assert mine.read_text("utf-8") != "mine"
    with pytest.raises(BABAError):
        engine.export_project(out, ["everything"])


def test_the_source_file_is_never_an_export_target(engine: BABA) -> None:
    source = Path(engine.source_info.path or "")
    before = source.read_bytes()
    with pytest.raises(ExportError):
        engine.export_project(source.parent, ["csv"], name="sales", overwrite=True)
    assert source.read_bytes() == before


def test_results_report_worse_values_as_worse() -> None:
    engine = BABA(data=pd.DataFrame({"n": [-1.0, 4.0, 9.0], "k": [1, 2, 3]}))
    engine.add_feature("sqrt_transform", ["n"])
    results = engine.results()
    assert results.after.missing_cells == 1 and results.before.missing_cells == 0
    assert any("rose from 0.00%" in o for o in results.observations)
    assert not any("improved" in o for o in results.observations)


def test_nul_and_float_text_survive_a_round_trip(tmp_path: Path) -> None:
    value = 0.1 + 0.2
    engine = BABA(data=pd.DataFrame({"v": [value, 1e-7, 123456789.123456789]}))
    path = engine.export(tmp_path / "x.csv").path
    # Python's own float() is exact; the option of pandas for this is deprecated since 3.1
    assert pd.read_csv(path, dtype=str)["v"].map(float).tolist() == [
        value,
        1e-7,
        123456789.123456789,
    ]
