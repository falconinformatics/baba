"""Forms for operation and rule parameters, and a searchable column checklist."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from baba.exceptions import BABAError
from baba.features import FeatureSpec
from baba.theme import TOKENS

#: How the value of a parameter is typed. Everything not listed is "auto": a number if it
#: looks like one, otherwise text.
KINDS: dict[str, str] = {
    "name": "text",
    "pattern": "text",
    "find": "text",
    "replacement": "text",
    "remove": "text",
    "format": "text",
    "thousands_separator": "text",
    "decimal_separator": "text",
    "label": "text",
    "expression": "text",
    "formula": "text",
    "condition": "text",
    "reference": "text",
    "file": "text",
    "file_column": "text",
    "group_by": "column",
    "values": "list",
    "formats": "list",
    "expected": "list",
    "order": "list",
    "edges": "list",
    "parts": "list",
    "measures": "list",
    "mapping": "mapping",
    "factors": "mapping",
}
LABELS: dict[str, str] = {
    "target": "New type",
    "errors": "Values that do not fit",
    "thousands_separator": "Thousands separator",
    "decimal_separator": "Decimal separator",
    "format": "Date format, e.g. %d.%m.%Y",
    "formats": "Date formats",
    "method": "Method",
    "action": "What to do",
    "keep": "Record to keep",
    "value": "Value",
    "label": "Label",
    "case": "Letter case",
    "mapping": "Old value = new value",
    "values": "Values",
    "find": "Find",
    "replacement": "Replace with",
    "regex": "Regular expression",
    "match_case": "Match case",
    "min": "Smallest allowed",
    "max": "Largest allowed",
    "pattern": "Regular expression",
    "factors": "Unit = factor",
    "no_unit_factor": "Factor without a unit",
    "remove": "Characters to remove",
    "width": "Pad with zeros to length",
    "decimals": "Decimal places",
    "statistic": "Statistic",
    "group_by": "Group by",
    "missing_percent": "Missing at least (%)",
    "max_percent": "Missing allowed (%)",
    "case_sensitive": "Letter case matters",
    "type": "Type",
    "operator": "Comparison",
    "expression": "Condition that must hold",
    "file": "Reference file (CSV or XLSX)",
    "file_column": "Column in that file",
    "expected": "Expected columns",
    "allow_extra": "Other columns allowed",
    "same_order": "Order must match",
}
CHOICE_TEXT: dict[Any, str] = {
    "raise": "stop and change nothing",
    "coerce": "become missing",
    True: "yes",
    False: "no",
    "iqr": "quartile fences (IQR)",
    "zscore": "z-score",
    "clip": "limit them to the usual range",
    "set_missing": "make them missing",
    "remove_rows": "remove their rows",
    "capitalize": "First letter only",
    "title": "Every Word",
    "lower": "lower case",
    "upper": "UPPER CASE",
    "keep": "leave as it is",
    "std": "standard deviation",
    "string": "text",
    "datetime": "date and time",
}
PLACEHOLDERS = {
    "list": "one per line",
    "mapping": "one per line:  old = new",
}


class FormError(BABAError):
    """A form field does not hold a usable value."""


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    default: Any = None
    choices: tuple[Any, ...] = ()
    required: bool = False
    help: str = ""

    @property
    def kind(self) -> str:
        if self.choices or isinstance(self.default, bool):
            return "choice"
        return KINDS.get(self.name, "auto")


def fields_of_operation(spec: Any) -> list[Field]:
    """Fields for a cleaning operation or a validation rule kind (they share a shape)."""
    required: tuple[str, ...] = (
        getattr(spec, "required_params", None) or getattr(spec, "required", None) or ()
    )
    names = [*required, *(n for n in spec.defaults if n not in required)]
    return [
        Field(
            name,
            LABELS.get(name, name.replace("_", " ").capitalize()),
            spec.defaults.get(name),
            tuple(spec.choices.get(name, ()))
            or ((True, False) if isinstance(spec.defaults.get(name), bool) else ()),
            name in required,
        )
        for name in names
    ]


def fields_of_feature(spec: FeatureSpec) -> list[Field]:
    return [
        Field(p.name, p.label, p.default, tuple(p.choices), p.required, p.help) for p in spec.params
    ]


def parse_value(text: str) -> Any:
    """``12`` and ``1.5`` as numbers, ``"12"`` in quotes and anything else as text."""
    text = text.strip()
    if not text:
        return None
    if len(text) > 1 and text[0] == text[-1] == '"':
        return text[1:-1]
    plain = text.lstrip("+-")
    # 007 is an identifier, not the number 7
    if plain[:1] == "0" and plain[1:2].isdigit():
        return text
    try:
        return int(text)
    except ValueError:
        pass
    try:
        value = float(text)
    except ValueError:
        return text
    return value if plain[:1].isdigit() or plain[:1] == "." else text  # not "nan" or "inf"


def _show(value: Any) -> str:
    """The text that :func:`parse_value` reads back as ``value``."""
    if value is None:
        return ""
    if isinstance(value, str) and (parse_value(value) != value or value != value.strip()):
        return f'"{value}"'
    return str(value)


def parse_list(text: str) -> list[Any]:
    stripped = text.strip()
    if stripped.startswith("["):
        try:
            loaded = json.loads(stripped)
        except ValueError as exc:
            raise FormError(f"This list is not valid JSON: {exc}") from None
        return list(loaded)
    parts = text.splitlines() if "\n" in stripped else stripped.split(",")
    return [v for v in map(parse_value, parts) if v is not None]


def parse_mapping(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("{"):
        try:
            return dict(json.loads(stripped))
        except ValueError as exc:
            raise FormError(f"This mapping is not valid JSON: {exc}") from None
    result: dict[str, Any] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        old, separator, new = line.partition("=")
        if not separator:
            raise FormError(f"Write every line as  old = new  ({line.strip()!r} has no '=').")
        key = parse_value(old)
        value = parse_value(new)
        result["" if key is None else str(key)] = "" if value is None else value
    return result


class ParamForm(QWidget):
    """One input per parameter, built from :class:`Field` descriptions."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._form = QFormLayout(self)
        self._form.setContentsMargins(0, 0, 0, 0)
        self._form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self._read: dict[str, tuple[Field, Callable[[], Any]]] = {}
        self.inputs: dict[str, QWidget] = {}

    def set_fields(
        self,
        fields: Iterable[Field],
        columns: Sequence[str] = (),
        values: Mapping[str, Any] | None = None,
    ) -> None:
        while self._form.rowCount():
            self._form.removeRow(0)
        self._read.clear()
        self.inputs.clear()
        for item in fields:
            value = (values or {}).get(item.name, item.default)
            widget = self._input(item, columns, value)
            label = QLabel(item.label + (" *" if item.required else ""))
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setBuddy(widget)
            widget.setAccessibleName(item.label)
            if item.help:
                widget.setToolTip(item.help)
            self._form.addRow(label, widget)
            self.inputs[item.name] = widget

    def _input(self, item: Field, columns: Sequence[str], value: Any) -> QWidget:
        kind = item.kind
        if kind in ("choice", "column"):
            combo = QComboBox()
            options = list(item.choices) if kind == "choice" else list(columns)
            if kind == "column" and value is None:
                combo.addItem("(choose a column)", None)
            for option in options:
                text = CHOICE_TEXT.get(option, str(option)) if kind == "choice" else str(option)
                combo.addItem(text, option)
            if value in options:
                combo.setCurrentIndex(combo.count() - len(options) + options.index(value))
            combo.currentIndexChanged.connect(lambda _i: self.changed.emit())
            self._read[item.name] = (item, combo.currentData)
            return combo
        if kind in ("list", "mapping"):
            area = QPlainTextEdit()
            area.setPlaceholderText(PLACEHOLDERS[kind])
            area.setMaximumHeight(96)
            area.setTabChangesFocus(True)
            if kind == "list":
                items = value.split(",") if isinstance(value, str) else value or []
                area.setPlainText(
                    "\n".join(_show(v.strip() if isinstance(v, str) else v) for v in items)
                )
            else:
                area.setPlainText(
                    "\n".join(f"{_show(k)} = {_show(v)}" for k, v in (value or {}).items())
                )
            area.textChanged.connect(self.changed.emit)
            parse = parse_list if kind == "list" else parse_mapping
            self._read[item.name] = (item, lambda: parse(area.toPlainText()))
            return area
        if item.name == "file":
            return self._file_input(item, value)
        line = QLineEdit(str(value) if kind == "text" and value is not None else _show(value))
        if item.help:
            line.setPlaceholderText(item.help)
        elif not item.required and value is None:
            line.setPlaceholderText("optional")
        line.textChanged.connect(lambda _t: self.changed.emit())
        self._read[item.name] = (
            item,
            line.text if kind == "text" else lambda: parse_value(line.text()),
        )
        return line

    def _file_input(self, item: Field, value: Any) -> QWidget:
        """A path that can be typed or chosen."""
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        line = QLineEdit("" if value is None else str(value))
        line.setPlaceholderText("optional")
        line.textChanged.connect(lambda _t: self.changed.emit())
        browse = QPushButton("Browse…")

        def choose() -> None:
            path, _ = QFileDialog.getOpenFileName(
                self, item.label, line.text(), "Tables (*.csv *.tsv *.txt *.xlsx *.xlsm)"
            )
            if path:
                line.setText(path)

        browse.clicked.connect(choose)
        row.addWidget(line, 1)
        row.addWidget(browse)
        box.setFocusProxy(line)
        self._read[item.name] = (item, line.text)
        return box

    def values(self) -> dict[str, Any]:
        """The parameters as entered. Raises :class:`FormError` when one is unusable."""
        found: dict[str, Any] = {}
        for name, (item, read) in self._read.items():
            value = read()
            empty = value is None or (isinstance(value, (str, list, dict)) and not value)
            if empty and item.required:
                raise FormError(f"{item.label} is needed.")
            if empty and item.default is None:
                continue
            found[name] = value
        return found


class ColumnPicker(QWidget):
    """A checklist of columns with a search box and "all / none" buttons."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a column…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        row.addWidget(self.search, 1)
        self.buttons = []
        for text, state in (("All", True), ("None", False)):
            button = QPushButton(text)
            button.setToolTip(f"{'Select' if state else 'Clear'} every column listed below")
            button.clicked.connect(lambda _c=False, on=state: self.check_all(on))
            row.addWidget(button)
            self.buttons.append(button)
        layout.addLayout(row)
        self.list = QListWidget()
        self.list.setAccessibleName("Columns")
        self.list.itemChanged.connect(lambda _i: self.changed.emit())
        layout.addWidget(self.list, 1)

    def set_columns(
        self, columns: Iterable[str], notes: Mapping[str, str] | None = None, keep: bool = True
    ) -> None:
        """Fill the list; columns that were ticked stay ticked (``keep``)."""
        ticked = set(self.selected()) if keep else set()
        self.list.blockSignals(True)
        self.list.clear()
        for name in columns:
            note = (notes or {}).get(name)
            item = QListWidgetItem(f"{name}  [{note}]" if note else name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setToolTip(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in ticked else Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        self._filter()

    def _items(self) -> list[QListWidgetItem]:
        return [self.list.item(i) for i in range(self.list.count())]

    def _filter(self, _text: str = "") -> None:
        needle = self.search.text().strip().casefold()
        for item in self._items():
            item.setHidden(needle not in str(item.data(Qt.ItemDataRole.UserRole)).casefold())

    def selected(self) -> list[str]:
        return [
            str(item.data(Qt.ItemDataRole.UserRole))
            for item in self._items()
            if item.checkState() == Qt.CheckState.Checked
        ]

    def select(self, columns: Iterable[str]) -> None:
        wanted = set(columns)
        self.list.blockSignals(True)
        for item in self._items():
            on = item.data(Qt.ItemDataRole.UserRole) in wanted
            item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        self.list.blockSignals(False)
        self.changed.emit()

    def check_all(self, on: bool) -> None:
        """Tick or clear every column that the search shows."""
        self.list.blockSignals(True)
        for item in self._items():
            if not item.isHidden():
                item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        self.list.blockSignals(False)
        self.changed.emit()


#: Heights in an :class:`OperationList`; a group heading has some room above it.
ROW_HEIGHT, HEADING_HEIGHT = 29, 40


class OperationList(QWidget):
    """A searchable list of operations under group headings."""

    #: The name of the chosen operation.
    chosen = Signal(str)

    def __init__(
        self,
        items: Iterable[tuple[str, str, str, str]],
        parent: QWidget | None = None,
        *,
        find: str = "Find an operation…",
        name: str = "Operations",
        words: Mapping[str, str] | None = None,
    ) -> None:
        """``items``: (group, name, label, description) in the order to list them. ``words``
        holds further text by name that the search looks through."""
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText(find)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("grouped")
        self.list.setAccessibleName(name)
        layout.addWidget(self.list, 1)
        self._words = dict(words or {})
        group = None
        for heading, key, label, description in items:
            if heading != group:
                group = heading
                item = QListWidgetItem(heading)
                font = item.font()
                font.setBold(True)
                item.setFont(font)
                item.setForeground(QColor(TOKENS["accent_text"]))
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
                item.setSizeHint(QSize(0, HEADING_HEIGHT if self.list.count() else ROW_HEIGHT))
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list.addItem(item)
            item = QListWidgetItem(f"    {label}")
            item.setSizeHint(QSize(0, ROW_HEIGHT))
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setToolTip(description)
            self.list.addItem(item)
        self.list.currentItemChanged.connect(self._changed)

    def _changed(self, item: QListWidgetItem | None, _old: object = None) -> None:
        name = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if name:
            self.chosen.emit(name)

    def current(self) -> str | None:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def choose(self, name: str) -> None:
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.ItemDataRole.UserRole) == name:
                self.list.setCurrentRow(i)

    def visible(self) -> list[str]:
        """Names of the operations that the search shows."""
        items = (self.list.item(i) for i in range(self.list.count()))
        return [
            str(item.data(Qt.ItemDataRole.UserRole))
            for item in items
            if item.data(Qt.ItemDataRole.UserRole) and not item.isHidden()
        ]

    def _filter(self, search: str) -> None:
        needle = search.strip().casefold()
        heading: QListWidgetItem | None = None
        shown = False
        for i in range(self.list.count()):
            item = self.list.item(i)
            key = item.data(Qt.ItemDataRole.UserRole)
            if key is None:
                if heading is not None:
                    heading.setHidden(not shown)
                heading, shown = item, False
                continue
            text = f"{item.text()} {item.toolTip()} {self._words.get(key, '')}"
            match = needle in text.casefold()
            item.setHidden(not match)
            shown = shown or match
        if heading is not None:
            heading.setHidden(not shown)
