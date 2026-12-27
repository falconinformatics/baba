# Bug fix report, Baba 0.9.1

Defects found and fixed during the readiness audit of 27 December 2026. Every row was reproduced before it was fixed. "Test" names the file with the regression test.

Severity: **high** = data could change or be wrong without notice; **medium** = wrong result in special cases, misleading or unsafe; **low** = inconvenience.

## Data integrity

| # | Severity | Component | Defect | Fix | Test |
|---|---|---|---|---|---|
| 1 | high | `io/reader.py` | Excel text cells became numbers: `00123` lost its zeros, `+44…` its sign, 20-digit numbers their last digits | Text cells follow the CSV rules; a note names the columns | `test_data_integrity_091.py` |
| 2 | high | `io/exporter.py` | XLSX export wrote 16 digits: 43% of random decimal numbers came back different | All 17 digits are written | same |
| 3 | high | `io/exporter.py` | Integers of 16 digits or more were rounded by Excel | Written as text, with a warning | same |
| 4 | high | `cleaning/` (3 operations) | Blanking one value in a column of integers above 2^53 rounded the others | Column becomes a nullable integer column | same |
| 5 | high | `cleaning/data_types.py` | Text to number rounded integers above 2^53 | Exact integers, or a warning or refusal | same |
| 6 | high | `cleaning/values.py` | `invalid_to_missing` with a pattern blanked valid whole numbers in columns with gaps (`12345.0`) | Numbers are matched as shown | same |
| 7 | high | `features/base.py` | Categories whose numbers differ after the sixth digit were merged | Labels keep every digit | same |
| 8 | high | `features/operations.py` | One-hot columns of two source columns could replace each other | Colliding names get a suffix | same |
| 9 | high | `expressions.py` | `0.1 + 0.2 == 0.3` failed, so correct records were reported as violations | Tolerance of 1 in 10^12; whole numbers exact | same |
| 10 | medium | `validation/rules.py` | A limit of NaN passed every record | Refused | same |
| 11 | medium | `validation/rules.py` | Patterns, lengths and allowed values read whole numbers as `12345.0` | Read as shown | same |
| 12 | medium | `features/operations.py` | Bins with narrow limits shared one label and were merged | Labels use as many digits as needed | same |
| 13 | medium | `cleaning/data_types.py` | Numbers to text wrote `12345.0` and `1e-07` | Written as shown | same |
| 14 | medium | `io/reader.py` | Too long decimals, `1e400` and `12E5` were read without notice | Kept as text or named in a note | same |

## Security

| # | Severity | Component | Defect | Fix | Test |
|---|---|---|---|---|---|
| 15 | medium | `engine.py` | The `name` of a project export could contain a path and write outside the chosen folder | `ConfigurationError` | same |

## Application and state

| # | Severity | Component | Defect | Fix | Test |
|---|---|---|---|---|---|
| 16 | medium | `gui/pages/eda.py` | After dataset B without dates was loaded, the Time tab still held the weekday chart of dataset A | Chart is cleared | `test_gui_workflow.py` |
| 17 | medium | `eda/visualization.py` | Very long column names overflowed titles and left no room for the plot (empty histogram) | Overlong names are shortened in the middle | `test_charts.py` |
| 18 | low | `gui/widgets/figure.py` | Name of the vertical axis of 3-D charts was cut off in narrow windows | Chart is drawn smaller there | `test_gui_workflow.py` |
| 25 | low | `charts/comparison.py` | Axis numbers touched in the Feature Engineering preview in a small window | Fewer axis numbers | `test_charts.py` |
| 19 | low | `engine.py` | `clean()` without any change created an undo step | No undo step | `test_data_integrity_091.py` |
| 20 | low | `cleaning/values.py` | Dates outside 1677 to 2262 stopped conversion with several formats | Supported with pandas 3, refused with pandas 2 | same |
| 21 | low | several | Infinite category, damaged pipeline, wrong formula arguments and date to boolean raised raw Python errors | Readable messages | same |
| 22 | low | `engine.py` | The validation report was still titled with the Baba name | "Validation report" | `test_data_integrity_091.py` |

## Compatibility

| # | Severity | Component | Defect | Fix | Test |
|---|---|---|---|---|---|
| 23 | medium | `eda/temporal.py`, `features/operations.py` | pandas 3.1 has marked `dayofweek` and `dayofyear` for removal; two tests failed with the newest pandas, so CI would have failed | Replaced with the names that also exist in pandas 2.2 | `test_charts.py` |
| 24 | low | `io/reader.py` | With pandas 2 the note about `1e400` was missing (the value itself was kept) | Note is given with every version | `test_data_integrity_091.py` |

## Introduced and fixed during this audit

- The check for unsafe project names (15) first raised an unhandled error while a name such as `a/b` was being typed on the Export page. The complete test run caught it; the page now shows the message instead.

## Outstanding

No known defect of high or medium severity. Open limitations are listed in [RELEASE_AUDIT_0.9.1.md](RELEASE_AUDIT_0.9.1.md).
