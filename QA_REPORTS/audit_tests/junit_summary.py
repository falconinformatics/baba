"""Summarise JUnit XML files into Markdown tables (audit helper, not a test).

Usage: python junit_summary.py <junit.xml> [<junit.xml> ...]
Prints totals per file and per test module, then every non-passing test.
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict


def status(case: ET.Element) -> str:
    for tag in ("failure", "error", "skipped"):
        if case.find(tag) is not None:
            return {"failure": "FAIL", "error": "ERROR", "skipped": "SKIP"}[tag]
    return "PASS"


def main(paths: list[str]) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    for path in paths:
        root = ET.parse(path).getroot()
        cases = list(root.iter("testcase"))
        total = Counter(status(c) for c in cases)
        secs = sum(float(c.get("time", 0)) for c in cases)
        print(f"\n### {path}\n")
        print(f"Total {len(cases)}: " + ", ".join(f"{k} {v}" for k, v in sorted(total.items())) + f"; summed test time {secs:.1f} s\n")
        per = defaultdict(Counter)
        for c in cases:
            per[c.get("classname", "").rsplit(".", 1)[-1] if "." in c.get("classname", "") else c.get("classname", "")][status(c)] += 1
        print("| Module | Tests | PASS | FAIL | ERROR | SKIP |\n|---|---|---|---|---|---|")
        for mod, cnt in sorted(per.items()):
            print(f"| {mod} | {sum(cnt.values())} | {cnt['PASS']} | {cnt['FAIL']} | {cnt['ERROR']} | {cnt['SKIP']} |")
        bad = [c for c in cases if status(c) != "PASS"]
        if bad:
            print("\n| Status | Test | Message |\n|---|---|---|")
            for c in bad:
                el = next(e for e in c if e.tag in ("failure", "error", "skipped"))
                msg = (el.get("message") or "").replace("|", "\\|").replace("\n", " ")[:160]
                print(f"| {status(c)} | {c.get('classname')}::{c.get('name')} | {msg} |")


if __name__ == "__main__":
    main(sys.argv[1:])
