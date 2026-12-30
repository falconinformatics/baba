# Cleaning and validation

BABA never changes data on its own initiative. It finds problems, proposes corrections, applies only what is safe or what you approve, and then checks that the result is explained by what it did. This page describes that model, every cleaning operation, the validation checks and the rules behind each quality finding.

## Contents

- [The safety model](#the-safety-model)
- [Working with cleaning plans](#working-with-cleaning-plans)
- [Cleaning operations](#cleaning-operations)
- [Operation outcomes and history](#operation-outcomes-and-history)
- [Validation](#validation)
- [Validation rules](#validation-rules)
- [Quality score](#quality-score)
- [Detection rules and thresholds](#detection-rules-and-thresholds)

## The safety model

- **The original is protected.** BABA keeps the data as loaded separately from the working copy and records a SHA-256 fingerprint of it. Validation fails if the original has changed. A DataFrame you pass in is copied and never modified, and the source file is only read.
- **Safe operations only by default.** `clean()` without a plan runs the six safe operations: remove invisible characters, trim whitespace, blank text to missing, drop empty columns, drop empty rows and drop exact duplicate rows. They fix representation without changing meaning.
- **Explicit approval for everything else.** Operations that can change the meaning of data (imputation, type conversion, date parsing, category mapping, outlier treatment, removing columns or rows by key, and so on) are skipped unless approved. Running one directly without approval raises `ApprovalRequiredError`. Approval in a plan file must be `true`, `false` or `null`; any other value is refused.
- **The whole plan is checked first.** `clean(plan)` validates every approved operation before running any: unknown parameter names, values outside an operation's allowed choices, missing required parameters and column names that are not in the data raise `CleaningError` or `ColumnNotFoundError`, and nothing is changed.
- **Atomic operations.** Each operation works on a copy. If it fails, the data stays exactly as it was before that operation, the failure is recorded, and the remaining operations continue (or stop, with `stop_on_error=True`).
- **Preview, undo and reset.** `preview_cleaning(plan)` shows what a plan or a single operation would change without running it. `undo()` takes back the last cleaning run or feature step together with its history entries. `reset()` returns the working data to the data as loaded and clears the history.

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

`suggest_cleaning()` lists the operations in an order in which no step spoils a later one: text and placeholders first, then types, duplicates and empty rows or columns, outliers, and missing values last, so that a placeholder such as `-999` or an outlier never influences an imputed mean. `clean()` runs a plan in the order in which it is given; `plan.in_run_order()` returns a copy of your own plan in the recommended order.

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
| `map_categories` | approval | required | `mapping` (required dict) | Replaces category values, for example `{"NY": "New York"}`. For numbers use `replace_values`. |
| `standardize_case` | approval | required (text) | `case` (`"lower"`; `"upper"`, `"title"`, `"capitalize"`) | Converts text case. |
| `convert_type` | approval | required | `target` (required: `"numeric"`, `"integer"`, `"string"`, `"boolean"`, `"category"`), `errors` (`"raise"` or `"coerce"`), `thousands_separator` (none), `decimal_separator` (`"."`) | Converts column types. With `errors="raise"` any value that cannot be converted fails the operation; `"coerce"` turns it into a missing value and warns. Infinite values cannot become integers; replace them with missing values first. A separator must stand where a thousands separator can stand (`1,234`, `12,34,567`): with `thousands_separator=","`, the value `1,5` cannot be converted instead of becoming 15. |
| `parse_dates` | approval | required | `format` (detected; for example `"%d/%m/%Y"`), `errors` (`"raise"` or `"coerce"`) | Converts text to dates. An ambiguous day/month format is never guessed: pass `format`. |
| `treat_outliers` | approval | required (numeric) | `method` (`"iqr"` or `"zscore"`), `action` (`"clip"`, `"set_missing"` or `"remove_rows"`) | Clips, blanks or removes values outside the bounds. Infinite values are not treated as outliers and are left unchanged (with a warning); a column with no outliers keeps its values and type. |
| `replace_values` | approval | required | `mapping` (required dict) | Replaces exact values, for example `{"M": "Male"}`. |
| `find_replace_text` | approval | required (text) | `find` (required), `replacement` (`""`), `regex` (`False`), `match_case` (`True`) | Replaces text inside values. |
| `invalid_to_missing` | approval | required | `min`, `max`, `pattern` (none) | Turns values outside a range, or that do not match a pattern, into missing values. |
| `standardize_units` | approval | required (text) | `factors` (required dict, for example `{"kg": 1, "g": 0.001}`), `no_unit_factor` (none), `errors` (`"raise"` or `"coerce"`) | Converts numbers with units to plain numbers in one unit. `1,250 g` is read as 1250; `1,5 kg` has no readable number, because its comma is not a thousands separator. |
| `clean_identifier` | approval | required | `remove` (`" -"`), `case` (`"upper"`; `"lower"`, `"keep"`), `width` (none) | Writes codes the same way; `width` pads with leading zeros. |
| `parse_dates_mixed` | approval | required | `formats` (required list, tried in order), `errors` (`"raise"` or `"coerce"`) | Converts a column written in several date formats. |
| `round_numbers` | approval | required (numeric) | `decimals` (required) | Rounds numbers. |
| `impute_by_group` | approval | required (numeric) | `group_by` (required), `statistic` (`"median"` or `"mean"`) | Fills missing values with the statistic of the group; a group without values stays missing. |
| `drop_sparse_rows` | approval | optional | `missing_percent` (`50.0`) | Removes rows with at least this share of missing cells. |

Whole numbers keep every digit: when a value is blanked in a column of integers above 2^53, or such text is converted, the column becomes a nullable integer column instead of a rounded decimal one.

A preview uses the same code as the real run:

```python
from baba import BABA
from baba.cleaning import CleaningOperation

b = BABA("customers.csv")
preview = b.preview_cleaning(CleaningOperation("impute_median", ["age"]))
print(preview.describe())  # nothing has changed yet
```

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

When features were added, the check `no_unexpected_column_loss` accepts exactly the columns recorded in the feature history.

## Validation rules

The checks above show that nothing unexplained happened to the data. Whether the data is right for its purpose is something only you can say, with rules. A rule has a kind, columns, parameters, a severity (`"error"` fails, `"warning"` only warns) and a tolerance (the percentage of violations that is still accepted as a warning).

| Kind | Parameters | Holds when |
|---|---|---|
| `not_missing` | `max_percent` (`0`) | At most this percentage of the values is missing. |
| `unique` | none | No combination of the columns repeats. |
| `range`, `date_range` | `min`, `max` | Present values lie in the range (limits included; a date without a time stands for its whole day). |
| `allowed_values` | `values`, `case_sensitive` (`True`) | Present values are in the list. Surrounding spaces count as a difference, also when letter case is ignored. |
| `pattern` | `pattern` | Present values match the regular expression from start to end. |
| `data_type` | `type` (`"numeric"`, `"text"`, `"boolean"`, `"datetime"`) | Present values are of this type. |
| `text_length` | `min`, `max` | The number of characters lies in the range. |
| `compare_columns` | `operator` (`"<="`) | The first column compares to the second as stated. |
| `expression` | `expression` | A condition over columns is true, for example `` `end` >= `start` ``. |
| `reference` | `values`, or `file` and `file_column` | Present values exist in the reference list or file. |
| `row_count` | `min`, `max` | The number of rows lies in the range. |
| `schema` | `expected`, `allow_extra` (`True`), `same_order` (`False`) | The expected columns are present. |

A rule over several columns counts records: a record that breaks it in two columns is one violation. A rule about a column that does not exist is reported as an error, never as passed. Conditions use a small expression language (arithmetic, comparisons, `and`, `or`, `not`, `in` and functions such as `length`, `year` or `contains`); they cannot run Python code. Decimal numbers that differ by no more than 1 in 10^12 count as equal, so `` `net` + `tax` == `total` `` does not fail because of the way computers store decimals; whole numbers are compared exactly. `pattern`, `text_length` and `allowed_values` read a number the way the table shows it: 12345, not 12345.0.

```python
from baba import BABA
from baba.validation.rules import ValidationRule, rules_from_json, rules_to_json

b = BABA("customers.csv")
b.set_rules(
    [
        ValidationRule("range", ["age"], {"min": 0, "max": 120}),
        ValidationRule("not_missing", ["name"], severity="warning"),
    ]
)
report = b.validate_rules()
print(report.status)
print(report.to_frame()[["status", "rule", "violations"]])

text = rules_to_json(b.rules)  # keep the rules for the next version of the data
b.set_rules(rules_from_json(text))
```

`suggest_rules()` proposes rules that describe the data as it is. They pass today by design, so they are useful for the next version of the data, not as proof that this one is right.

## Quality score

`quality_score()` gives a share from 0 to 100 for each dimension. The overall score is the weighted mean of the dimensions that could be assessed.

| Dimension | Weight | Share of … |
|---|---|---|
| Completeness | 25% | cells that hold a value |
| Validity | 25% | present values that are usable: no placeholders, no infinite values, readable as the type of the column |
| Uniqueness | 15% | non-empty rows that do not repeat an earlier row |
| Consistency | 15% | present values written like the rest of the column (spaces, spelling, units, types) |
| Integrity | 10% | records whose identifier is present and unique; not assessed without an identifier column |
| Accuracy (your rules) | 10% | records that satisfy your validation rules; not assessed without rules |

A cell counts in one dimension only: missing first, then invalid, then inconsistent. Statistical findings (outliers, skewness, dominant categories) describe the data and do not lower the score. The score counts affected cells and records, so a few serious errors in a large table lower it only slightly: read it together with the findings.

## Detection rules and thresholds

`check_quality()` (and the Quality Inspection page of the desktop application) uses these rules. Thresholds written as `config.…` are [`BABAConfig`](api-reference.md#configuration) fields.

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
| Potential identifiers | At least `config.identifier_min_rows` values, whole numbers or short text, unique per row (or an identifier-like name with 95% distinct values). Dates and numbers with decimals are never identifiers. Never proposed for imputation. | Info |
| High missingness | Missing share at or above `config.high_missing_threshold` (50%). | High |
| Moderate missingness | At or above `config.moderate_missing_threshold` (30%) but below the high threshold. | Medium |
| Placeholder values | Text such as `?`, `-`, `n/a`, `null`, `unknown`, `none`, `missing`, `#N/A`. | Medium |
| Sentinel codes | Numbers such as -999, 9999 or 999999 far outside the rest of the column (more than 3 IQR beyond the quartiles; at least 10 values). | Medium |
| Infinite values | `inf` or `-inf` in numeric data. | Medium |
| High-cardinality text | More than `config.categorical_max_distinct` distinct values and a distinct ratio of at least `config.high_cardinality_ratio`. | Info |
| Outliers (reported only) | IQR: outside Q1 − `config.iqr_multiplier`·IQR to Q3 + `config.iqr_multiplier`·IQR. Z-score: more than `config.zscore_threshold` standard deviations from the mean. Needs at least `config.min_obs_outliers` finite values, 3 distinct values and a non-zero spread. | — |
| Sparse rows | At least `config.sparse_row_threshold` percent of the cells of a row are missing, but not all. | Low |
| Mixed units | A text column whose numbers carry more than one unit (`1 kg`, `900 g`). | Medium |
| Mixed date formats | Values of one text column written in different date formats. | Medium |
| Repeated or missing identifiers | An identifier column with values used by more than one distinct record, or without a value. | High or medium |
| Unusual dates | Dates before 1900 or in the future. | Low |
| Near-constant columns, dominant category | One value holds at least `config.near_constant_ratio`, or `config.imbalance_ratio`, of the values. | Info |
| Strongly skewed | Absolute skewness of at least `config.strong_skewness` in a column with more than two different values. | Info |
| Duplicate columns, strongly correlated columns | Two columns with the same content, or a correlation of at least 0.95. | Low or info |

Findings that can be fixed without changing meaning (trimming, invisible characters, empty rows and columns, exact duplicates, blank text) are safe; everything else is proposed and needs your approval.
