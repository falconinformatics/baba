# GUI and UX audit, Baba 0.9.1

## What was examined

| Check | How | Result |
|---|---|---|
| All 12 pages and their tabs at 1440 x 900 | Captured from the running application and viewed | No overlaps or cut-off text |
| Same at 1100 x 700 | Captured and viewed | Pages and tab bars scroll; the name of a 3-D axis was cut off and numbers touched in the feature preview (both fixed) |
| Display scaling 150% | Import, Analyze, Cleaning and Report captured, most of them viewed | Clean |
| Column names of 144 to 200 characters | All pages and Analyze tabs captured, 13 chart types drawn | Charts collapsed (fixed); tables shorten names |
| Disabled buttons | Listed on every page with data loaded | The buttons for actions have a tooltip; paging and tab arrows have none |
| Order of the sidebar | Automated test | Import, Overview, Explorer, Analyze, Quality Inspection, Cleaning, Quality Assurance & Validation, Feature Engineering, Results, Report, Export, About |
| Second dataset after a complete workflow | New automated test reads every visible text, table, list and chart | One leftover chart (fixed) |
| Quick page changes, tasks running, reset | Automated tests | Consistent |
| Text contrast (WCAG AA), colours only from the theme | Automated tests | Pass |
| Start on the real Windows display | `baba --smoke-test` with the Windows platform plugin, from installed packages | 12 pages start |

## Charts

Every public chart is drawn by an automated test, which checks titles, plain numbers, hover texts and that the data is not changed. Large data is sampled for drawing only; statistics use every record.

## Findings

Numbers 16, 17, 18, 22 and 25 in the [bug fix report](BUG_FIX_REPORT_0.9.1.md). The typography, colours and page structure were not changed in this audit.

## Not covered

- No screen reader was used; accessible names are set and tested in part only.
- No session with real users, no physical high-resolution or multi-monitor setup.
- The appearance on Linux was not viewed.
