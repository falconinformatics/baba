# Baba feature test matrix

Independent audit of 30 December 2026. **Tested package:** `baba 0.9.1` as installed from PyPI, then the working tree with the fixes, built as a wheel and installed into a new environment. Windows 10 (64-bit), Python 3.12.

- **Working**: the final package does what is expected. PyPI 0.9.1 behaved the same wherever it was operated too; the dialogs of the single operations, rules and features were opened in the final package only.
- **Fixed**: PyPI 0.9.1 (or, for the Documentation page, the working tree) was wrong; the final package is right. The *Actual* column says what was wrong.
- **Working as documented / Needs improvement**: works, with a remark.
- **Partly tested / Not tested**: said plainly instead of claimed.

D and R numbers are listed in `BABA_FINAL_QA_REPORT.md`.

| Result | Rows |
|---|---|
| Working | 214 |
| Fixed | 19 |
| Needs improvement | 4 |
| Partly tested | 2 |
| Working as documented | 1 |
| **Total** | **240** |

| Module | Feature | Option/Control | Expected Behaviour | Actual Behaviour | Test Result | Issue | Priority |
|---|---|---|---|---|---|---|---|
| Installation | PyPI package | `pip install baba` | Installs into an empty environment | As expected | Working | – | – |
| Installation | PyPI package | `pip check` | No conflicts | As expected | Working | – | – |
| Installation | PyPI package | `import baba` | Loads neither Qt nor Matplotlib | As expected | Working | – | – |
| Installation | PyPI package | `baba` | Opens the window | As expected | Working | – | – |
| Installation | PyPI package | `python -m baba` | Same as `baba` | As expected | Working | – | – |
| Installation | PyPI package | `baba --version` | Prints the version | As expected | Working | – | – |
| Installation | PyPI package | `baba --help` | Prints the usage | As expected | Working | – | – |
| Installation | PyPI package | `baba --smoke-test` | Builds every page, returns 0 | As expected | Working | – | – |
| Installation | PyPI package | unknown option | Return code 2 and a message | As expected | Working | – | – |
| Window | Title bar | Minimize | Control present and labelled | As expected | Working | – | – |
| Window | Title bar | Maximize / restore | Switches both ways | As expected | Working | – | – |
| Window | Title bar | Close | Closes; asks first while a task runs | As expected | Working | – | – |
| Window | Sidebar | Import | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Overview | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Explorer | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Analyze | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Quality Inspection | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Cleaning | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Quality Assurance & Validation | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Feature Engineering | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Results | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Report | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Export | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | About | Opens the page; locked without data where data is needed | As expected | Working | – | – |
| Window | Sidebar | Documentation (working tree only, not on PyPI) | Opens the guide | As expected | Working | – | – |
| Window | Sidebar | Arrow keys | Move between pages | As expected | Working | – | – |
| Window | Next link | “Next: …” (working tree only) | Goes to the following page | As expected | Working | – | – |
| Import | Choose a file | Browse file… | Takes over the chosen file; cancel changes nothing | As expected | Working | – | – |
| Import | Choose a file | Ctrl+O | Shortcut is registered; opens the same chooser | Shortcut sent; the chooser itself is a Windows dialog and was not driven | Partly tested | – | – |
| Import | Choose a file | Drag and drop | Loads a dropped CSV | As expected | Working | – | – |
| Import | Choose a file | Process | Imports the file; disabled without one | As expected | Working | – | – |
| Import | Choose a file | Clear (working tree only) | Closes the dataset and locks the pages | As expected | Working | – | – |
| Import | Reading options | Encoding: Auto-detect, utf-8, utf-8-sig, cp1252, latin-1, utf-16 | Text is read correctly | As expected | Working | – | – |
| Import | Reading options | Delimiter: Auto-detect, comma, semicolon, tab, pipe | Columns are split correctly | As expected | Working | – | – |
| Import | Reading options | Header: Auto-detect, First row, None | Names come from the file or are generated | As expected | Working | – | – |
| Import | Reading options | Worksheet question | The chosen sheet is loaded | As expected | Working | – | – |
| Import | Reading options | Options with an Excel file | Disabled | As expected | Working | – | – |
| Import | Errors | Empty CSV | Clear message, nothing loaded | As expected | Working | – | – |
| Import | Errors | Damaged workbook after another failed file | Status names the failed file | PyPI: message box is right, but the status still named the file before | Fixed | D12 | P3 |
| Import | Errors | Unsupported type | Clear message | As expected | Working | – | – |
| Import | Errors | Malformed rows | Clear message with the line | As expected | Working | – | – |
| Import | Result | File details and notes | Path, size, encoding, delimiter, header | As expected | Working | – | – |
| Import | Result | Preview | First rows as loaded | As expected | Working | – | – |
| Overview | Cards | Rows, columns, completeness, quality score, missing cells, complete rows, duplicates, memory | Equal to values computed with pandas | As expected | Working | – | – |
| Overview | Charts | Column types | Drawn, agrees with the data | As expected | Working | – | – |
| Overview | Charts | Available, complete and unique data | Drawn, agrees with the data | As expected | Working | – | – |
| Overview | Charts | Missing values | Drawn, agrees with the data | As expected | Working | – | – |
| Overview | Charts | Columns | Drawn, agrees with the data | As expected | Working | – | – |
| Explorer | Search | Search box and Search / Enter | Rows that contain the text (compared with pandas) | As expected | Working | – | – |
| Explorer | Search | Column choice | Limits the search | As expected | Working | – | – |
| Explorer | Search | Clear | Removes search, filters and sorting | As expected | Working | – | – |
| Explorer | Filter | equals | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | does not equal | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | contains | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | does not contain | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | starts with | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | ends with | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | greater than | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | at least | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | less than | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | at most | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | is exactly | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | is not exactly | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | is missing | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Filter | is not missing | Keeps the matching rows; a wrong value is refused with a message | As expected | Working | – | – |
| Explorer | Table | Click on a heading | Sorts ascending, then descending | As expected | Working | – | – |
| Explorer | Table | Previous / Next / Page | Moves through the pages | As expected | Working | – | – |
| Explorer | Table | Rows per page | Changes the page size | As expected | Working | – | – |
| Explorer | Table | Ctrl+C | Copies the selected cells | As expected | Working | – | – |
| Explorer | Table | Column checklist and Select all | Shows and hides columns | As expected | Working | – | – |
| Explorer | Table | Column profile | Statistics and distinct values | As expected | Working | – | – |
| Explorer | Table | Right-click menu, 7 commands | Copy cells or rows, show only, hide, sort up, sort down, profile | Every command triggered and its result checked; the pop-up itself was replaced by a stand-in | Working | – | – |
| Analyze | Statistics | Show: All, Numeric, Categorical, Date and time | Matching table | As expected | Working | – | – |
| Analyze | Statistics | Coefficient of variation | Standard deviation / mean | PyPI: a huge meaningless number for a standardised column | Fixed | D14 | P3 |
| Analyze | Column detail | Column and chart choice (histogram, density, box plot, ECDF, Q-Q …) | Every choice drawn without error; numbers compared with NumPy/SciPy | As expected | Working | – | – |
| Analyze | Column detail | Histogram / density of very large, close numbers | Chart is drawn | PyPI: error; with NumPy 2.2 a request for 1 PiB of memory | Fixed | D1 | P1 |
| Analyze | Missing values | Share by column / Pattern of rows | Every choice drawn without error; numbers compared with NumPy/SciPy | As expected | Working | – | – |
| Analyze | Outliers | Quartile fences / Z-score | Every choice drawn without error; numbers compared with NumPy/SciPy | As expected | Working | – | – |
| Analyze | Correlation | Pearson / Spearman / Kendall | Every choice drawn without error; numbers compared with NumPy/SciPy | As expected | Working | – | – |
| Analyze | Correlation | List every pair | More pairs listed | As expected | Working | – | – |
| Analyze | Correlation | Include identifiers | Identifiers added | As expected | Working | – | – |
| Analyze | Scatter | X, Y, colour, size, Plot | Every choice drawn without error; numbers compared with NumPy/SciPy | As expected | Working | – | – |
| Analyze | Scatter | Values of ±1e308 | Message instead of a chart | PyPI: error | Fixed | D10 | P3 |
| Analyze | Scatter | Pair plot of large, close numbers | Chart is drawn | PyPI: error | Fixed | D1 | P1 |
| Analyze | Compare | Chart type, numeric column, group, shares | Every choice drawn without error; numbers compared with NumPy/SciPy | As expected | Working | – | – |
| Analyze | Time | Date, value, summary, period, calendar pattern | Every choice drawn without error; numbers compared with NumPy/SciPy | As expected | Working | – | – |
| Analyze | 3D | Three columns, principal components, joint distribution | Drawn; can be rotated | As expected | Working | – | – |
| Analyze | 3D | Reset view | Restores the view | As expected | Working | – | – |
| Analyze | 3D | Axis labels with 10-digit numbers | Readable | Axis title touches the tick label | Needs improvement | R3 | P3 |
| Analyze | Any chart | Copy chart | Image on the clipboard | As expected | Working | – | – |
| Analyze | Any chart | Save chart as PNG / SVG | File written | As expected | Working | – | – |
| Quality Inspection | Findings | Filters: severity, dimension, column | List is filtered | As expected | Working | – | – |
| Quality Inspection | Findings | Show records | Lists the records | As expected | Working | – | – |
| Quality Inspection | Findings | Fix in Cleaning | Opens the proposal | As expected | Working | – | – |
| Quality Inspection | Findings | Column with 20% missing values | Visible to the user | No finding below the documented 30% threshold; shown in Overview, Analyze and Cleaning | Working as documented | R1 | P3 |
| Quality Inspection | Findings | Advice for unreadable numbers and dates | Says what the step does | PyPI: says values become missing, but the step stops | Fixed | D11 | P3 |
| Quality Inspection | Score | Score and dimensions | Recomputed by hand, equal | As expected | Working | – | – |
| Quality Inspection | Score | Column of intervals | A score | PyPI: error | Fixed | D3 | P2 |
| Quality Inspection | Charts | Severity, dimension, heatmap, completeness/validity | Drawn | As expected | Working | – | – |
| Quality Inspection | Keys and integrity | Candidate keys | Unique and complete columns found | As expected | Working | – | – |
| Cleaning | Plan | Regenerate | New proposals; own steps stay | As expected | Working | – | – |
| Cleaning | Plan | Add operation… | Dialog with columns, parameters, preview | As expected | Working | – | – |
| Cleaning | Plan | Edit… / Remove from the plan | Changes or removes the step | As expected | Working | – | – |
| Cleaning | Plan | Save plan… / Load plan… | Round trip; loaded steps wait for approval | As expected | Working | – | – |
| Cleaning | Plan | Damaged plan file | Clear message | As expected | Working | – | – |
| Cleaning | Plan | Method list for missing values | Only methods that fit the column | As expected | Working | – | – |
| Cleaning | Plan | Approve boxes and Select all | Ticks only; nothing runs | As expected | Working | – | – |
| Cleaning | Plan | Parameters column | Easy to understand | Shown and edited as JSON; the Edit… form is the easy way | Needs improvement | R4 | P3 |
| Cleaning | Run | Preview… | Shows the effect; data unchanged | As expected | Working | – | – |
| Cleaning | Run | Run safe operations | Runs only safe steps | As expected | Working | – | – |
| Cleaning | Run | Run safe + approved operations | Asks, then runs; declining runs nothing | As expected | Working | – | – |
| Cleaning | Run | Undo | Returns to the state before | As expected | Working | – | – |
| Cleaning | Run | Reset to original | Original data, empty history | As expected | Working | – | – |
| Cleaning | Run | All runs | Whole history | As expected | Working | – | – |
| Cleaning | Operation (approval) | Convert data type (`convert_type`) | Convert columns to numeric, integer, string, boolean or category. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Parse dates (`parse_dates`) | Convert text to dates using an explicit format (e.g. '%d/%m/%Y'). | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Treat outliers (`treat_outliers`) | Clip, blank or remove values outside IQR or z-score bounds. | PyPI: always failed for number columns stored as objects | Fixed | D4 | P2 |
| Cleaning | Operation (safe) | Remove exact duplicate rows (`drop_duplicates`) | Remove rows identical to an earlier row, keeping the first occurrence. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Remove duplicates by key columns (`drop_duplicates_by_keys`) | Remove rows that repeat the values of the selected key columns. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (safe) | Remove empty rows (`drop_empty_rows`) | Remove rows in which every value is missing. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (safe) | Remove empty columns (`drop_empty_columns`) | Remove columns in which every value is missing. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Remove columns (`drop_columns`) | Remove the selected columns (e.g. constant or mostly-missing columns). | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Impute with mean (`impute_mean`) | Fill missing numeric values with the column mean (sensitive to outliers). | PyPI: always failed for number columns stored as objects; rounded integers above 2^53 | Fixed | D4, D8 | P2 |
| Cleaning | Operation (approval) | Impute with median (`impute_median`) | Fill missing numeric values with the column median (robust to outliers). | PyPI: always failed for number columns stored as objects; rounded integers above 2^53 | Fixed | D4, D8 | P2 |
| Cleaning | Operation (approval) | Impute with mode (`impute_mode`) | Fill missing values with the most frequent value of the column. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Fill with custom value (`fill_value`) | Fill missing values with a value you choose. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Fill with 'Missing' category (`fill_missing_category`) | Fill missing text/categorical values with an explicit label. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Drop rows with missing values (`drop_missing_rows`) | Remove rows that have a missing value in the selected columns. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (safe) | Trim whitespace (`trim_whitespace`) | Remove leading and trailing whitespace from text values. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (safe) | Blank text to missing (`whitespace_to_missing`) | Convert empty and whitespace-only strings to missing values. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (safe) | Remove invisible characters (`normalize_unicode_spaces`) | Remove zero-width, bidirectional-control and other control characters and replace non-breaking and other special spaces with plain spaces. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Standardise text case (`standardize_case`) | Convert text values to lower, upper, title or capitalised case. | PyPI: title case writes “It'S”, “3Rd” | Fixed | D5 | P2 |
| Cleaning | Operation (approval) | Map category values (`map_categories`) | Replace specific category values with others (e.g. 'NY' -> 'New York'). | PyPI: correct swaps reported as failed; silently did nothing on numbers | Fixed | D6, D7 | P2 |
| Cleaning | Operation (approval) | Replace values with missing (`replace_with_missing`) | Turn placeholder values (e.g. '?', 'unknown', -999, inf) into missing values. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Replace values (`replace_values`) | Replace exact values with others, e.g. {'N.Y.': 'New York'} or {'0': '1'}. Works on text and on numbers; an empty replacement makes the value missing. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Find and replace in text (`find_replace_text`) | Replace part of a text everywhere it occurs, literally or as a regular expression. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Invalid values to missing (`invalid_to_missing`) | Turn values outside a numeric range, or text that does not match a pattern, into missing values. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Standardise units (`standardize_units`) | Turn texts such as '1.5 kg' and '900 g' into numbers in one unit, using the conversion factors you give, e.g. {'kg': 1, 'g': 0.001}. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Clean identifiers (`clean_identifier`) | Write identifiers one way: remove separators, change case and pad with leading zeros. Refused when two different identifiers would become the same. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Parse dates in several formats (`parse_dates_mixed`) | Convert text to dates with a list of formats tried in your order, e.g. ['%Y-%m-%d', '%d/%m/%Y']. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Round numbers (`round_numbers`) | Round numbers to a fixed number of decimal places. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Impute by group (`impute_by_group`) | Fill missing numbers with the mean or median of the rows in the same group. | Data result checked and opened in the GUI dialog | Working | – | – |
| Cleaning | Operation (approval) | Drop sparse rows (`drop_sparse_rows`) | Remove rows in which at least the given percentage of cells is missing. | Data result checked and opened in the GUI dialog | Working | – | – |
| QA & Validation | Rules tab | Run validation | Checks and rules run | As expected | Working | – | – |
| QA & Validation | Rules tab | Add rule… | Rule is added and checked | As expected | Working | – | – |
| QA & Validation | Rules tab | Edit… | Rule is changed | As expected | Working | – | – |
| QA & Validation | Rules tab | Remove | Rule is removed | As expected | Working | – | – |
| QA & Validation | Rules tab | Suggest rules | Asks, then adds rules that pass | As expected | Working | – | – |
| QA & Validation | Rules tab | Save… / Load… | Round trip | As expected | Working | – | – |
| QA & Validation | Rules tab | Select a rule | Lists the violating records | As expected | Working | – | – |
| QA & Validation | Rules tab | Severity, tolerance, description | Change the outcome as described | As expected | Working | – | – |
| QA & Validation | Rule | Missing values (`not_missing`) | The columns hold a value in (almost) every row. | Counts and records checked | Working | – | – |
| QA & Validation | Rule | Uniqueness (`unique`) | No value (or combination of values) occurs twice. Missing values are not compared. | Counts and records checked | Working | – | – |
| QA & Validation | Rule | Numeric range (`range`) | Every present number lies between the limits (inclusive). | Right; PyPI accepted a minimum above the maximum and failed every record | Fixed | D9 | P3 |
| QA & Validation | Rule | Date range (`date_range`) | Every present date lies between the limits (inclusive); unreadable dates are violations. | Right; PyPI accepted a minimum above the maximum and failed every record | Fixed | D9 | P3 |
| QA & Validation | Rule | Allowed values (`allowed_values`) | Every present value is in the list. | Counts and records checked | Working | – | – |
| QA & Validation | Rule | Text pattern (`pattern`) | Every present value matches a regular expression from start to end. | Counts and records checked | Working | – | – |
| QA & Validation | Rule | Data type (`data_type`) | The column is stored as numbers, text, true/false or dates. | Counts and records checked | Working | – | – |
| QA & Validation | Rule | Text length (`text_length`) | The number of characters of every present value lies between the limits. | Right; PyPI accepted a minimum above the maximum and failed every record | Fixed | D9 | P3 |
| QA & Validation | Rule | Compare two columns (`compare_columns`) | The first column compared with the second holds in every row where both are present. | Counts and records checked | Working | – | – |
| QA & Validation | Rule | Business rule (`expression`) | A condition over one or more columns that must be true, such as `total` == `price` * `qty`. | Counts and records checked | Working | – | – |
| QA & Validation | Rule | Reference check (`reference`) | Every present value exists in a reference list or in a column of another file. | Counts and records checked | Working | – | – |
| QA & Validation | Rule | Number of rows (`row_count`) | The dataset has an expected number of rows. | Right; PyPI accepted a minimum above the maximum and failed every record | Fixed | D9 | P3 |
| QA & Validation | Rule | Columns present (`schema`) | The dataset has the expected columns. | Counts and records checked | Working | – | – |
| QA & Validation | Other tabs | Checks | Original unchanged, no unexpected loss … | As expected | Working | – | – |
| QA & Validation | Other tabs | Before / after | Counts match the data | As expected | Working | – | – |
| QA & Validation | Other tabs | Findings | Resolved, remaining, new | As expected | Working | – | – |
| QA & Validation | Other tabs | Cleaning history | Every step | As expected | Working | – | – |
| Feature Engineering | Numerical | Standardise (z-score) (`standard_scale`) | Subtract the mean and divide by the standard deviation. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Numerical | Min-max scale (0 to 1) (`minmax_scale`) | Map the smallest value to 0 and the largest to 1. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Numerical | Robust scale (median and IQR) (`robust_scale`) | Subtract the median and divide by the interquartile range. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Numerical | Logarithm (`log_transform`) | Take the logarithm, which compresses a long right tail. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Numerical | Square root (`sqrt_transform`) | Take the square root, a milder compression than the logarithm. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Numerical | Power (`power`) | Raise the values to a power, such as 2 or 0.5. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Numerical | Yeo-Johnson (towards normal) (`yeo_johnson`) | Find the power that makes the distribution most like a normal distribution. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Numerical | Bins of equal width (`bin_width`) | Split the range into intervals of the same width. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Numerical | Bins of equal size (quantiles) (`bin_quantile`) | Split so that every bin holds about the same number of rows. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Numerical | Bins with your own limits (`bin_custom`) | Split at the limits you give, e.g. 0, 18, 65, 120. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Categorical | One-hot encoding (`one_hot`) | One 0/1 column per category. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Categorical | Ordinal encoding (your order) (`ordinal_encode`) | Replace categories by 1, 2, 3, … in the order you give. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Categorical | Label encoding (`label_encode`) | Replace every category by a number, in alphabetical order. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Categorical | Frequency encoding (`frequency_encode`) | Replace every category by how often it occurs. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Categorical | Group rare categories (`group_rare`) | Put categories below a minimum share together under one label. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Categorical | Combine categories (`consolidate`) | Map categories to broader ones, e.g. {'Rome': 'Italy', 'Milan': 'Italy'}. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Date and time | Date parts (`date_parts`) | Year, quarter, month, week, day, weekday (1 = Monday), hour, weekend and more. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Date and time | Cyclical encoding (sine and cosine) (`cyclical`) | Two columns that place a month, weekday or hour on a circle. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Date and time | Time since a date (`time_since`) | Elapsed time from a fixed date to every date in the column. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Date and time | Time between two dates (`date_difference`) | The second date minus the first. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Text | Text length and counts (`text_counts`) | Number of characters, words, digits, letters, spaces or punctuation marks. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Text | Normalise text (`text_normalize`) | A copy with single spaces, no surrounding spaces and one letter case. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Text | Extract by pattern (`text_extract`) | The first part of the text that matches a regular expression, e.g. @(.+)$ for a mail domain. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Text | Contains a pattern (`text_contains`) | True where the text contains a word or pattern. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Derived | Combine two columns (`arithmetic`) | Sum, difference, product or ratio of two numeric columns. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Derived | Summary across columns (`row_statistic`) | Sum, mean, median, smallest, largest or spread of several columns in the same row. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Derived | Summary of the group (`group_statistic`) | For every row the mean, median, sum, … of a column within the row's group. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Derived | If … then … otherwise (`conditional`) | One value where a condition holds and another where it does not, e.g. `age` >= 18. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Derived | Your own formula (`expression`) | A formula over columns, e.g. `price` * `quantity` or log(`income`). | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Missing values | Missing-value indicator (`missing_indicator`) | 1 where the value is missing, 0 where it is present. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Missing values | Fill with mean, median or mode (`fill_statistic`) | A copy of the column with gaps filled by one learned value. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Missing values | Fill with a constant (`fill_constant`) | A copy of the column with gaps filled by a value you choose. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Missing values | Fill by group (`fill_group`) | A copy of the column with gaps filled by the mean or median of the row's group. | Values compared with an independent calculation; previewed in the GUI | Working | – | – |
| Feature Engineering | Page | Target and split, Use these settings | Learning from training rows only | As expected | Working | – | – |
| Feature Engineering | Page | Preview | Table and chart; data unchanged | As expected | Working | – | – |
| Feature Engineering | Page | Add feature | Column added | As expected | Working | – | – |
| Feature Engineering | Page | Undo last step | Column removed | As expected | Working | – | – |
| Feature Engineering | Page | Save pipeline… / Apply saved pipeline… | Same columns again | As expected | Working | – | – |
| Feature Engineering | Page | Review the columns | Advice for every column | As expected | Working | – | – |
| Results | Tabs | Summary | Counts match the engine | As expected | Working | – | – |
| Results | Tabs | Before and after, column choice | Six charts drawn | As expected | Working | – | – |
| Results | Tabs | Findings filter | List is filtered | As expected | Working | – | – |
| Results | Tabs | Columns | Original and current types | As expected | Working | – | – |
| Results | Tabs | Steps | Cleaning and feature steps | As expected | Working | – | – |
| Report | Choices | 17 sections, one by one and together | Only chosen sections appear | As expected | Working | – | – |
| Report | Choices | Select all | All or none; nothing can be saved without a section | As expected | Working | – | – |
| Report | Choices | Title, notes | Appear in the report, escaped | As expected | Working | – | – |
| Report | Choices | Include charts | With or without charts | As expected | Working | – | – |
| Report | Output | Update preview | 3–4 s for 1,200 rows | As expected | Working | – | – |
| Report | Output | Save as HTML… | Opened in Edge: complete | As expected | Working | – | – |
| Report | Output | Save as PDF… | 14 pages; the first 8 looked at | As expected | Working | – | – |
| Report | Output | Open file | Opens the saved report | As expected | Working | – | – |
| Report | Output | Data with very large, close numbers | Report is written | PyPI: report and project export fail | Fixed | D1 | P1 |
| Report | Output | Dataset information | Useful and safe to share | Contains the full path of the file on the author's computer | Needs improvement | R5 | P3 |
| Export | Single files | CSV | Exact round trip; formulas protected | As expected | Working | – | – |
| Export | Single files | XLSX | Equal to the CSV | As expected | Working | – | – |
| Export | Single files | HTML report | Written | As expected | Working | – | – |
| Export | Single files | Cleaning log | Written | As expected | Working | – | – |
| Export | Single files | Validation report (CSV, XLSX, HTML, JSON) | Written | As expected | Working | – | – |
| Export | Single files | Feature log | Written | As expected | Working | – | – |
| Export | Single files | Over the source file | Refused; file unchanged | As expected | Working | – | – |
| Export | Single files | CSV of cells that hold lists | Written as text | PyPI: error | Fixed | D2 | P2 |
| Export | Complete project | Nine outputs, one by one and together | The listed files are written | As expected | Working | – | – |
| Export | Complete project | File name | Used; characters that Windows forbids are refused | As expected | Working | – | – |
| Export | Complete project | Existing files | Asks; Cancel writes nothing, Replace replaces | As expected | Working | – | – |
| Documentation | Guide (working tree only) | Topics, search, outline, links | All text readable | Two topics cut off by up to 26 px at 960 px width | Fixed | D13 | P3 |
| About | Page | Version, licence, authors | Match the package | As expected | Working | – | – |
| About | Page | Web, e-mail and LinkedIn links | Open the right address | Addresses checked by a repository test; not opened in a browser | Partly tested | – | – |
| Layout | Sizes | 1280×800, 1900×1000 | Nothing cut off | As expected | Working | – | – |
| Layout | Sizes | Windows scale 125%, and the same with Qt factor 1.5 | No button cut off | As expected | Working | – | – |
| Layout | Sizes | Smallest window, 960×620 | Everything reachable | Reachable, but six pages scroll sideways by 9–150 px | Needs improvement | R2 | P3 |
| Layout | Keyboard | Tab order in Explorer | Reaches every control | As expected | Working | – | – |
