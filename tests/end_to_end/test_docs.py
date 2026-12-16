"""The documentation stays correct: every example runs and every link resolves."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = sorted((ROOT / "docs").glob("*.md"))
LINKED_FILES = [ROOT / "README.md", ROOT / "SECURITY.md", *DOCS]
GITHUB = "https://github.com/falconinformatics/baba/"
RAW = "https://raw.githubusercontent.com/falconinformatics/baba/main/"


def _python_blocks(path: Path) -> list[str]:
    return re.findall(r"```python\n(.*?)```", path.read_text(encoding="utf-8"), flags=re.S)


def _slug(heading: str) -> str:
    """The anchor GitHub generates for a Markdown heading."""
    text = re.sub(r"[`*_]", "", heading.strip().lower())
    text = "".join(c for c in text if c in " -" or unicodedata.category(c)[0] in "LN")
    return text.replace(" ", "-")


def _anchors(path: Path) -> set[str]:
    text = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)
    return {_slug(h) for h in re.findall(r"^#{1,6} +(.+?) *$", text, flags=re.M)}


def _links(path: Path) -> list[str]:
    text = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)
    return re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:href|src)="([^"]+)"', text)


def _local_target(source: Path, link: str) -> tuple[Path, str] | None:
    """Resolve a link to a file in this repository, or None for an external link."""
    target, _, anchor = link.partition("#")
    if link.startswith(RAW):
        return ROOT / target.removeprefix(RAW), anchor
    if link.startswith(GITHUB):
        rest = target.removeprefix(GITHUB)
        match = re.match(r"(?:blob|tree)/main/(.+)", rest)
        if match:
            return ROOT / match.group(1), anchor
        if rest in ("", "issues") or rest.startswith("actions/"):
            return None
        return ROOT / rest, anchor  # unexpected form: will be reported as missing
    if link.startswith(("https://", "http://", "mailto:")):
        return None
    if not target:  # same-page anchor
        return source, anchor
    return (source.parent / target).resolve(), anchor


# DEVELOPMENT.md shows code templates for contributors, not runnable examples.
RUNNABLE = [p for p in DOCS if p.name != "DEVELOPMENT.md"]


@pytest.mark.parametrize("path", RUNNABLE, ids=lambda p: p.name)
def test_documentation_examples_run(
    path: Path, workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(workdir)
    namespace: dict[str, object] = {}
    for number, block in enumerate(_python_blocks(path), start=1):
        try:
            exec(compile(block, f"{path.name} block {number}", "exec"), namespace)
        except Exception as exc:  # pragma: no cover - the message names the block
            pytest.fail(f"{path.name} Python block {number} failed: {exc!r}\n{block}")


@pytest.mark.parametrize("path", LINKED_FILES, ids=lambda p: p.name)
def test_documentation_links_resolve(path: Path) -> None:
    problems = []
    for link in _links(path):
        resolved = _local_target(path, link)
        if resolved is None:
            continue
        target, anchor = resolved
        if not target.exists():
            problems.append(f"{link}: {target} does not exist")
        elif anchor and target.suffix == ".md" and anchor not in _anchors(target):
            problems.append(f"{link}: no heading #{anchor} in {target.name}")
    assert problems == []


def test_every_guide_is_listed_in_the_documentation_index() -> None:
    index = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    for path in DOCS:
        if path.name != "README.md":
            assert f"({path.name})" in index, path.name


def test_documentation_uses_only_the_baba_launcher() -> None:
    for path in DOCS:
        text = path.read_text(encoding="utf-8")
        # the only mention allowed is the CI check that the old launcher is gone
        for line in text.splitlines():
            if "baba-gui" in line:
                assert any(w in line for w in ("removes", "never", "no longer")), (path.name, line)
