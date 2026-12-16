# Cleaning and validation

BABA never changes data on its own initiative. It finds problems, proposes corrections, applies only what is safe or what you approve, and then checks that the result is explained by what it did. This page describes that model, every cleaning operation, the validation checks and the rules behind each quality finding.

## Contents

- [The safety model](#the-safety-model)
- [Working with cleaning plans](#working-with-cleaning-plans)
- [Cleaning operations](#cleaning-operations)
- [Operation outcomes and history](#operation-outcomes-and-history)
- [Validation](#validation)
- [Detection rules and thresholds](#detection-rules-and-thresholds)

## The safety model

- **The original is protected.** BABA keeps the data as loaded separately from the working copy and records a SHA-256 fingerprint of it. Validation fails if the original has changed. A DataFrame you pass in is copied and never modified, and the source file is only read.
- **Safe operations only by default.** `clean()` without a plan runs the six safe operations: remove invisible characters, trim whitespace, blank text to missing, drop empty columns, drop empty rows and drop exact duplicate rows. They fix representation without changing meaning.
- **Explicit approval for everything else.** Operations that can change the meaning of data (imputation, type conversion, date parsing, category mapping, outlier treatment, removing columns or rows by key, and so on) are skipped unless approved. Running one directly without approval raises `ApprovalRequiredError`. Approval in a plan file must be `true`, `false` or `null`; any other value is refused.
- **The whole plan is checked first.** `clean(plan)` validates every approved operation before running any: unknown parameter names, values outside an operation's allowed choices, missing required parameters and column names that are not in the data raise `CleaningError` or `ColumnNotFoundError`, and nothing is changed.
- **Atomic operations.** Each operation works on a copy. If it fails, the data stays exactly as it was before that operation, the failure is recorded, and the remaining operations continue (or stop, with `stop_on_error=True`).
- **Reset at any time.** `reset()` returns the working data to the data as loaded and clears the history.

## Working with cleaning plans

```python
from baba import BABA

baba = BABA("customers.csv")
quality = baba.check_quality()
print(quality.to_frame()[["severity", "title", "columns"]])

plan = baba.suggest_cleaning()  # safe operations come pre-approved
for op in plan:
    print(op.op_id, op.category, op.describe(), "|", op.risks)

if plan.approval_operations:
    plan.approve(plan.approval_operations[0].op_id)  # approve a recommendation
plan.add("impute_median", ["age"]).approve()  # add your own operation
plan.add("parse_dates", ["joined"], format="%d/%m/%Y").approve()

result = baba.clean(plan)  # approved operations run in order
print(result.summary())
print(baba.history.to_frame()[["operation", "status", "affected_cells"]])
baba.reset()  # back to the data as loaded
```

A plan can also be built from scratch, saved as JSON and loaded again (`plan.to_json()`, `CleaningPlan.from_json(text)`):

```python
from baba import BABA, CleaningPlan

b = BABA("customers.csv")
plan = CleaningPlan()
plan.add("trim_whitespace", ["name"])  # safe: approved automatically
plan.add("standardize_case", ["city"], case="title").approve()
plan.add("parse_dates", ["joined"], format="%d/%m/%Y").approve()
plan.add("impute_median", ["age"], approved=True)
plan.add("drop_columns", ["name"])  # approval needed, not given: skipped

saved = plan.to_json()
result = b.clean(CleaningPlan.from_json(saved))
print([(r.operation, r.status) for r in result.records])
```

## Cleaning operations

Add an operation with `plan.add(operation, columns, **parameters)`. Safe operations are pre-approved; the others need `plan.approve(op_id)` (or `approved=True`). Values in parentheses are the defaults.

| Operation | Approval | Columns | Parameters | What it does |
|---|---|---|---|---|
| `trim_whitespace` | safe | optional (text columns) | none | Removes leading and trailing whitespace. |
| `whitespace_to_missing` | safe | optional | none | Turns empty and whitespace-only text into missing values. |
| `normalize_unicode_spaces` | safe | optional | none | Removes zero-width characters, bidirectional and other format controls, soft hyphens, control characters (except tab and line breaks) and Unicode tag characters, and replaces no-break and other special spaces with plain spaces. |
| `drop_empty_rows` | safe | optional | none | Removes rows in which every value is missing. |
| `drop_empty_columns` | safe | optional | none | Removes columns in which every value is missing. |
| `drop_duplicates` | safe | none (whole rows) | none | Removes exact duplicate rows, keeping the first. |
| `drop_duplicates_by_keys` | approval | required | `keep` (`"first"`; or `"last"`) | Removes rows that repeat the values of the key columns. |
| `drop_columns` | approval | required | none | Removes the columns (never all of them). |
| `drop_missing_rows` | approval | required | none | Removes rows with a missing value in the columns. |
| `impute_mean` | approval | required (numeric) | none | Fills missing values with the mean. |
| `impute_median` | approval | required (numeric) | none | Fills missing values with the median. |
| `impute_mode` | approval | required | none | Fills missing values with the most frequent value. |
| `fill_value` | approval | required | `value` (required) | Fills missing values with a value you choose. |
| `fill_missing_category` | approval | required (text) | `label` (`"Missing"`) | Fills missing text with a label. |
| `replace_with_missing` | approval | required | `values` (required list) | Turns placeholder values such as `"?"`, `-999` or `inf` into missing values. |
| `map_categories` | approval | required | `mapping` (required dict) | Replaces category values, for example `{"NY": "New York"}`. |
| `standardize_case` | approval | required (text) | `case` (`"lower"`; `"upper"`, `"title"`, `"capitalize"`) | Converts text case. |
| `convert_type` | approval | required | `target` (required: `"numeric"`, `"integer"`, `"string"`, `"boolean"`, `"category"`), `errors` (`"raise"` or `"coerce"`), `thousands_separator` (none), `decimal_separator` (`"."`) | Converts column types. With `errors="raise"` any value that cannot be converted fails the operation; `"coerce"` turns it into a missing value and warns. Infinite values cannot become integers; replace them with missing values first. |
| `parse_dates` | approval | required | `format` (detected; for example `"%d/%m/%Y"`), `errors` (`"raise"` or `"coerce"`) | Converts text to dates. An ambiguous day/month format is never guessed: pass `format`. |
| `treat_outliers` | approval | required (numeric) | `method` (`"iqr"` or `"zscore"`), `action` (`"clip"`, `"set_missing"` or `"remove_rows"`) | Clips, blanks or removes values outside the bounds. Infinite values are not treated as outliers and are left unchanged (with a warning); a column with no outliers keeps its values and type. |

## Operation outcomes and history

Each executed operation is recorded as:

| Status | Meaning |
|---|---|
| `success` | It changed the data. |
| `skipped` | It ran cleanly but found nothing to change. |
| `failed` | It raised an error; the data is as it was before it. |

`CleaningResult.succeeded`, `.no_change` and `.failed` list them, and `summary()` counts them (`succeeded`, `no_change`, `failed`, `skipped_unapproved`). The history (`baba.history`) records every executed operation with its parameters, affected rows and cells, timing and a post-condition check, and only ever describes changes that were actually applied. `export_cleaning_log()` writes it as CSV. The history contains operation names, columns, counts and the parameters you set (for example a fill value or a category mapping), not dataset cells.

## Validation

`validate()` compares the original and the current data and checks that the cleaning history explains every difference. `ValidationReport.passed` is true when no error-level check failed; warnings do not fail validation.

| Check | Level | Passes when |
|---|---|---|
| `original_unchanged` | error | The original dataset still matches its fingerprint. |
| `no_unexpected_row_loss` | error | Every removed row is accounted for by a recorded operation. |
| `no_unexpected_column_loss` | error | Every removed column is accounted for, and no column was added. |
| `untouched_columns_unchanged` | error | Columns that no operation targeted are identical to the original. |
| `operations_verified` | warning | Every operation passed its post-condition check. |
| `no_failed_operations` | warning | All executed operations succeeded. |
| `data_types_valid` | warning | No column acquired mixed value types. |

The report also holds a before/after metrics table (`comparison`), the type changes (`dtype_changes`) and warnings for distribution shifts.

```python
from baba import BABA

baba = BABA("customers.csv")
baba.clean()
validation = baba.validate()
print(validation.passed)
print(validation.comparison)
print(validation.checks_frame())
```

## Detection rules and thresholds

`check_quality()` (and the Quality page of the desktop application) uses these rules. Thresholds written as `config.…` are [`BABAConfig`](api-reference.md#configuration) fields.

| Finding | Rule | Severity |
|---|---|---|
| Duplicate rows | A row identical to an earlier row. | High from 10% of rows, otherwise medium |
| Empty rows / columns | Every value missing. | Low |
| Whitespace-only text | Text that is blank after trimming. | Medium |
| Leading/trailing whitespace | Text that changes when trimmed. | Low |
| Invisible characters | Zero-width and bidirectional characters, soft hyphens, control characters other than tab and line breaks, Unicode tag characters, and special spaces such as the no-break space. | Low |
| Inconsistent casing / representation | Text values that become the same after case, spacing and punctuation are ignored (only columns with at most `config.max_frequency_table` distinct values). There is no fuzzy matching. | Medium |
| Mixed types | A column holding numbers and text (or other mixes). | Medium |
| Numeric stored as text | At least `config.numeric_text_threshold` of the text values parse as numbers (decimal commas and thousands separators included). Leading zeros are reported as likely codes and never proposed for conversion. | Low or medium |
| Dates stored as text | At least `config.date_text_threshold` of the values match one explicit format of a fixed list (ISO dates and times, `dd/mm/yyyy`, `mm/dd/yyyy`, `dd-mm-yyyy`, `dd.mm.yyyy`, `yyyy/mm/dd`, and month-name formats such as `12 Mar 2024`). | Low |
| Ambiguous dates | Every value fits both `dd/mm` and `mm/dd` readings; BABA never chooses. | Medium |
| Invalid dates | Values that look like dates but do not parse. | Medium |
| Constant columns | The same value in every row. | Low |
| Potential identifiers | At least `config.identifier_min_rows` values, whole numbers or short text, unique per row (or an identifier-like name with 95% distinct values). Never proposed for imputation. | Info |
| High missingness | Missing share at or above `config.high_missing_threshold` (50%). | High |
| Moderate missingness | At or above `config.moderate_missing_threshold` (30%) but below the high threshold. | Medium |
| Placeholder values | Text such as `?`, `-`, `n/a`, `null`, `unknown`, `none`, `missing`, `#N/A`. | Medium |
| Sentinel codes | Numbers such as -999, 9999 or 999999 far outside the rest of the column (more than 3 IQR beyond the quartiles; at least 10 values). | Medium |
| Infinite values | `inf` or `-inf` in numeric data. | Medium |
| High-cardinality text | More than `config.categorical_max_distinct` distinct values and a distinct ratio of at least `config.high_cardinality_ratio`. | Info |
| Outliers (reported only) | IQR: outside Q1 − `config.iqr_multiplier`·IQR to Q3 + `config.iqr_multiplier`·IQR. Z-score: more than `config.zscore_threshold` standard deviations from the mean. Needs at least `config.min_obs_outliers` finite values, 3 distinct values and a non-zero spread. | — |

Findings that can be fixed without changing meaning (trimming, invisible characters, empty rows and columns, exact duplicates, blank text) are safe; everything else is proposed and needs your approval.
