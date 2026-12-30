# Baba logic and output validation

30 December 2026. Results of Baba were compared with separate calculations in NumPy, pandas and SciPy, or with values worked out by hand. The scripts were written for this audit and do not use the repository tests.

## Results, Python 3.12

| Area | PyPI 0.9.1: passed / failed | Final package: passed / failed |
|---|---|---|
| Statistics, percentiles, correlation, outliers | 566 / 0 | 566 / 0 |
| Cleaning operations | 311 / 7 | 316 / 2 |
| Feature engineering | 215 / 2 | 215 / 2 |
| Validation rules | 46 / 4 | 46 / 4 |
| Import, export, reports, projects | 107 / 6 | 110 / 0 |
| Quality checks, score, keys | 121 / 4 | 122 / 3 |
| Charts | 209 / 8 | 217 / 0 |

### The 11 checks that still fail

Each was looked at. In all of them the expectation in the audit script was wrong or stricter than the documented behaviour. They were left in the count on purpose.

| Checks | Why Baba is right |
|---|---|
| Cleaning, 2 | The script expected `map_categories` to work on numbers. It is now refused with a pointer to `replace_values` |
| Features, 2 | A row without a group gets the overall value, as documented. `9**9**9**9` was expected to raise an error; Baba gives missing values with a warning and does not hang |
| Rules, 4 (2 rules) | The script expected another outcome for a tolerance and another way of counting repeated values |
| Quality, 3 | 20% missing is below the documented 30% threshold; a score difference of 0.01; a date step stops at unreadable dates by design |

## Defects found and fixed

| No. | Priority | Defect in 0.9.1 | Cause | Fix |
|---|---|---|---|---|
| D1 | P1 | Histograms, pair plots, reports and project export fail for large numbers close together. With NumPy 2.2 a request for 1.07 PiB of memory | Bin limits taken from NumPy, which cannot separate such values | Own bin limits that respect float precision |
| D2 | P2 | Exporting cells that hold lists fails | The search for formulas took the first element of a list as if it were text | Only text cells are searched for formulas |
| D3 | P2 | Quality score fails for interval columns | Intervals were taken for text, and the text check then had fewer values than the column | Columns with values that are not text are compared by type |
| D4 | P2 | Number columns stored as objects are offered median, mean and outlier steps that always fail | The proposal and the step used different type tests | The steps accept columns that hold only numbers |
| D5 | P2 | Title case writes "It'S" and "3Rd" | `str.title` | Own word rule |
| D6 | P2 | Swapping or chaining categories is reported as failed although the data is right | The check looked for the old names afterwards | A value that is itself the result of another replacement may remain |
| D7 | P2 | `map_categories` on numbers does nothing and reports success | No type test | Refused with advice |
| D8 | P3 | Imputing rounds integers above 2^53 | Calculation in floats | Exact calculation; a warning if the mean is not whole |
| D9 | P3 | A rule with minimum above maximum fails every record | No check of the limits | Reported as not checkable, with the reason |
| D10 | P3 | A scatter chart of values near ±1e308 fails | Overflow in the axis range | Clear message |
| D11 | P3 | Advice about unreadable numbers and dates is wrong | Text did not match the safe default | Text corrected, default unchanged |
| D14 | P3 | A standardised column gets a coefficient of variation in the quadrillions | Division by a mean that is only rounding error | No value in that case |

D12 and D13 concern the interface: see `BABA_GUI_UX_AUDIT.md`.

## Exported files

| File | Check |
|---|---|
| CSV, XLSX | Read back and compared with the data; text that looks like a formula is protected |
| HTML report | Opened in Edge; the upper part was looked at, all 17 sections are listed |
| PDF report | 14 pages; pages 1–8 were looked at |
| Logs, rules, plan, pipeline, project | Written; rules, plan and pipeline loaded again |

## Remaining

- R1: a column with less than 30% missing gives no quality finding. It is visible in Overview, Analyze and Cleaning. Documented, but easy to misread.
- R5: reports contain the full path of the source file. Remove or shorten it if reports are to be shared.
- R7: `impute_by_group` still calculates in floats (rounding above 2^53) and refuses number columns stored as objects.
