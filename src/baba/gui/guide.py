"""The user guide shown on the Documentation page: topics with short, numbered steps.

Every topic answers one question ("Open a file", "Clean your data"): two sentences on what it
is for, then tasks with numbered steps, then notes and related topics. Three marks are used
in the texts:

* ``**Browse file…**`` is the exact text of a control;
* ``{HomePage}`` is a page of the application, shown as its sidebar icon and name;
* ``[[import-file]]`` is a link to another topic, shown as its title.

This module holds text only and does not import Qt.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Task:
    """One thing to do, or one thing to know, within a topic."""

    title: str
    intro: str = ""
    #: What to do, in order (numbered).
    steps: tuple[str, ...] = ()
    #: Choices or facts without an order (bullets).
    points: tuple[str, ...] = ()
    #: Names and what they mean, as a two-column table.
    terms: tuple[tuple[str, str], ...] = ()
    #: What is good to know once the steps are done.
    note: str = ""
    #: The parts of a whole, as cards: a page (for its icon), a name and a sentence.
    tiles: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True)
class Topic:
    """One page of the guide."""

    key: str
    group: str
    title: str
    intro: str
    tasks: tuple[Task, ...]
    #: Class name of the page the topic is about; the guide offers a button to open it.
    page: str = ""
    related: tuple[str, ...] = field(default=())

    def text(self) -> str:
        """Everything the topic says, without marks (used by the search)."""
        parts = [self.title, self.intro]
        for task in self.tasks:
            parts += [task.title, task.intro, *task.steps, *task.points, task.note]
            parts += [f"{name} {meaning}" for name, meaning in task.terms]
            parts += [f"{name} {text}" for _page, name, text in task.tiles]
        return re.sub(r"\*\*|\[\[.*?\]\]|\{\w+\}", "", " ".join(parts))


START = "Get started"
EXPLORE = "Open and explore"
ANALYZE = "Analyze"
IMPROVE = "Check and clean"
FINISH = "Extend and share"
HELP = "Help"

#: What each part of the guide is about, and the page whose icon stands for it.
GROUPS: dict[str, tuple[str, str]] = {
    START: ("DocumentationPage", "What Baba does, and a first session from start to end."),
    EXPLORE: ("ExplorerPage", "Open a file, check that it was read correctly and browse it."),
    ANALYZE: ("EDAPage", "Statistics and charts: single columns, relations, groups and dates."),
    IMPROVE: ("CleaningPage", "Find problems, repair them and check the result."),
    FINISH: ("ExportPage", "Add columns, review what changed and pass your work on."),
    HELP: ("AboutPage", "Shortcuts, solutions and the words that Baba uses."),
}

TOPICS: tuple[Topic, ...] = (
    # -- get started -----------------------------------------------------------------
    Topic(
        "welcome",
        START,
        "Welcome to Baba",
        "Baba helps you understand a table of data, find what is wrong with it, repair it under "
        "your control and share the result. You do not need to write code, and the file you open "
        "is never changed.",
        (
            Task(
                "What you can do",
                tiles=(
                    (
                        "EDAPage",
                        "Look",
                        "Open a CSV or Excel file and see it in charts.",
                    ),
                    (
                        "QualityPage",
                        "Check",
                        "Get a quality score and a list of problems.",
                    ),
                    (
                        "CleaningPage",
                        "Clean",
                        "Baba proposes repairs, you approve them.",
                    ),
                    (
                        "ExportPage",
                        "Share",
                        "Save the data, a report and a log.",
                    ),
                ),
            ),
            Task(
                "How the pages follow each other",
                "The sidebar lists the pages in the order of a typical session. You can go back "
                "at any time, and you can skip what you do not need.",
                terms=(
                    ("{HomePage}", "Open a file and see its first rows."),
                    ("{OverviewPage}", "Size, gaps, column types and quality at a glance."),
                    ("{ExplorerPage}", "Browse, search, filter and sort the rows."),
                    ("{EDAPage}", "Statistics and charts of columns, groups and dates."),
                    ("{QualityPage}", "What is wrong with the data, and how serious it is."),
                    ("{CleaningPage}", "Repair the data, step by step."),
                    ("{ValidationPage}", "Check the data against rules that you set."),
                    ("{FeaturesPage}", "Add new columns made from existing ones."),
                    ("{ResultsPage}", "Compare the data now with the data as loaded."),
                    ("{ReportPage}", "Put the findings into an HTML or PDF document."),
                    ("{ExportPage}", "Save the data and everything that explains it."),
                ),
                note="Until a file is open, only {HomePage}, {DocumentationPage} and {AboutPage} "
                "can be used.",
            ),
            Task(
                "Your data stays with you",
                "Everything is calculated on this computer. Baba does not upload your data, and "
                "it works without an internet connection.",
            ),
        ),
        related=("first-session", "find-your-way"),
    ),
    Topic(
        "first-session",
        START,
        "Your first session, from file to report",
        "This walk through the whole application takes a few minutes. Use a file of your own: "
        "Baba works on a copy, so nothing can happen to it.",
        (
            Task(
                "Open your file",
                steps=(
                    "In the sidebar, click {HomePage}.",
                    "Click **Browse file…** and choose a CSV or Excel file.",
                    "Click **Process**. A green message shows the number of rows and columns.",
                    "Look at the preview: are the column names and values where you expect them?",
                ),
                note="If the columns look wrong, see [[csv-options]].",
            ),
            Task(
                "See what is in it",
                steps=(
                    "Click {OverviewPage} for the size of the data, its gaps and its quality "
                    "score.",
                    "Click {QualityPage} to read what was found. The most serious findings are at "
                    "the top.",
                ),
            ),
            Task(
                "Clean it",
                steps=(
                    "Click {CleaningPage}. The safe operations are ticked already.",
                    "Read the operations that need your approval, and tick those you agree with.",
                    "Click **Preview…** to see what would change, then close the preview.",
                    "Click **Run safe + approved operations** and confirm.",
                ),
                note="Changed your mind? Click **Undo**.",
            ),
            Task(
                "Save the result",
                steps=(
                    "Click {ResultsPage} to compare the data before and after.",
                    "Click {ExportPage}, then **Export everything to a folder…**.",
                    "Choose a folder. Baba saves the cleaned data, a report and a log of every "
                    "change.",
                ),
            ),
        ),
        page="HomePage",
        related=("import-file", "quality", "clean", "export"),
    ),
    Topic(
        "find-your-way",
        START,
        "Find your way around",
        "Every page is built the same way: a title, the views of the page, and below them the "
        "tables and charts.",
        (
            Task(
                "Move between pages and views",
                points=(
                    "Click a name in the sidebar to open that page. The page you are on is "
                    "highlighted.",
                    "Many pages have several views. Click one of the blue buttons below the title, "
                    "such as **Statistics** or **Charts**, to switch. The dark one is on display.",
                    "At the right of the title, a link such as Next: Overview leads to the page "
                    "that usually follows. It appears once data is loaded.",
                    "In a small window a page can be scrolled.",
                ),
            ),
            Task(
                "What the colours of the buttons mean",
                terms=(
                    ("Blue", "Views and tools you can use at any time."),
                    ("Green", "The main action of the page, such as **Run validation**."),
                    ("Orange", "Takes something away, such as **Reset to original**."),
                    ("Grey", "Not available now, for example because nothing is selected."),
                ),
            ),
            Task(
                "Get help on a control",
                "Rest the mouse on a button, a column heading or a list without clicking. A short "
                "explanation appears for most of them.",
            ),
            Task(
                "While Baba is working",
                "Large files can take a moment. A small box at the top right says what is being "
                "calculated, and the sidebar waits until it is done.",
            ),
        ),
        related=("charts", "shortcuts"),
    ),
    # -- open and explore -------------------------------------------------------------
    Topic(
        "import-file",
        EXPLORE,
        "Open a file",
        "Baba opens CSV and text files (csv, txt, tsv) and Excel workbooks (xlsx, xlsm). It reads "
        "the file and works on a copy; your file is not changed.",
        (
            Task(
                "Choose a file and open it",
                steps=(
                    "In the sidebar, click {HomePage}.",
                    "Click **Browse file…** and choose the file. Its name appears beside the "
                    "button.",
                    "Click **Process**.",
                    "If an Excel workbook has several worksheets, choose the one you need.",
                ),
                note="You can also drag a file from a folder onto the page. It opens at once.",
            ),
            Task(
                "Check that it was read correctly",
                points=(
                    "The line of details shows the size of the file and how it was read.",
                    "The preview shows the first 100 rows. Missing values are shaded.",
                    "Import notes appear below the details if something in the file was unusual.",
                ),
            ),
            Task(
                "Open another file",
                steps=(
                    "Click **Browse file…**, choose the next file and click **Process**.",
                    "If you have changed the current data, Baba asks before it is replaced. "
                    "Export first if you want to keep it.",
                ),
            ),
            Task(
                "Start over with an empty page",
                steps=(
                    "Click **Clear**.",
                    "If you have changed the data, confirm that the changes may be discarded.",
                ),
                note="**Clear** closes the data in Baba and returns the reading options to "
                "Auto-detect. The file itself stays where it is.",
            ),
        ),
        page="HomePage",
        related=("csv-options", "overview", "problems"),
    ),
    Topic(
        "csv-options",
        EXPLORE,
        "If a CSV file looks wrong",
        "A CSV file does not say how it was written, so Baba works it out. When the preview shows "
        "strange characters or everything in one column, set the option yourself.",
        (
            Task(
                "Change how the file is read",
                steps=(
                    "On the {HomePage} page, look at the preview and find the problem in the table "
                    "below.",
                    "Choose another value for that option.",
                    "Click **Process** to read the file again.",
                ),
                terms=(
                    (
                        "Strange characters, such as Ã©",
                        "Change **Encoding**. Try utf-8 first, then cp1252.",
                    ),
                    (
                        "Everything in one column",
                        "Change **Delimiter** to the character between the values, often a "
                        "semicolon or a tab.",
                    ),
                    (
                        "The first record is used as column names",
                        "Set **Header** to None. The columns are then named column_1, column_2 "
                        "and so on.",
                    ),
                    (
                        "The column names are in the first row of data",
                        "Set **Header** to First row.",
                    ),
                ),
                note="These options are for CSV and text files. They are switched off for Excel "
                "files, which contain this information.",
            ),
        ),
        page="HomePage",
        related=("import-file", "problems"),
    ),
    Topic(
        "overview",
        EXPLORE,
        "See your data at a glance",
        "The Overview page answers the first questions about a file: how large it is, how complete "
        "it is and what kinds of columns it has.",
        (
            Task(
                "Read the key figures",
                steps=(
                    "In the sidebar, click {OverviewPage}.",
                    "Read the tiles at the top. A tile with an orange tint needs attention.",
                ),
                terms=(
                    ("Completeness", "The share of cells that hold a value."),
                    ("Quality score", "From 0 to 100. See [[quality]] for how it is calculated."),
                    ("Missing cells", "Cells without a value."),
                    ("Complete rows", "Rows in which every cell holds a value."),
                    ("Duplicate rows", "Rows that repeat an earlier row exactly."),
                    ("Memory", "The room the data takes in your computer's memory."),
                ),
            ),
            Task(
                "Go from a chart to the details",
                "Click a bar or a cell in a chart. Baba opens the page that explains it, with that "
                "column selected.",
            ),
        ),
        page="OverviewPage",
        related=("explorer", "statistics", "quality"),
    ),
    Topic(
        "explorer",
        EXPLORE,
        "Browse, search and filter rows",
        "The Explorer shows your data as a table, one page at a time. Searching, filtering and "
        "sorting change only what you see, never the data.",
        (
            Task(
                "Search for a value",
                steps=(
                    "In the sidebar, click {ExplorerPage}.",
                    "Type what you are looking for in the search box. Capital letters make no "
                    "difference.",
                    "To search one column only, choose it in the list beside the search box.",
                    "Press Enter or click **Search**.",
                ),
            ),
            Task(
                "Show only some rows",
                steps=(
                    "Beside **Filter**, choose a column.",
                    "Choose a condition, such as **contains**, **at least** or **is missing**.",
                    "Type a value, if the condition needs one, and click **Add filter**.",
                    "Add more filters to narrow the rows further.",
                ),
                note="Every filter appears as a small button above the table. Click it to remove "
                "that filter, or click **Clear** to remove the search, all filters and the "
                "sorting.",
            ),
            Task(
                "Sort the rows",
                "Click a column heading to sort from small to large. Click again for large to "
                "small, and a third time for the original order.",
            ),
            Task(
                "Hide columns",
                "In the list on the left, clear the tick of a column to hide it. **Select all** "
                "brings every column back.",
            ),
            Task(
                "Look closely at one column",
                steps=(
                    "Double-click a column in the list on the left.",
                    "Its statistics and its different values appear below the table.",
                    "Double-click a value to show only the rows that contain it.",
                ),
            ),
            Task(
                "Copy values",
                steps=(
                    "Select cells with the mouse.",
                    "Press Ctrl+C, or right-click and choose **Copy selected rows with column "
                    "names** for complete rows.",
                    "Paste into a spreadsheet or a document.",
                ),
            ),
        ),
        page="ExplorerPage",
        related=("statistics", "quality"),
    ),
    # -- analyze -------------------------------------------------------------------
    Topic(
        "statistics",
        ANALYZE,
        "Study one column at a time",
        "Start with single columns: what values they hold, how these are spread and what is "
        "unusual about them.",
        (
            Task(
                "Compare the statistics of all columns",
                steps=(
                    "In the sidebar, click {EDAPage}, then **Statistics**.",
                    "In **Show**, choose which kind of columns to list.",
                    "Rest the mouse on a heading, such as IQR, to read what it means.",
                    "Double-click a column to open its details.",
                ),
            ),
            Task(
                "See the details and a chart of a column",
                steps=(
                    "Click **Column detail**.",
                    "Choose a column. Its statistics are on the left and its chart is on the "
                    "right.",
                    "Choose another **Chart** to see the same column in a different way.",
                ),
                terms=(
                    ("Histogram", "How often values of each size occur."),
                    ("Box plot", "The middle half of the values, and values far from the rest."),
                    ("Density curve", "The shape of the distribution as a smooth line."),
                    ("Cumulative share", "The share of values up to each size."),
                    ("Normal Q-Q plot", "Points on the line mean a normal distribution."),
                    ("Bar chart, treemap", "How often each category occurs."),
                ),
                note="The list offers only charts that suit the column.",
            ),
        ),
        page="EDAPage",
        related=("missing-outliers", "relations", "charts"),
    ),
    Topic(
        "missing-outliers",
        ANALYZE,
        "Find gaps and extreme values",
        "Missing values and outliers can distort every result that follows. Both have a view of "
        "their own on the Analyze page.",
        (
            Task(
                "See where values are missing",
                steps=(
                    "In the sidebar, click {EDAPage}, then **Missing values**.",
                    "Read the table: it lists how many values each column lacks.",
                    "In **Chart**, choose **Pattern of rows** to see whether gaps occur in the "
                    "same rows.",
                ),
            ),
            Task(
                "Find outliers",
                steps=(
                    "Click **Outliers**.",
                    "Choose a **Method**. The quartile method suits most data; the Z-score suits "
                    "values that follow a bell curve.",
                    "Click a column in the table to see its values in the chart below.",
                ),
                note="An outlier is not always an error. A very high income can be real, while an "
                "age of 999 cannot. Decide before you change anything.",
            ),
        ),
        page="EDAPage",
        related=("clean", "statistics"),
    ),
    Topic(
        "relations",
        ANALYZE,
        "See how columns are related",
        "Correlation shows which numbers rise and fall together. A scatter chart shows what such a "
        "relation looks like.",
        (
            Task(
                "Find related columns",
                steps=(
                    "In the sidebar, click {EDAPage}, then **Correlation**.",
                    "Read the colours: coral means that both rise together, blue means that one "
                    "falls while the other rises. Pale means little relation.",
                    "Tick **List every pair** to see all values in a list. Otherwise only strong "
                    "relations are listed.",
                    "Click a cell of the chart to open the two columns in a scatter chart.",
                ),
                terms=(
                    ("Pearson", "Relations along a straight line."),
                    ("Spearman", "Relations in one direction, straight or curved."),
                    ("Kendall", "Like Spearman, and careful with small data."),
                ),
                note="A correlation does not show that one column causes the other.",
            ),
            Task(
                "Draw a scatter chart",
                steps=(
                    "Click **Scatter**.",
                    "Choose the **X** and **Y** columns. The chart follows your choice.",
                    "Choose a column for **Colour** to tell groups apart, or for **Size** to show "
                    "a further number.",
                ),
            ),
        ),
        page="EDAPage",
        related=("groups-time", "charts"),
    ),
    Topic(
        "groups-time",
        ANALYZE,
        "Compare groups, dates and three columns",
        "These views answer questions such as “Which region sells most?” and “Is there a season?”",
        (
            Task(
                "Compare groups",
                steps=(
                    "In the sidebar, click {EDAPage}, then **Compare**.",
                    "Choose a **Chart**. **Box plot by group** and **Mean by group** are good "
                    "starting points.",
                    "Choose the **Numeric column** to compare and the column to **Group by**.",
                ),
                note="**Spider chart** compares groups over several columns at once.",
            ),
            Task(
                "See changes over time",
                steps=(
                    "Click **Time**.",
                    "Choose the **Date column** and the **Value** to follow, or **Number of "
                    "records** to count rows.",
                    "Choose the **Period**, or leave it on automatic.",
                    "Choose a **Calendar pattern** to compare weekdays, months or hours.",
                ),
            ),
            Task(
                "Look at three columns together",
                steps=(
                    "Click **3D** and choose the three columns.",
                    "Drag the chart to turn it, and use the mouse wheel to zoom.",
                    "Click **Reset view** to return to the first view.",
                ),
            ),
        ),
        page="EDAPage",
        related=("relations", "charts"),
    ),
    Topic(
        "charts",
        ANALYZE,
        "Work with charts",
        "All charts in Baba can be read and saved in the same way.",
        (
            Task(
                "Read a value",
                "Point at a bar, a point or a cell. Its exact value appears beside the mouse. When "
                "the pointer turns into a hand, a click opens the details.",
            ),
            Task(
                "Copy or save a chart",
                steps=(
                    "Right-click the chart.",
                    "Choose **Copy chart** to paste it elsewhere, or **Save chart as…** to save it "
                    "as a PNG or SVG image.",
                ),
            ),
            Task(
                "When a chart does not show everything",
                points=(
                    "Charts of large data draw a random sample of the rows and say so. The "
                    "statistics always use every row.",
                    "A few values extremely far from all others can be left out of a chart, so "
                    "that "
                    "the rest stays readable. The chart says how many and which. Box plots and the "
                    "outlier table always include them.",
                ),
            ),
        ),
        related=("statistics", "relations", "groups-time"),
    ),
    # -- check and clean ---------------------------------------------------------------
    Topic(
        "quality",
        IMPROVE,
        "Check the quality of your data",
        "Quality Inspection looks for typical problems, such as gaps, repeated rows, dates stored "
        "as text and different spellings of one name. It changes nothing.",
        (
            Task(
                "Read the findings",
                steps=(
                    "In the sidebar, click {QualityPage}, then **Findings**.",
                    "Start with the findings marked High and Medium.",
                    "Click a finding to read what was found and what Baba recommends.",
                    "Click **Show records** to list the rows concerned.",
                    "Click **Fix in Cleaning** to go to the repair that Baba proposes.",
                ),
                note="Use **Severity**, **Dimension** and **Column** above the table to shorten "
                "the list.",
            ),
            Task(
                "Understand the score",
                "Click **Score**. The score runs from 0 to 100 and is the weighted average of "
                "these "
                "dimensions:",
                terms=(
                    ("Completeness", "Cells hold a value."),
                    ("Validity", "Values are what the column should hold, not a “?” or -999."),
                    ("Uniqueness", "Rows do not repeat an earlier row."),
                    ("Consistency", "Values are written in one way."),
                    ("Integrity", "Every record has its own identifier."),
                    ("Accuracy (your rules)", "Records follow the rules that you set."),
                ),
                note="A dimension that cannot be assessed is left out and does not lower the "
                "score. Outliers do not lower it either, because they may be correct.",
            ),
            Task(
                "Find the columns that need work",
                "Click **Charts**. The colour chart shows the quality of each column. Click a "
                "column to see its findings.",
            ),
            Task(
                "Find a column that identifies each row",
                "Click **Keys and integrity**. The table lists the columns, and pairs of columns, "
                "that can identify a record, such as an order number.",
            ),
        ),
        page="QualityPage",
        related=("clean", "rules"),
    ),
    Topic(
        "clean",
        IMPROVE,
        "Clean your data",
        "Baba proposes repairs and you decide. Nothing runs until you click one of the green "
        "buttons, and every step can be taken back.",
        (
            Task(
                "Know the two lists",
                terms=(
                    (
                        "Safe automatic operations",
                        "Tidy up without changing the meaning, such as removing spaces around a "
                        "text. They are ticked for you.",
                    ),
                    (
                        "Operations that need your approval",
                        "Can change what the data says, such as filling gaps or removing rows. "
                        "They run only if you tick them.",
                    ),
                ),
            ),
            Task(
                "Review and run",
                steps=(
                    "In the sidebar, click {CleaningPage}.",
                    "In the upper list, clear the tick of any step you do not want.",
                    "In the lower list, read **Why** and **Risks**, then tick what you approve. "
                    "**Select all** ticks everything.",
                    "Click **Preview…** to see the effect on example cells.",
                    "Click **Run safe operations** for the upper list only, or **Run safe + "
                    "approved operations** for both, and confirm.",
                ),
                note="Baba runs the steps in a sensible order, whatever the order in which you "
                "tick them. The results appear at the bottom of the page.",
            ),
            Task(
                "Choose how to fill missing values",
                steps=(
                    "Find the row for the column in the lower list.",
                    "Under **Operation**, choose a method from the list.",
                ),
                terms=(
                    ("Impute with median", "The middle value. A good choice for most numbers."),
                    ("Impute with mean", "The average. Sensitive to extreme values."),
                    ("Impute with mode", "The most frequent value. Suits categories."),
                    ("Fill with custom value", "A value that you type."),
                    ("Drop rows with missing values", "Removes the rows that have a gap."),
                ),
            ),
            Task(
                "Change or remove a proposal",
                steps=(
                    "Click a row in one of the lists, then click **Edit…**.",
                    "Change the columns or the parameters, and click **Preview** to check.",
                    "Click **Save changes**, or click the orange button **Remove from the plan** "
                    "to take the operation off the list.",
                ),
            ),
            Task(
                "Add an operation of your own",
                steps=(
                    "Click **Add operation…**.",
                    "Choose an operation on the left, or type its name to find it.",
                    "Tick the columns, fill in the parameters and click **Preview**.",
                    "Click **Add to the plan**. It runs when you run the plan.",
                ),
            ),
        ),
        page="CleaningPage",
        related=("undo", "plans", "rules"),
    ),
    Topic(
        "undo",
        IMPROVE,
        "Undo a change or start again",
        "Your file is never changed, so every step in Baba can be taken back.",
        (
            Task(
                "Take back the last step",
                steps=(
                    "In the sidebar, click {CleaningPage}.",
                    "Click **Undo**. Rest the mouse on it first to read what it takes back.",
                    "Confirm. Click again to go back further, up to ten steps.",
                ),
            ),
            Task(
                "Return to the data as loaded",
                steps=(
                    "Click **Reset to original**.",
                    "Confirm. All cleaning and all new columns are discarded.",
                ),
                note="A reset cannot be undone. Export the data, or save your plan, if you may "
                "need them again.",
            ),
        ),
        page="CleaningPage",
        related=("clean", "plans"),
    ),
    Topic(
        "plans",
        IMPROVE,
        "Reuse your work on another file",
        "If you receive the same kind of file every month, save your steps once and load them "
        "again next time.",
        (
            Task(
                "Save a cleaning plan",
                steps=(
                    "On the {CleaningPage} page, set up the operations you need.",
                    "Click **Save plan…** before you run them, and choose a name.",
                ),
            ),
            Task(
                "Use it on the next file",
                steps=(
                    "Open the new file, then go to {CleaningPage}.",
                    "Click **Load plan…** and choose the saved plan.",
                    "Tick the operations you approve. A loaded plan never approves itself.",
                    "Run the operations.",
                ),
                note="Operations for columns that the new file does not have are left out, and a "
                "note names them.",
            ),
            Task(
                "Save rules and new columns as well",
                points=(
                    "On {ValidationPage}, use **Save…** and **Load…** for your rules.",
                    "On {FeaturesPage}, click **Applied steps**, then **Save pipeline…** and "
                    "**Apply saved pipeline…**.",
                ),
            ),
        ),
        page="CleaningPage",
        related=("clean", "rules", "features"),
    ),
    Topic(
        "rules",
        IMPROVE,
        "Check your data against your own rules",
        "Only you know what is right for your data: an age lies between 0 and 120, an order number "
        "is unique. Write such knowledge down as rules, and Baba checks every row.",
        (
            Task(
                "Add a rule",
                steps=(
                    "In the sidebar, click {ValidationPage}, then **Rules**.",
                    "Click **Add rule…**.",
                    "On the left, choose what to check.",
                    "Tick the columns and fill in the limits or values.",
                    "Choose the severity: an error fails the check, a warning only reports it.",
                    "Click **Add rule**. The result appears in the table at once.",
                ),
                terms=(
                    ("Missing values", "The column must be filled."),
                    ("Uniqueness", "No value may occur twice."),
                    ("Numeric range, date range", "Values lie between two limits."),
                    ("Allowed values", "Only values from your list are accepted."),
                    ("Text pattern", "Texts have a fixed form, such as a postal code."),
                    ("Compare two columns", "For example, shipping is not before ordering."),
                    ("Reference check", "Every value exists in a list or in another file."),
                ),
            ),
            Task(
                "Let Baba suggest rules",
                steps=(
                    "Click **Suggest rules** and read the list.",
                    "Click **Add rules** if they make sense, then change or remove single rules.",
                ),
                note="Suggestions describe the data as it is now, so they pass today. They are "
                "useful for the next version of the file.",
            ),
            Task(
                "See which rows break a rule",
                "Click a rule in the table. The rows that break it are listed below. Use **Edit…** "
                "to change the selected rule and **Remove** to delete it.",
            ),
            Task(
                "Check what cleaning has changed",
                points=(
                    "**Checks** tells you whether cleaning had side effects, such as lost rows.",
                    "**Before / after** compares the key figures.",
                    "**Findings** shows which problems are solved and which remain.",
                    "**Cleaning history** lists every step that ran.",
                ),
            ),
        ),
        page="ValidationPage",
        related=("quality", "plans", "results"),
    ),
    # -- extend and share ----------------------------------------------------------------
    Topic(
        "features",
        FINISH,
        "Add new columns",
        "Feature engineering makes new columns from existing ones, such as the month of a date or "
        "the price per piece. Existing columns are never changed.",
        (
            Task(
                "Create a column",
                steps=(
                    "In the sidebar, click {FeaturesPage}, then **Create**.",
                    "Choose an operation on the left. Its description appears beside it.",
                    "Tick the columns to use and fill in the parameters.",
                    "Click **Preview** to see the new column beside the old one.",
                    "Click **Add feature**.",
                ),
                note="To calculate with columns, choose **Your own formula** and write their names "
                "in backticks, for example `price` * `quantity`.",
            ),
            Task(
                "See or take back what you added",
                "Click **Applied steps**. The table lists every step, and **Undo last step** takes "
                "back the last one.",
            ),
            Task(
                "If you prepare data for a model",
                steps=(
                    "Click **Target and training rows**.",
                    "Choose the column that the model will predict. Baba warns you if a new column "
                    "gives the answer away.",
                    "Choose the column that marks the split and tick the values of the training "
                    "rows. Averages and limits are then learned from these rows only.",
                    "Click **Use these settings**.",
                ),
                note="You can skip this if you do not build models.",
            ),
            Task(
                "Find columns that add little",
                "Click **Feature selection**, then **Review the columns**. You get advice with a "
                "reason for every column; nothing is removed.",
            ),
        ),
        page="FeaturesPage",
        related=("undo", "plans"),
    ),
    Topic(
        "results",
        FINISH,
        "See what has changed",
        "The Results page compares the current data with the data as loaded, so you can judge your "
        "work before you share it.",
        (
            Task(
                "Compare before and after",
                steps=(
                    "In the sidebar, click {ResultsPage}.",
                    "Read the message at the top: PASS, WARNING or FAIL.",
                    "Click the blue buttons below it to see the details.",
                ),
                terms=(
                    ("Summary", "The key figures, observations and the quality score."),
                    ("Before and after", "Charts of the original and the current data."),
                    ("Findings", "Problems that are resolved, that remain or that are new."),
                    ("Columns", "Every column with its type before and after."),
                    ("Steps", "All cleaning and feature steps, in order."),
                ),
                note="An arrow in a tile shows a change: 1,000 → 980 means that 20 rows were "
                "removed.",
            ),
        ),
        page="ResultsPage",
        related=("report", "export"),
    ),
    Topic(
        "report",
        FINISH,
        "Create a report",
        "A report is one document with the statistics, charts and findings of your data. Everyone "
        "can open it, also without Baba.",
        (
            Task(
                "Put the report together",
                steps=(
                    "In the sidebar, click {ReportPage}.",
                    "Under **Sections**, tick what the report should contain.",
                    "Change the title if you like. It starts as the name of your file followed by "
                    "“Report”.",
                    "Add notes for your readers. They appear below the title.",
                    "Click **Update preview** and check the result.",
                ),
            ),
            Task(
                "Save it",
                points=(
                    "**Save as HTML…** makes a file for the web browser, with a table of contents.",
                    "**Save as PDF…** makes numbered A4 pages for printing or sending.",
                    "**Open file** shows the report you saved last.",
                ),
                note="The report shows examples of your data, such as frequent values. Consider "
                "this before you send it to others.",
            ),
        ),
        page="ReportPage",
        related=("export", "results"),
    ),
    Topic(
        "export",
        FINISH,
        "Save your data and files",
        "Export saves the data as it is now, together with the documents that explain how it came "
        "about.",
        (
            Task(
                "Save the data only",
                steps=(
                    "In the sidebar, click {ExportPage}.",
                    "Click **Export data as CSV…** or **Export data as XLSX…**.",
                    "Choose a folder and a name.",
                ),
            ),
            Task(
                "Save everything in one folder",
                steps=(
                    "Under **Complete project**, tick the files you want.",
                    "Type a name for the data file, or keep the one that is suggested.",
                    "Click **Export everything to a folder…** and choose the folder.",
                ),
                terms=(
                    ("Cleaning log", "Every cleaning step and what it changed."),
                    ("Validation report", "The checks and the results of your rules."),
                    ("Feature log", "The new columns and how they were made."),
                    ("Feature pipeline, validation rules", "Files to use on other data."),
                    ("Project summary", "The key facts of the session."),
                ),
                note="If a file exists already, Baba asks before it is replaced.",
            ),
        ),
        page="ExportPage",
        related=("report", "plans"),
    ),
    # -- help ------------------------------------------------------------------------
    Topic(
        "shortcuts",
        HELP,
        "Keyboard and mouse",
        "These work anywhere they make sense and save a few clicks.",
        (
            Task(
                "Shortcuts",
                terms=(
                    ("Ctrl+O", "Choose a file (on the Import page)"),
                    ("Ctrl+C", "Copy the selected cells (in the Explorer)"),
                    ("Enter", "Start a search or add a filter (in the Explorer)"),
                    ("Tab", "Go to the next control"),
                    ("Space", "Press the selected button, or tick the selected box"),
                    ("Up and Down arrow", "Go to the next page in the sidebar, or the next row"),
                    ("Double-click", "Open the details of a column, a pair or a value"),
                    ("Right-click", "Copy a chart or cells, and more"),
                    ("Mouse wheel", "Scroll, or zoom a 3-D chart"),
                ),
            ),
        ),
        related=("find-your-way", "explorer"),
    ),
    Topic(
        "problems",
        HELP,
        "If something doesn’t work",
        "Look for the message or the situation below. Most problems are solved in a minute.",
        (
            Task(
                "The file does not open",
                points=(
                    "Check its type. Baba opens csv, xlsx, xlsm, txt and tsv files. Save an older "
                    "xls workbook as xlsx first.",
                    "Close the file in Excel, and try again.",
                    "Remove the password in Excel if the workbook is protected with one.",
                    "Check that the file has at least one row below the column names.",
                ),
            ),
            Task(
                "The data looks wrong after opening",
                "Everything in one column or strange characters are a matter of reading options. "
                "See [[csv-options]].",
            ),
            Task(
                "A page in the sidebar is grey",
                "It needs data. Open a file on {HomePage} first. While Baba is calculating, wait "
                "for a moment.",
            ),
            Task(
                "A button is grey",
                "Select something first: **Edit…** needs a selected row, and **Process** needs a "
                "chosen file. Rest the mouse on the button to read more.",
            ),
            Task(
                "A date column is treated as text",
                steps=(
                    "Go to {CleaningPage}.",
                    "Tick **Parse dates** for that column. Check the format: %d/%m/%Y means day, "
                    "month, year.",
                    "Click **Run safe + approved operations**.",
                ),
            ),
            Task(
                "It takes a long time",
                "Very large files need time and memory. Close other programs, or open a file with "
                "fewer columns.",
            ),
        ),
        related=("import-file", "csv-options"),
    ),
    Topic(
        "glossary",
        HELP,
        "Words used in Baba",
        "Short explanations of the terms that you meet on the pages.",
        (
            Task(
                "Terms",
                terms=(
                    ("Categorical", "A column of names or labels, such as a city."),
                    ("Dataset", "The table you have opened."),
                    ("Delimiter", "The character between the values of a CSV file."),
                    ("Distinct", "How many different values a column has."),
                    ("Encoding", "The way letters are stored in a text file."),
                    ("Finding", "Something in the data that deserves attention."),
                    ("Identifier", "A column that names each record, such as a customer number."),
                    ("Impute", "Fill a missing value with a calculated one."),
                    ("IQR", "The distance between the lower and the upper quartile."),
                    ("Mean", "The average."),
                    ("Median", "The middle value: half are smaller, half are larger."),
                    ("Mode", "The most frequent value."),
                    ("Outlier", "A value far away from the others."),
                    ("Plan", "The list of cleaning operations before they run."),
                    ("Quartile", "One of the values that divide sorted data into quarters."),
                    ("Skewness", "How lopsided a distribution is. Zero is symmetrical."),
                    ("Standard deviation", "The usual distance from the mean."),
                ),
            ),
        ),
        related=("welcome", "statistics"),
    ),
)

BY_KEY: dict[str, Topic] = {topic.key: topic for topic in TOPICS}
