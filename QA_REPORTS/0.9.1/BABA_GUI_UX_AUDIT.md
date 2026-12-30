# Baba GUI and UX audit

30 December 2026, Windows 10 at 125% scale. Tested: the PyPI package 0.9.1 (12 pages) and the working tree built as a wheel (13 pages: Documentation is new, and Import has a Clear button).

## How it was tested

The real window ran with its normal event loop and was operated with simulated mouse clicks and keys. Results were compared with the data behind them. File choosers and message boxes of Windows were answered by a stand-in, so those system dialogs themselves were not tested. Screenshots of the pages were looked at as well.

| Session | PyPI 0.9.1 | Final package |
|---|---|---|
| Complete session, import to export | 39 checks passed, 3 failed: two from one wrong button in the script, one because PyPI has no Clear button | 43 of 43 |
| Every choice list and check box, page by page | Passed on pages 4–12 | 64 passed, 1 script error on the About page |
| All 29 operations, 13 rules and 33 features in their dialogs | Not run separately | 62 of 62 |
| Rules, drag and drop, title bar, open report, all runs | 12 of 12 | 12 of 12 |
| Right-click menu of the Explorer | 8 of 8 | 8 of 8 |
| Chart switching, 60 quick rounds | Not run | No chart stuck |

One automated pass reported the three Time charts as not drawn. It did not happen again in seven further passes of that tab or in the 60 quick rounds, so it is recorded here as unexplained and not as a defect.

## What works well

- The order of the pages is the order of the work. Pages that need data are locked until there is some.
- Nothing is changed without consent: safe and approval steps are separate, a preview exists, and Undo and Reset work.
- Error messages name the problem and the file or column.
- The source file cannot be overwritten; existing files are replaced only after a question.
- Closing during a running task asks first.
- One consistent visual style. It was kept.

## Fixed

| No. | Problem | Now |
|---|---|---|
| D12 | After a damaged workbook, Import still showed the status of the file before | The status names the failed file |
| D13 | Working tree only: two guide topics were cut off by up to 26 px at 960 px width | Margins shrink, and a scroll bar appears if that is not enough |
| D11 | Advice said that unreadable dates become missing, but the step stops at them | The text says what happens |

## Remaining, all P3

| No. | Observation | Suggestion |
|---|---|---|
| R2 | At the smallest window (960×620) six pages scroll sideways: Quality 150 px, Explorer 58, Import 56, Cleaning 39, Feature Engineering 29, Analyze 9. Everything can be reached | Let the Quality cards wrap first |
| R3 | In 3D charts of 10-digit numbers the axis title touches the tick label | Shorten such labels |
| R4 | The Cleaning table shows parameters as JSON. "Edit…" is the easy way, but JSON is seen first | Show plain words such as "method: median" |
| R6 | Labels of the quality score are cramped in a low window | Give the panel a minimum height |

## Not tested

Screen readers, touch, several monitors with different scales, macOS, a Linux desktop, and opening the links on the About page.
