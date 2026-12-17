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
| **Import** | Click **Browse file…** to choose a file, then **Process** to import it (or drag a file onto the page to import it at once), choose the CSV encoding and delimiter, or pick an Excel worksheet. The file details and any import notes are shown after loading. |
| **Overview** | Summary tiles (rows, columns, completeness, duplicates, memory) and charts of type composition and missing values. |
| **Explorer** | A paged, searchable table of the working data, with column visibility, types and shaded missing values. |
| **Analyze** | Exploratory data analysis: statistics, column detail with charts, missing values, correlation heatmaps, scatter plots and outliers. |
| **Quality** | Findings ranked by severity, with affected counts, the recommended correction and whether it needs approval. |
| **Cleaning** | Safe operations are pre-selected; operations that can change meaning are listed separately and run only when you approve them. Edit parameters, add operations, run, or reset to the data as loaded. |
| **Validation** | Before/after metrics, the validation checks, type changes, warnings and the cleaning history. |
| **Export** | Save the cleaned data (CSV or XLSX), the cleaning log, the HTML report, or everything to one folder. |
| **About** | Version, release dates, company, authors and licence. |

## Screenshots

Captured from BABA 0.8.91 on Windows, using the synthetic customer data from the [`examples`](../examples) folder.

![The Import page after opening a CSV file](images/baba-main.png)

*Import: the loaded file with its details.*

![The Overview page with dataset metrics and charts](images/baba-overview.png)

*Overview: size, column types, completeness, duplicates and missing values.*

![The Explorer page showing a paged table with shaded missing values](images/baba-data-preview.png)

*Explorer: a paged, searchable table with missing values shaded.*

![The Analyze page showing a histogram of a numeric column with its statistics](images/baba-visualization.png)

*Analyze: column detail with statistics and a histogram.*

![The Quality page listing findings by severity](images/baba-quality.png)

*Quality: findings by severity with the recommended correction.*

![The Cleaning page with safe operations and operations that need approval](images/baba-cleaning.png)

*Cleaning: safe operations pre-selected, everything else waiting for approval.*

![The Validation page with before and after metrics and the validation checks](images/baba-validation.png)

*Validation: before/after metrics and checks after cleaning.*

On Windows the application draws its own title bar while keeping native resizing, snapping and window controls.
