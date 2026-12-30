# Baba performance report

30 December 2026. Intel i3-1005G1 (2 cores, 4 threads), 8 GB memory, Windows 10, Python 3.12, NumPy 2.6.0, pandas 3.1.2. Single runs through the Python interface, times in seconds. Other jobs sometimes ran beside them, so differences of some 10–20% mean nothing.

## PyPI 0.9.1

| Data | File | Load | Profile and quality | Clean | Report | CSV | XLSX | Total | Peak memory |
|---|---|---|---|---|---|---|---|---|---|
| 1,000 × 12 | 0.07 MB | 0.1 | 0.4 | 0.04 | 6.5 | 0.02 | 1.0 | 8.3 | 206 MB |
| 50,000 × 12 | 3.4 MB | 2.4 | 5.5 | 0.3 | 7.8 | 0.5 | 19.1 | 38.0 | 338 MB |
| 50,000 × 12, 60% missing | 1.8 MB | 1.3 | 4.1 | 0.3 | 3.0 | 0.1 | 2.1 | 11.2 | 145 MB |
| 1,000 × 300 | – | 3.0 | 5.1 | 1.9 | 15.3 | 0.6 | 8.3 | 37.2 | 222 MB |
| 100,000 × 4, many categories | – | 1.7 | 7.1 | – | 3.0 | – | 10.6 | 26.9 | 277 MB |
| 300,000 × 12 | 20.9 MB | 16.2 | 29.1 | 1.3 | 7.8 | 2.4 | not run | 67.3 | 382 MB |

The total also contains steps without a column here, such as the analysis after cleaning. A dash means that the value was not kept.

## Final package

| Data | Load | Profile and quality | Clean | Report | CSV | XLSX | Total | Peak memory |
|---|---|---|---|---|---|---|---|---|
| 1,000 × 12 | 0.1 | 0.5 | 0.04 | 7.2 | 0.1 | 2.4 | 10.7 | 205 MB |
| 50,000 × 12 | 2.7 | 5.8 | 0.3 | 8.0 | 0.4 | 14.9 | 34.7 | 338 MB |
| 50,000 × 12, 60% missing | 1.0 | 3.1 | 0.2 | 2.1 | 0.05 | 1.7 | 8.5 | 144 MB |

The fixes have no measurable cost. The three larger sets were not repeated.

## Window

| Action | Time |
|---|---|
| Start to visible window | 2.9 s (PyPI), 3.2 s (final). The very first start after installation took 35 s once |
| Open Overview, Explorer, Analyze | 0.7–0.9, 0.06, 0.13 s |
| Open Quality, Results | 0.3–1.2, 0.2–0.7 s |
| Report preview | 3.2–3.8 s |

Page times were measured with 400 rows.

## Findings

- Time grows about in proportion to the number of rows. No runaway memory use, except for defect D1, which is fixed.
- Loading is slower than `pandas.read_csv` (0.05 s for 50,000 rows) because Baba checks the type of every value.
- XLSX is the slowest export. The time is spent in openpyxl; for 8,000 rows Baba needed 2.7 s and pandas 4.1 s.
- Nothing was optimised: no measurement showed a fault that would justify the risk.
- Not measured: more than 300,000 rows, and the memory use of the window over many hours.
