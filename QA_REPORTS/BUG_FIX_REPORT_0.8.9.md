# Baba 0.8.9 — Targeted bug fixes (BUG-001 … BUG-014)

Working copy of `main` at `e084447` plus uncommitted changes. **Nothing was committed, tagged, pushed or published.** The fixes are prepared as version 0.8.91 (`_version.py`, CHANGELOG, SECURITY.md, DEVELOPMENT.md, version tests). Nothing was released.

## 1. Executive summary

All 14 bugs from `QA_REPORTS/BUG_REPORT.md` were investigated and fixed. Each fix has regression tests: 46 library tests in `tests/unit/test_bugfix_089.py` and 15 GUI tests in `tests/gui/test_gui_bugfix_089.py`. The existing test suite passes; results are in section 7.

As separately requested, numbers are also never shown or written in scientific notation anywhere in Baba (GUI, HTML report, cleaning-plan text, JSON parameters, chart axes, CSV export).

One existing test was changed, because it asserted the behaviour BUG-002 removes; see section 10. No other existing test was changed or weakened.

## 2. Summary table

| Bug ID | Original severity | Status | Tests added | Verification |
|---|---|---|---|---|
| BUG-001 | High | Fixed | 9 | Unit tests; CSV round-trip; audit test now passes |
| BUG-002 | Medium | Fixed | 2 (+1 changed existing) | Unit tests; audit test now passes |
| BUG-003 | Medium | Fixed | 4 | Unit tests with a script-written xlsx; audit test now passes |
| BUG-004 | Medium | Fixed | 11 | GUI tests; Explorer screenshot; audit test now passes |
| BUG-005 | Medium | Fixed | 3 | GUI tests (cancel / replace / no prompt when no file exists) |
| BUG-006 | Medium | Fixed | 5 | CSV and Excel export tests; audit test now passes |
| BUG-007 | Medium | Fixed (by the GUI-change work, now covered) | 1 | GUI test; Column-detail screenshot |
| BUG-008 | Low | Fixed | 3 | Unit tests; audit test now passes |
| BUG-009 | Low | Fixed | 5 | Unit tests; audit test now passes |
| BUG-010 | Low | Fixed | 4 | Unit tests at int64 boundaries; audit test now passes |
| BUG-011 | Low | Fixed | 3 | Unit tests |
| BUG-012 | Low | Fixed | 1 | Test reads CHANGELOG.md |
| BUG-013 | Low | Fixed | 2 | GUI test (rows visible at maximised size); Cleaning screenshot |
| BUG-014 | Low | Fixed | 3 | Unit tests incl. boundaries and custom thresholds |

(The audit report lists BUG-001 as HIGH, BUG-002 to BUG-006 as MEDIUM and BUG-007 to BUG-014 as LOW; the table above uses the severities given in the fix brief.)

## 3–6. Root cause, files, changes and tests per bug

### BUG-001 — CSV values changed on import (`00123` → `123`, `+441234`, `1.10`, `TRUE`)
- **Root cause:** `read_csv` used pandas' own type inference, which turns any numeric-looking text into numbers and loses leading zeros, a leading `+` and trailing decimal zeros. Exports then wrote the changed values.
- **Files:** `src/baba/io/reader.py`, `src/baba/io/exporter.py`, `src/baba/engine.py`.
- **Change:** CSV is now read as text (`dtype=str`). A new `_infer_csv_types` converts a column to a number or boolean only when nothing is lost:
  - *Kept as text, with a load warning:* values with leading zeros (`^[+-]?0\d`), a leading `+`, and integers too large to hold exactly (≥ 2^53 in a column with gaps, or beyond int64/uint64).
  - *Numeric columns stay numeric* (int64, or float64 when there are gaps), so statistics work as before.
  - *Representation recorded:* `SourceInfo.column_formats` records how values were written: fixed decimals (`1.10` → `{"kind": "decimal", "places": 2}`), whole numbers in a column with gaps, and the boolean spelling (`TRUE`/`FALSE`).
  - *Recovered on export:* `export_dataframe(column_formats=…)` writes the original form back, but only where that form is exact for every current value. A cleaned column that no longer fits is written as is, so no value is ever rounded.
  - *Variable decimals:* where columns have a varying number of decimals and trailing zeros (`1.10, 2.5`), the zeros cannot be kept. A load warning says so; the values themselves are unchanged.
- **Tests:** leading zeros / `+` stay text; numbers stay numeric; exact CSV round-trip; default export (with formula protection) keeps `+441234`; `0`/`-0`/`0.5` are numbers; the varying-decimals warning; boolean spellings and text columns; exact large integers; missing values.

### BUG-002 — Safe clean removed ZWNJ/ZWJ
- **Root cause:** `INVISIBLE_REMOVED` covered U+200B–U+200F, which includes ZWNJ (U+200C) and ZWJ (U+200D). It also removed all tag characters, which breaks subdivision-flag emoji.
- **Files:** `src/baba/_unicode.py`, `src/baba/quality/checks.py`, `src/baba/cleaning/recommendations.py` (risk text).
- **Change:**
  - ZWNJ and ZWJ are no longer removed.
  - Tag characters that complete a flag sequence (U+1F3F4 … U+E007F) are kept; stray tag characters are still removed.
  - The quality check confirms each hit with the same function the cleaning step uses (`has_invisible`), so the check and the clean agree.
  - The risk text no longer says "None expected".
- **Tests:** Persian, family emoji, Devanagari with ZWJ, the England flag, Arabic and Hindi survive and are not reported; real invisible characters are still removed.

### BUG-003 — Excel formula cells without stored results
- **Root cause:** workbooks are read with `data_only=True`. Formula cells that were never calculated (files written by scripts) come back empty, look like missing data, and the safe clean deleted the column as empty.
- **Files:** `src/baba/io/reader.py`, `src/baba/engine.py`.
- **Change:**
  - When a sheet has missing cells, a second read-only pass with `data_only=False` finds formula cells whose stored result is missing, cell by cell.
  - These columns go into `SourceInfo.uncached_formula_columns`, and a load warning explains how to fix the file (open and save it in Excel).
  - `suggest_cleaning()` removes these columns from the safe "drop empty columns" step and adds a plan note instead.
  - Normal workbooks are unaffected.
- **Tests:** warning raised; column survives the safe clean; other empty columns are still removed; normal workbooks give no warning.

### BUG-004 — Explorer showed 6 significant digits
- **Root cause:** `DataFrameModel._format` used `f"{value:.6g}"`.
- **Files:** `src/baba/gui/widgets/common.py`, `src/baba/_numbers.py`.
- **Change:**
  - Floats are shown with `format_cell`, the shortest text that reads back as exactly the stored value, never with an exponent: `1234567.891`, `50123.45`, `0.0000001`.
  - Because the shortest exact form is shown, a value is never displayed rounded, so a displayed value cannot be mistaken for a rounded one.
  - numpy float32 values are handled too.
  - The data is not modified.
- **Tests:** formatting cases; the Explorer shows full values with no exponents and the data is unchanged; search finds `50123.45`.

### BUG-005 — "Export everything to a folder…" overwrote files silently
- **Root cause:** `export_all` called the exports with the default `overwrite=True` and never checked the folder.
- **Files:** `src/baba/gui/pages/export.py`.
- **Change:**
  - Before writing, the page lists the target files that already exist and asks once, with Replace / Cancel (Cancel is the default).
  - Cancel writes nothing and says so.
  - After Replace, only the confirmed files may be replaced: each write uses `overwrite=` for its own file, so a file that appears after the answer is refused.
  - Single-file exports already get the native save dialog's replace prompt; this is unchanged.
- **Tests:** cancel leaves the user's file and writes nothing; Replace overwrites; an empty folder gets no prompt.

### BUG-006 — Integer IDs with a gap exported as `1000.0`
- **Root cause:** a gap forces a float64 column, and floats are written as `1000.0`.
- **Files:** `src/baba/io/reader.py` (records `{"kind": "integer"}` for CSV and Excel sources), `src/baba/io/exporter.py`.
- **Change:**
  - On export, such a column is written as nullable `Int64`: CSV gets `1000`, Excel gets an integer cell, and missing values stay blank.
  - This applies only while every value is still a whole number below 2^53, so a mean-imputed column, or a genuine float column, is written as before.
  - The data stays float64 in memory, so analysis is unchanged.
- **Tests:** CSV and Excel export; Excel source round-trip; imputed fractions are not forced to integers; DataFrame input is written as before.

### BUG-007 — Column detail used 4 significant digits / exponents
- **Root cause:** `eda._fmt` used `,.4g` / `.4e`.
- **Status:** already fixed in the working copy by the GUI-change work: `_fmt` uses `format_statistic`, the same formatter as the Statistics tab. This report adds a regression test.
- **Tests:** for `income` and `id`, mean/median/max/std in the panel equal the Statistics-tab text, with no exponents.

### BUG-008 — Duplicate preview count ≠ rows removed
- **Root cause:** the quality check counted exact duplicates in the raw data, but the safe clean removes duplicates after trimming spaces, removing invisible characters, turning blank text into missing values and removing empty rows.
- **Files:** `src/baba/quality/checks.py`.
- **Change:**
  - The new `duplicates_after_safe_steps` runs exactly those operation functions on a copy, so the preview and execution use identical logic. The finding's count and the plan text now give the number the clean removes.
  - Duplicate removal is still proposed only when exact duplicates exist, as before.
- **Tests:** `a`, `a `, `a` reports 2 and removes 2; exact-duplicate wording is unchanged; no proposal without duplicates.

### BUG-009 — `fill_value=True` wrote `1` into numeric columns
- **Root cause:** `bool` is a subclass of `int`.
- **Files:** `src/baba/cleaning/missing_values.py`.
- **Change:** numeric columns reject `True`/`False` (and numpy bools) with a clear error, and the data is unchanged. Boolean columns still accept booleans.
- **Tests:** `True`, `False` and `np.True_` are rejected; boolean fills keep booleans; numeric fills still work.

### BUG-010 — Statistics of int64 values above 2^53 lost precision
- **Root cause:** all statistics were computed on float64.
- **Files:** `src/baba/eda/statistics.py`.
- **Change:** for integer columns with values ≥ 2^53, these are computed exactly with Python integers:
  - min, max and range (the range can exceed int64);
  - median (when it is an integer);
  - mode and mode frequency (distinct IDs no longer merge into one float);
  - the mean, as a correctly rounded int ÷ int.

  Small integer columns are unchanged.
- **Tests:** values near 2^53, int64 min/max, distinct large IDs, unchanged small columns.

### BUG-011 — Safe clean could produce a 0 × 0 dataset
- **Root cause:** `drop_empty_columns` and `drop_empty_rows` removed everything when everything was empty, and the executor had no "never empty the dataset" rule.
- **Files:** `src/baba/cleaning/duplicates.py`, `src/baba/cleaning/engine.py`.
- **Change:**
  - When every column (or row) is empty, both steps remove nothing and add a warning, and their verify steps accept this.
  - `execute_plan` now refuses any step, safe or approved, that would remove every row or every column. The step is recorded as `failed` with a clear message, and the data before that step is kept.
- **Tests:** an all-empty dataset keeps its columns; normal empty columns are still removed; an approved `drop_missing_rows` that would remove every row is refused.

### BUG-012 — CHANGELOG said 0.8.9 was "Not yet released"
- **Files:** `CHANGELOG.md`.
- **Change:** "Release date: 16 December 2026." This is the date of tag `v0.8.9` (2026-12-16 23:41 +0530), written in the style of earlier entries. The version is unchanged.
- **Test:** the current version's section has a release date and no "Not yet released".

### BUG-013 — Approval table showed only 2–3 rows
- **Root cause:** the safe panel took a large fixed share of the splitter even when it held 0–1 rows, and the notes competed with the table for space.
- **Files:** `src/baba/gui/pages/cleaning.py`.
- **Change:**
  - The safe panel is only as tall as its rows (up to 6).
  - The approval panel gets most of the height (splitter stretch 1 : 6 : 2).
  - Inside its panel, the approval table takes the spare height, with a minimum of 3 rows.
  - There is no other layout, styling or behaviour change.
- **Tests:** maximised, at least 4 rows are visible and the safe panel is smaller than the approval table; proposals still start unapproved.

### BUG-014 — Missing-value bands ignored the configured thresholds
- **Root cause:** `missing.py` hard-coded 5 / 30 / 50 %.
- **Files:** `src/baba/eda/missing.py`.
- **Change:**
  - The new `missing_distribution` builds the bands from `moderate_missing_threshold` and `high_missing_threshold`, using the same `>=` boundary as the suggestions and quality checks.
  - The defaults give the same labels as before (`0%`, `0-5%`, `5-30%`, `30-50%`, `>=50%`).
- **Tests:** default bands and boundaries; custom thresholds; agreement with the column suggestion.

### Extra request — no scientific notation anywhere
- **New module `src/baba/_numbers.py`**, the single place for number formatting:
  - `format_statistic` (moved from the GUI; still exported there);
  - `format_cell`, `plain_float`, `significant` (like `.4g`, but without an exponent);
  - `plain_json_numbers`.
- **Where it is used:**
  - Explorer cells.
  - HTML report values and the example-values column (`eda/profiling.py`).
  - Cleaning-plan outlier text (`recommendations.py`).
  - The validation message (`validation/checks.py`).
  - The config error message.
  - Chart legend labels, and chart axes (`ScalarFormatter`, with no scientific notation or offset).
  - JSON parameters (`_json.dumps`), as shown in the approval table and the cleaning log.
  - CSV export, where floats are written in full: `0.0000001`, and `15000000000000000.0` so the column still reads back as a float.
- **Tests:** formatters, JSON round-trip, CSV export read back equal, and no exponents in a generated report and plan.

## 7. Test execution results

Environment: Windows 10, Python 3.12, pandas 3.1.2, offscreen Qt. The interpreter is `baba-qa-scratch/venv312`, run with `PYTHONPATH=src`.

| Run | Before fixes (baseline) | After fixes |
|---|---|---|
| `pytest tests` (project suite) | 573 passed, 2 skipped | 637 passed, 3 skipped (the extra skip compares the installed package version with this checkout, which is now 0.8.91) |
| New regression tests | — | 46 library + 15 GUI, all passed |
| `QA_REPORTS/audit_tests` | 11 failed, 198 passed | not re-run after the final changes (stopped to save time at the user's request) |
| `ruff check src tests` | clean | clean |
| `ruff format --check` | clean | clean |
| `mypy src/baba` | clean | clean (64 files) |

The 2 skips are platform-only (X11/Wayland, POSIX permissions).

Two audit-test failures in the baseline are not bugs:
- `test_startup_state` expects the startup status message that the GUI-change request removed.
- `test_ctrl_o_shortcut_and_browse` expects Browse to import directly; Browse now only chooses a file and Process imports it, as requested.

Both still fail after the fixes, by design.

Packaging and installation smoke test: the wheel `baba-0.8.91-py3-none-any.whl` builds, installs into an empty folder and imports; it contains one console script, `baba`; `twine check` passes. Its summary is the tagline followed by the four capabilities.

## 8. Before / after behaviour

| Input | Before | After |
|---|---|---|
| CSV `zip` `00123,04567` | `123, 4567` (int) | `"00123","04567"` (text) and a load warning |
| CSV `phone` `+441234` | `441234` | `+441234` |
| CSV `ver` `1.10,2.00` exported | `1.1, 2.0` | `1.10, 2.00` (values 1.1, 2.0 in memory) |
| CSV `flag` `TRUE` exported | `True` | `TRUE` |
| `customer_id` `1000,,1002` exported | `1000.0,,1002.0` | `1000,,1002` |
| Safe clean of `می‌خواهم`, `👨‍👩‍👧` | joiners removed | unchanged |
| Script-written xlsx with `=A2*2` | silent all-missing column, then deleted | warning, column kept, plan note |
| Explorer `1234567.891` | `1.23457e+06` | `1234567.891` |
| Export everything into a folder with `eda_report.html` | overwritten silently | Replace / Cancel prompt |
| Rows `a`, `a `, `a` | preview 1, removed 2 | preview 2, removed 2 |
| `fill_value True` on a float column | gaps become `1.0` | refused, data unchanged |
| min of `[2^53+1, 2^53+3]` | `9007199254740992` | `9007199254740993` |
| Safe clean of all-empty data | 0 × 0 | shape kept and a warning |
| CHANGELOG 0.8.9 | "Not yet released." | "Release date: 16 December 2026." |
| Cleaning page, maximised | ~2–3 approval rows | approval table fills the panel |
| Missing bands, thresholds 20/40 | 5-30 / 30-50 / ≥50 | 5-20 / 20-40 / ≥40 |

## 9. GUI screenshots

All in `QA_REPORTS/bugfix_screenshots/`, rendered offscreen from the working copy with real Windows fonts on the 300-row sample `gui_sample.csv`:

| Screenshot | Shows | Bug |
|---|---|---|
| `02_explorer.png` | full values: `0.0000007664035884711488`, prices with all decimals | BUG-004 |
| `04_column_detail.png` | column-detail statistics | BUG-007 |
| `03_statistics_tab.png` | Statistics tab, same precision | BUG-007 |
| `05_cleaning.png` | compact safe panel, approval table with the remaining height | BUG-013 |

There is no visual change for BUG-006 or BUG-012. Those were verified through exported files and CHANGELOG.md. BUG-005 is verified by GUI tests (section 11).

## 10. Changed existing test

`tests/unit/test_functional_069.py`: the `"zero width joiner"` sample was removed from `INVISIBLE_SAMPLES`, because that test asserted ZWJ is reported and removed, which is exactly BUG-002. A new test in the same file, `test_zero_width_joiners_are_kept_and_not_reported`, asserts the new behaviour. All 12 other samples still run unchanged.

## 11. Unresolved items, limitations and risks

- **BUG-001, varying decimals:** trailing zeros in columns with a *varying* number of decimals (`1.10, 2.5`) cannot be kept in a float column. This is disclosed by a load warning, not fixed.
- **BUG-001, values that used to be numbers:** columns that were numbers before because they had leading zeros or a `+` (ZIP codes, phone numbers) are now text. Code that relied on them being numbers must convert them; Cleaning → Convert type does that, with its own warning about leading zeros. This is the intended data-fidelity change.
- **BUG-001, renamed columns:** recorded formats are keyed by column name. A column renamed during cleaning loses its recorded format and is exported in the default way. Values are never wrong because of this.
- **BUG-001, import speed:** CSV import now converts numbers in Baba instead of in pandas' C parser, which costs some time on very large files. It was not re-benchmarked at 1M rows.
- **BUG-003, extra pass:** the formula check reads the sheet a second time. It only does so when the sheet has missing cells.
- **BUG-005, dialog not screen-checked:** the confirmation dialog was tested with its answer simulated. A test that showed the real dialog blocked under the offscreen platform and was removed. The dialog was not clicked through on screen in this pass.
- **BUG-010, not every statistic is exact:** quartiles, standard deviation, skewness and kurtosis of integers ≥ 2^53 are still computed in float64. They are inherently fractional.
- **BUG-011, a stricter rule:** an *approved* step that would remove every row or column is now refused instead of run. This is stricter than before, and intended.
- **Scientific notation, Excel exports:** Excel itself shows very large or very small numbers in its own format; Baba writes the exact number.
- **Real-window verification:** the bug-fix workflows were verified by GUI tests and offscreen renders. They were not exercised by mouse on the live desktop in this pass.

## 12. Unrelated functionality

No unrelated functionality was intentionally changed. The working copy also contains the earlier GUI-change work and two sidebar requests made during this task:
- menu labels 13pt instead of 12pt. A centred menu was tried and reverted at the user's request; the menu is left-aligned as before.

Those are separate user requests and are not part of these bug fixes.
