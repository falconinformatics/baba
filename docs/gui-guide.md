# Desktop application guide

The desktop application is part of every BABA installation. It calls the same `baba.BABA` engine as the Python API, so the same file and the same approved operations give the same results in both.

It is built with PySide6 (Qt for Python). BABA depends on `PySide6-Essentials` rather than the full `PySide6` package, because it uses only the essential Qt modules (QtCore, QtGui, QtWidgets and QtSvg); if the full `PySide6` package is already installed, BABA uses it.

## Starting the application

```bash
baba                 # start the application
baba data.csv        # start it and open a CSV or XLSX file
python -m baba       # the same as baba
```

| Option | What it does |
|---|---|
| `baba --version` | Prints the version and exits without starting the application. |
| `baba --help` | Lists the options. |
| `baba --smoke-test` | Starts the application, checks that every page initialises, prints one line and exits. Intended for installation checks. |

Exit codes: `0` on success, `2` when the application cannot start (Qt is missing or there is no graphical display). The command line has no analysis sub-commands; use the [Python API](api-reference.md) for scripted work.

On Linux the application needs a graphical desktop session. Without a display (for example on a server, or over SSH without X forwarding) `baba` exits with an explanatory message; the Python library works normally there.

## Workflow

The sidebar lists the pages in the order of a typical session. Long tasks run in the background, so the window stays responsive; an action that would conflict with a running task, such as resetting the data during cleaning, is refused with a message until the task has finished.

| Page | What you do there |
|---|---|
| **Import** | Click **Browse file…** to choose a file, then **Process** to import it (or drag a file onto the page to import it at once). For a CSV file choose the encoding, delimiter and header row, or pick an Excel worksheet. **Clear** closes the data and returns to an empty page. The file details, any import notes and the first 100 rows are shown after loading. Loading another file asks first when the current data has been changed. |
| **Overview** | Size, completeness, quality score, column types, duplicates and memory use, with charts of the column types, the share of complete and unique data, missing values and column quality. Click a chart to open the page that explains it. |
| **Explorer** | A paged table of the working data. Search, filter by column (every filter has its own × to remove it), sort by clicking a column header, hide columns, copy cells or rows (right-click for the menu), and open a profile of a column with its value counts. Missing values are shaded. Nothing here changes the data. |
| **Analyze** | From single columns to relations: statistics, column detail (histogram, density, box plot, violin, cumulative distribution, Q-Q plot, bars, treemap), missing values, outliers, Pearson, Spearman and Kendall correlation, scatter and bubble charts, comparisons between groups (including a spider chart), trends over time and 3-D charts. Identifier columns are left out of the correlation unless you tick **Include identifiers**. |
| **Quality Inspection** | Findings by severity and quality dimension, with the recommended correction, whether it needs approval, and the records concerned. A quality score that shows how it is calculated, charts, and columns that can serve as a key. |
| **Cleaning** | Safe operations are pre-selected; operations that can change meaning are listed separately and run only when you approve them. The steps are listed in the order in which they run: text and placeholders, types, duplicates, outliers, missing values. Preview the effect, change or remove the selected operation with **Edit…**, add operations, run, take back the last step, or reset to the data as loaded. Plans can be saved and loaded; a loaded plan waits for your approval again. |
| **Quality Assurance & Validation** | Your own rules (ranges, allowed values, patterns, uniqueness, conditions between columns, references to another file, …), each with a pass, warning or failure and the records that violate it. Also before/after metrics, resolved and remaining findings, integrity checks, type changes and the cleaning history. |
| **Feature Engineering** | Derive new columns (scaling, transformations, binning, encoding, date and text features, formulas, group statistics). Every step is previewed, only adds columns, warns about possible target leakage, can be undone and can be saved as a pipeline. See [Feature engineering](feature-engineering.md). |
| **Results** | The data as loaded compared with the current data: status, key figures, observations, charts, findings (resolved, remaining, new), columns and all steps. |
| **Report** | Choose the sections, title and notes, check the preview, and save the report as HTML or PDF (with page numbers). The title starts as the name of the file followed by “Report”. The report carries your title and data, not the Baba name. |
| **Export** | Save the current data (CSV or XLSX), the report, the cleaning log, the validation report or the feature log, or write the complete project to one folder. Existing files are replaced only after you confirm. |
| **Documentation** | The user guide: how to do every task, step by step, with a search, a list of the sections of a topic and buttons that open the page concerned. It is part of the application and works offline. |
| **About** | Version, release dates, company, authors and licence. |

Pages that need data are available after a file has been loaded. A link at the right of the title, such as “Next: Overview”, leads to the page that usually follows. Pages, views and charts fade into each other; if animations are switched off in Windows, nothing moves. When the window is small, a page scrolls. The views of a page are the blue buttons below its title; the dark one is on display. Messages and the progress of a task appear for a moment at the top right.

### Charts

Point at a bar, point or cell to read its value. Right-click a chart to copy it or save it as an image. 3-D charts are rotated by dragging and zoomed with the mouse wheel; **Reset view** returns to the first view. Spider charts are used where several measures belong together: the quality dimensions (the centre is not zero; the rings carry their values), groups compared over several columns (average percentile rank, so different units can be compared; the dashed ring is the middle of all rows) and records per weekday, month or hour. Charts of large datasets draw a random sample (always the same one) and say so in the chart; statistics always use every record. In charts of single values, scatter charts and 3-D charts, a few values extremely far from all others (at most 1 in 100, more than six interquartile ranges outside the quartiles) are not drawn, because they would squeeze everything else into one corner; the chart says how many and which. Box plots and the outlier table always show them.

## Screenshots

Captured from BABA on Windows (Overview, Explorer, Analyze: histogram, Cleaning, Quality Assurance & Validation, Documentation and About from 0.9.15, the others from 0.9.1), using the synthetic customer data from the [`examples`](../examples) folder.

![The Import page after opening a CSV file](images/baba-main.png)

*Import: the loaded file with its details and first rows.*

![The Overview page with dataset metrics and charts](images/baba-overview.png)

*Overview: size, column types, completeness, duplicates and missing values.*

![The Explorer page showing a paged table with filters and shaded missing values](images/baba-data-preview.png)

*Explorer: search, filters, sorting and column visibility.*

![The Analyze page showing a histogram of a numeric column with its statistics](images/baba-visualization.png)

*Analyze: column detail with statistics and a histogram.*

![The Analyze page comparing groups in a spider chart](images/baba-spider.png)

*Analyze: groups compared over several columns in a spider chart.*

![The Analyze page showing a 3-D scatter plot of three numeric columns](images/baba-3d.png)

*Analyze: three columns in a rotatable 3-D chart. The placeholder age of -999 is named above the chart instead of being drawn.*

![The Quality Inspection page listing findings by severity](images/baba-quality.png)

*Quality Inspection: findings with the recommended correction.*

![The quality score by dimension with the table of counts behind it](images/baba-quality-score.png)

*Quality Inspection: the score and the counts it is calculated from.*

![The Cleaning page with safe operations and operations that need approval](images/baba-cleaning.png)

*Cleaning: safe operations pre-selected, everything else waiting for approval.*

![The Quality Assurance and Validation page with five rules, one of which fails](images/baba-validation.png)

*Quality Assurance & Validation: rules checked against the cleaned data.*

![The Feature Engineering page previewing the logarithm of a column](images/baba-features.png)

*Feature Engineering: a new column is previewed before it is added.*

![The Results page comparing the original with the current data](images/baba-results.png)

*Results: what changed, and what remains.*

![The Report page with the section list and a preview](images/baba-report.png)

*Report: choose the sections and check the preview.*

![The Export page with single exports and the complete project](images/baba-export.png)

*Export: single files or the complete project.*

![The Documentation page with its topics, search and step-by-step instructions](images/baba-documentation.png)

*Documentation: the user guide inside the application.*

![The About page](images/baba-about.png)

*About: version, company, authors and licence.*

On Windows the application draws its own title bar while keeping native resizing, snapping and window controls.
