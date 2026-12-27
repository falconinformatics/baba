"""Audit performance benchmark for Baba (not collected by pytest: no test_ prefix).

Usage:  python perf_benchmark.py <rows> <workdir>
Generates a messy synthetic CSV with <rows> rows and 12 columns in <workdir>, then
times each public stage in this fresh process and reports peak working set
(Windows GetProcessMemoryInfo) after each stage. Prints one JSON line.
"""

from __future__ import annotations

import ctypes
import json
import sys
import time
from ctypes import wintypes
from pathlib import Path

import numpy as np
import pandas as pd


class PMC(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def mem_mb() -> tuple[float, float]:
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    fn = ctypes.windll.psapi.GetProcessMemoryInfo
    fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    fn.restype = wintypes.BOOL
    if not fn(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        raise OSError("GetProcessMemoryInfo failed")
    return pmc.WorkingSetSize / 2**20, pmc.PeakWorkingSetSize / 2**20


def make(n: int, path: Path) -> None:
    rng = np.random.default_rng(7)
    age = rng.integers(18, 90, n).astype(float)
    age[rng.random(n) < 0.07] = np.nan
    city = rng.choice(["London", "london", " Paris", "Paris", "New-York", "New York", None], n)
    df = pd.DataFrame(
        {
            "id": np.arange(n),
            "age": age,
            "income": rng.lognormal(10, 0.6, n).round(2),
            "city": city,
            "joined": pd.Timestamp("2020-01-01") + pd.to_timedelta(rng.integers(0, 1500, n), "D"),
            "score": rng.normal(5, 2, n).round(3),
            "status": rng.choice(["yes", "no", "Y", "N"], n),
            "code": rng.choice(["A1", "B2", "?", "unknown", "C3"], n),
            "empty": [None] * n,
            "const": ["k"] * n,
            "note": rng.choice(["ok", "   ", "check this", ""], n),
            "sentinel": np.where(rng.random(n) < 0.05, -999, rng.normal(50, 5, n)),
        }
    )
    dup = df.iloc[: max(1, n // 100)]
    pd.concat([df, dup]).to_csv(path, index=False)


def main() -> None:
    n = int(sys.argv[1])
    work = Path(sys.argv[2])
    work.mkdir(parents=True, exist_ok=True)
    src = work / f"perf_{n}.csv"
    t0 = time.perf_counter()
    make(n, src)
    gen_s = time.perf_counter() - t0
    out: dict[str, object] = {"rows": n, "file_mb": round(src.stat().st_size / 2**20, 2), "gen_s": round(gen_s, 2)}
    base = mem_mb()[0]
    t = time.perf_counter()
    import baba  # noqa: PLC0415

    out["import_s"] = round(time.perf_counter() - t, 3)
    stages = []

    def stage(name, fn):
        t1 = time.perf_counter()
        r = fn()
        dt = time.perf_counter() - t1
        cur, peak = mem_mb()
        stages.append({"stage": name, "s": round(dt, 3), "rss_mb": round(cur, 1), "peak_mb": round(peak, 1)})
        return r

    b = stage("load", lambda: baba.BABA(src))
    stage("analyze", b.analyze)
    stage("analyze_cached", b.analyze)
    stage("check_quality", b.check_quality)
    stage("suggest_cleaning", b.suggest_cleaning)
    stage("clean_safe", b.clean)
    stage("validate", b.validate)
    stage("export_csv", lambda: b.export(work / f"out_{n}.csv"))
    if n <= 200_000:
        stage("export_xlsx", lambda: b.export(work / f"out_{n}.xlsx"))
    stage("report_no_charts", lambda: b.generate_report(work / f"rep_{n}.html", include_charts=False))
    stage("report_charts", lambda: b.generate_report(work / f"repc_{n}.html"))
    # repeated-operation growth: reset+clean+analyze 5x
    for i in range(5):
        stage(f"cycle{i}", lambda: (b.reset(), b.clean(), b.analyze(), b.check_quality()))
    out["baseline_mb"] = round(base, 1)
    out["stages"] = stages
    print(json.dumps(out))


if __name__ == "__main__":
    main()
