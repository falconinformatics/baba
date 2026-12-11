"""Every Python example in the README runs against the real API."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
BLOCKS = re.findall(r"```python\n(.*?)```", README, flags=re.S)


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    customers = pd.DataFrame(
        {
            "customer_id": range(1, 41),
            "name": [f" Customer {i} " if i % 7 == 0 else f"Customer {i}" for i in range(40)],
            "age": [None if i % 9 == 0 else 20 + i for i in range(40)],
            "joined": [f"{(i % 28) + 1:02d}/{(i % 12) + 1:02d}/2023" for i in range(40)],
            "city": ["London", "london", "Paris", "?"] * 10,
        }
    )
    customers.to_csv(tmp_path / "customers.csv", index=False)
    with pd.ExcelWriter(tmp_path / "sales.xlsx") as writer:
        for year in ("2023", "2024"):
            pd.DataFrame({"month": range(1, 13), "sales": range(12)}).to_excel(
                writer, sheet_name=year, index=False
            )
    return tmp_path


@pytest.mark.slow
def test_readme_python_examples_run(workdir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert len(BLOCKS) >= 6
    monkeypatch.chdir(workdir)
    namespace: dict[str, object] = {}
    for number, block in enumerate(BLOCKS, start=1):
        try:
            exec(compile(block, f"README block {number}", "exec"), namespace)
        except Exception as exc:  # pragma: no cover - the message names the block
            pytest.fail(f"README Python block {number} failed: {exc!r}\n{block}")
    for name in ("cleaned.csv", "report.html", "cleaned_dataset.csv", "eda_report.html"):
        assert os.path.getsize(workdir / name) > 0
    assert namespace["list_sheets"]("sales.xlsx") == ["2023", "2024"]  # type: ignore[operator]


def test_readme_has_no_prerelease_wording() -> None:
    lowered = README.lower()
    for phrase in ("beta", "not yet published", "once baba is published", "until then"):
        assert phrase not in lowered, phrase
    assert "pip install baba" in README
    # 0.6.2: one installation gives the library and the GUI; the old extras are gone.
    for obsolete in ("baba[gui]", "baba[all]", "gui extra", "optional pyside6"):
        assert obsolete not in lowered, obsolete
    assert "\nbaba\n```" in README  # the primary GUI command is documented


def test_readme_links_and_images_are_absolute() -> None:
    targets = re.findall(r'(?:src|href)="([^"]+)"', README) + re.findall(r"\]\(([^)]+)\)", README)
    relative = [t for t in targets if not t.startswith(("https://", "mailto:"))]
    assert relative == [], relative  # relative links do not work on PyPI
