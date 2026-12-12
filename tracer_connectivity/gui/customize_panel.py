"""Panel to customize the figures: settings of the shown figure and the style of all."""

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDoubleValidator, QIcon, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QSpinBox, QStackedWidget, QTabBar,
                               QVBoxLayout, QWidget)

from ..figures import customize as cz
from ..figures.style import plt
from . import theme

PANEL_WIDTH = 340
NO_AXES = {"Fig6": "network", "Fig8": "brain sections", "Fig9": "brain sections"}
NAMES = {"accepted": "Accepted", "rejected": "Rejected", "contra": "Contralateral",
         "text": "Text", "text2": "Axes and ticks", "grid": "Grid lines"}


def _section(text):
    label = QLabel(text.upper())
    label.setObjectName("sectionLabel")
    return label


def _form():
    form = QFormLayout()
    form.setHorizontalSpacing(12)
    form.setVerticalSpacing(8)
    form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    return form


class NumberEdit(QLineEdit):
    """A number that can be left empty ("auto": the figure's own value)."""

    def __init__(self, placeholder="auto", positive=False):
        super().__init__()
        self.setPlaceholderText(placeholder)
        validator = QDoubleValidator(0.0 if positive else -1e12, 1e12, 6)
        validator.setNotation(QDoubleValidator.ScientificNotation)
        self.setValidator(validator)

    def value(self):
        text = self.text().strip().replace(",", ".")
        try:
            return float(text) if text else None
        except ValueError:
            return None

    def set_value(self, value):
        self.setText("" if value is None else f"{value:.4g}")
        self.setCursorPosition(0)


class ColorButton(QPushButton):
    changed = Signal()

    def __init__(self, title):
        super().__init__()
        self.title = title
        self.color = "#000000"
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(120)
        self.clicked.connect(self._choose)

    def set_color(self, color):
        self.color = QColor(color).name()
        swatch = QPixmap(18, 18)
        swatch.fill(Qt.transparent)
        painter = QPainter(swatch)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(self.color))
        painter.setPen(QColor(theme.COLORS["border2"]))
        painter.drawRoundedRect(1, 1, 16, 16, 4, 4)
        painter.end()
        self.setIcon(QIcon(swatch))
        self.setText(self.color)

    def _choose(self):
        color = QColorDialog.getColor(QColor(self.color), self, self.title)
        if color.isValid():
            self.set_color(color.name())
            self.changed.emit()


def colormap_icon(name, size=QSize(64, 14)):
    pixmap = QPixmap(size)
    painter = QPainter(pixmap)
    gradient = QLinearGradient(0, 0, size.width(), 0)
    try:
        cmap = plt.get_cmap(name)
    except ValueError:
        cmap = plt.get_cmap("Blues")
    for i in range(11):
        r, g, b, _ = cmap(i / 10)
        gradient.setColorAt(i / 10, QColor.fromRgbF(r, g, b))
    painter.fillRect(pixmap.rect(), gradient)
    painter.end()
    return QIcon(pixmap)


class CustomizePanel(QFrame):
    """Emits `changed` (debounced) whenever a setting changes."""

    changed = Signal()
    apply_requested = Signal()
    save_requested = Signal()
    load_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setProperty("card", True)
        self.setFixedWidth(PANEL_WIDTH)
        self._style = cz.default_style()
        self._number = None
        self._facts = None          # the figure's own values (shown when not overridden)
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(350)
        self._timer.timeout.connect(self.changed.emit)

        col = QVBoxLayout(self)
        col.setContentsMargins(16, 14, 16, 14)
        col.setSpacing(10)
        head = QHBoxLayout()
        title = QLabel("Customize")
        title.setObjectName("cardTitle")
        head.addWidget(title)
        head.addStretch()
        self.figure_label = QLabel("")
        self.figure_label.setObjectName("hint")
        head.addWidget(self.figure_label)
        col.addLayout(head)

        self.tabs = QTabBar()
        self.tabs.setObjectName("segments")
        self.tabs.addTab("This figure")
        self.tabs.addTab("All figures")
        self.tabs.setExpanding(True)
        self.tabs.setDrawBase(False)
        col.addWidget(self.tabs)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._scroll(self._figure_page()))
        self.pages.addWidget(self._scroll(self._global_page()))
        self.tabs.currentChanged.connect(self.pages.setCurrentIndex)
        col.addWidget(self.pages, 1)

        self.warning = QLabel("")
        self.warning.setObjectName("noteWarn")
        self.warning.setWordWrap(True)
        self.warning.setVisible(False)
        col.addWidget(self.warning)
        self.state = QLabel("")
        self.state.setObjectName("hint")
        self.state.setWordWrap(True)
        col.addWidget(self.state)
        self.apply_button = QPushButton("Apply to all figures")
        self.apply_button.setObjectName("primary")
        self.apply_button.setCursor(Qt.PointingHandCursor)
        self.apply_button.setToolTip("Draw and save every figure of this run with these "
                                     "settings (PNG, SVG, PDF)")
        self.apply_button.clicked.connect(self.apply_requested.emit)
        col.addWidget(self.apply_button)
        files = QHBoxLayout()
        files.setSpacing(6)
        for text, signal, tip in (
                ("Save style…", self.save_requested, "Save these settings to reuse them in "
                                                     "other runs"),
                ("Load style…", self.load_requested, "Load settings saved from another run")):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(signal.emit)
            files.addWidget(button, 1)
        col.addLayout(files)
        restore = QPushButton("Restore default style")
        restore.setProperty("flat", True)
        theme.bind_icon(restore, "redraw")
        restore.setToolTip("Go back to the predefined style for all figures (then Apply to "
                           "save the figures)")
        restore.clicked.connect(self.restore_defaults)
        col.addWidget(restore, 0, Qt.AlignHCenter)
        self._load_global()          # the fields start from the default style
        self._load_figure()
        self.set_dirty(False)

    @staticmethod
    def _scroll(widget):
        scroll = QScrollArea()
        scroll.setWidget(widget)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        widget.setObjectName("panelInner")
        scroll.viewport().setObjectName("panelInner")
        return scroll

    # ---- pages ----------------------------------------------------------------------------

    def _figure_page(self):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 4, 8, 4)
        col.setSpacing(10)
        self.f = {}

        col.addWidget(_section("Text"))
        form = _form()
        for key, label in (("title", "Title"), ("xlabel", "X label"), ("ylabel", "Y label")):
            edit = QLineEdit()
            edit.textChanged.connect(self._edited)
            self.f[key] = edit
            form.addRow(label, edit)
        col.addLayout(form)

        self.axes_box = QWidget()
        box = QVBoxLayout(self.axes_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        box.addWidget(_section("Axes"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        grid.addWidget(QLabel(""), 0, 0)
        for c, text in enumerate(("min", "max", "tick step"), start=1):
            head = QLabel(text)
            head.setObjectName("hint")
            grid.addWidget(head, 0, c)
        for r, axis in enumerate(("x", "y"), start=1):
            grid.addWidget(QLabel(axis.upper()), r, 0)
            for c, key in enumerate((f"{axis}min", f"{axis}max", f"{axis}step"), start=1):
                edit = NumberEdit(positive=key.endswith("step"))
                edit.textChanged.connect(self._edited)
                self.f[key] = edit
                grid.addWidget(edit, r, c)
        box.addLayout(grid)
        hint = QLabel("The fields show the figure's own values; change one to set it. "
                      "Empty = automatic.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        box.addWidget(hint)
        form = _form()
        self.f["xrotation"] = QSpinBox()
        self.f["xrotation"].setRange(-1, 90)
        self.f["xrotation"].setSpecialValueText("auto")
        self.f["xrotation"].setSuffix("°")
        self.f["xrotation"].valueChanged.connect(self._edited)
        form.addRow("X label rotation", self.f["xrotation"])
        box.addLayout(form)
        col.addWidget(self.axes_box)
        self.no_axes = QLabel("")
        self.no_axes.setObjectName("hint")
        self.no_axes.setWordWrap(True)
        col.addWidget(self.no_axes)

        col.addWidget(_section("Legend and size"))
        form = _form()
        self.f["legend"] = QComboBox()
        self.f["legend"].addItems(list(cz.LEGEND_PLACES))
        self.f["legend"].currentIndexChanged.connect(self._edited)
        form.addRow("Legend", self.f["legend"])
        size = QHBoxLayout()
        size.setSpacing(6)
        for key in ("width", "height"):
            edit = NumberEdit(positive=True)
            edit.setPlaceholderText("auto")
            edit.textChanged.connect(self._edited)
            self.f[key] = edit
            size.addWidget(edit)
        unit = QLabel("in")
        unit.setObjectName("hint")
        size.addWidget(unit)
        form.addRow("Width × height", size)
        col.addLayout(form)
        reset = QPushButton("Reset this figure")
        reset.setProperty("flat", True)
        theme.bind_icon(reset, "redraw")
        reset.clicked.connect(self._reset_figure)
        col.addWidget(reset, 0, Qt.AlignLeft)
        col.addStretch()
        return page

    def _global_page(self):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 4, 8, 4)
        col.setSpacing(10)
        self.g = {}

        col.addWidget(_section("Colours"))
        form = _form()
        for key, label in NAMES.items():
            button = ColorButton(label)
            button.changed.connect(self._edited)
            self.g[key] = button
            form.addRow(label, button)
        cmap = QComboBox()
        cmap.setIconSize(QSize(64, 14))
        for name in cz.COLORMAPS:
            try:
                plt.get_cmap(name)
            except ValueError:
                continue              # not in this matplotlib version
            cmap.addItem(colormap_icon(name), name)
        cmap.currentIndexChanged.connect(self._edited)
        cmap.setToolTip("Matrices, network, projection map and rank shades. Only perceptually "
                        "uniform colour maps, so the shading follows the values.")
        self.g["cmap"] = cmap
        form.addRow("Colour map", cmap)
        col.addLayout(form)

        col.addWidget(_section("Text"))
        form = _form()
        font = QComboBox()
        font.addItems(list(cz.FONTS))
        font.setEditable(True)
        font.setToolTip("If the font is not installed, Arial or DejaVu Sans is used")
        font.currentTextChanged.connect(self._edited)
        self.g["font"] = font
        form.addRow("Font", font)
        for key, label in (("title_size", "Titles"), ("label_size", "Axis labels"),
                           ("tick_size", "Tick labels"), ("legend_size", "Legend"),
                           ("font_size", "Base size")):
            spin = QDoubleSpinBox()
            spin.setRange(4, 40)
            spin.setSingleStep(0.5)
            spin.setDecimals(1)
            spin.setSuffix(" pt")
            spin.valueChanged.connect(self._edited)
            self.g[key] = spin
            form.addRow(label, spin)
        scale = QDoubleSpinBox()
        scale.setRange(0.5, 2.5)
        scale.setSingleStep(0.05)
        scale.setDecimals(2)
        scale.setSuffix(" ×")
        scale.setToolTip("Other text: values in cells, panel headers, annotations")
        scale.valueChanged.connect(self._edited)
        self.g["other_text_scale"] = scale
        form.addRow("Other text", scale)
        values = QCheckBox("Values written in matrix cells")
        values.toggled.connect(self._edited)
        self.g["cell_values"] = values
        form.addRow(values)
        col.addLayout(form)

        col.addWidget(_section("Axes and markers"))
        form = _form()
        for key, label, low, high, step in (("axis_width", "Axis line width", 0.2, 5, 0.1),
                                            ("tick_length", "Tick length", 0, 15, 0.5),
                                            ("tick_width", "Tick width", 0.2, 5, 0.1),
                                            ("marker_scale", "Marker size", 0.3, 4, 0.1)):
            spin = QDoubleSpinBox()
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setDecimals(2 if key == "marker_scale" else 1)
            if key == "marker_scale":
                spin.setSuffix(" ×")
            spin.valueChanged.connect(self._edited)
            self.g[key] = spin
            form.addRow(label, spin)
        direction = QComboBox()
        direction.addItems(["out", "in", "inout"])
        direction.currentIndexChanged.connect(self._edited)
        self.g["tick_direction"] = direction
        form.addRow("Tick direction", direction)
        box = QCheckBox("Frame on all four sides")
        box.toggled.connect(self._edited)
        self.g["box"] = box
        form.addRow(box)
        col.addLayout(form)
        col.addStretch()
        return page

    # ---- state ----------------------------------------------------------------------------

    def set_style(self, style):
        self._style = cz.copy_style(style)
        self._load_global()
        self._load_figure()

    def style(self):
        return cz.copy_style(self._style)

    def set_figure(self, number, label):
        if number != self._number:
            self._facts = None
        self._number = number
        self.figure_label.setText(label)
        kind = NO_AXES.get(number)
        self.axes_box.setVisible(kind is None)
        self.no_axes.setVisible(kind is not None)
        self.no_axes.setText(f"This figure shows {kind}: it has no axes to set." if kind
                             else "")
        self._load_figure()

    def set_facts(self, facts):
        """The shown figure's own values: displayed in the fields that are not set."""
        self._facts = facts
        self._load_figure()
        self.set_dirty(self.apply_button.isEnabled())

    def _fact(self, key):
        return (self._facts or {}).get(key)

    def refresh_theme(self):
        for widget in self.g.values():
            if isinstance(widget, ColorButton):
                widget.set_color(widget.color)

    def set_dirty(self, dirty):
        self.apply_button.setEnabled(dirty)
        self.state.setText("Preview: not saved yet. Apply to save the figures." if dirty else
                           "Changes are previewed here, then applied to every figure.")

    def set_warnings(self, warnings):
        self.warning.setText("\n".join(warnings))
        self.warning.setVisible(bool(warnings))

    def _load_global(self):
        self._loading = True
        glob = self._style["global"]
        for key, widget in self.g.items():
            value = glob[key]
            if isinstance(widget, ColorButton):
                widget.set_color(value)
            elif isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QDoubleSpinBox):
                widget.setValue(float(value))
            elif key == "font":
                widget.setCurrentText(str(value))
            else:
                index = widget.findText(str(value))
                widget.setCurrentIndex(max(index, 0))
        self._loading = False

    def _load_figure(self):
        """Each field shows its setting if there is one, otherwise the figure's own value."""
        self._loading = True
        settings = cz.figure_settings(self._style, self._number) if self._number else \
            dict(cz.DEFAULT_FIGURE)
        notes = (self._facts or {}).get("notes", {})
        for key, widget in self.f.items():
            value = settings[key]
            if value in (None, "") and key != "legend":
                value = self._fact(key)
            locked = notes.get(key) in ("categories", "log axis", "symlog axis", "logit axis")
            widget.setEnabled(not locked)
            if isinstance(widget, NumberEdit):
                widget.set_value(None if locked else value)
                short = {"categories": "names", "log axis": "log"}.get(notes.get(key),
                                                                        notes.get(key))
                widget.setPlaceholderText(short or ("…" if self._facts is None else "auto"))
                widget.setToolTip("Named categories: no numeric limits or tick spacing"
                                  if notes.get(key) == "categories" else
                                  "Tick spacing applies to linear axes only" if locked else
                                  "Empty = automatic")
            elif isinstance(widget, QLineEdit):
                widget.setText(value or "")
                widget.setCursorPosition(0)
                widget.setPlaceholderText("none" if self._facts is not None else "…")
            elif isinstance(widget, QSpinBox):
                widget.setValue(-1 if value is None else int(value))
            else:
                widget.setCurrentIndex(max(widget.findText(str(value or "auto")), 0))
        self._loading = False

    @staticmethod
    def _value(widget, key, defaults):
        if isinstance(widget, ColorButton):
            return widget.color
        if isinstance(widget, QCheckBox):
            return widget.isChecked()
        if isinstance(widget, QDoubleSpinBox):
            return round(widget.value(), 3)
        if isinstance(widget, NumberEdit):
            return widget.value()
        if isinstance(widget, QLineEdit):
            return widget.text().strip()
        if isinstance(widget, QSpinBox):
            return None if widget.value() < 0 else widget.value()
        return widget.currentText().strip() or defaults[key]

    def _edited(self, *_):
        """Store the one setting that changed; every other setting stays as it was."""
        if self._loading:
            return
        widget = self.sender()
        for key, candidate in self.g.items():
            if candidate is widget:
                self._style["global"][key] = self._value(widget, key, cz.DEFAULT_GLOBAL)
                break
        else:
            for key, candidate in self.f.items():
                if candidate is widget and self._number:
                    value = self._value(widget, key, cz.DEFAULT_FIGURE)
                    settings = self._style["figures"].setdefault(self._number, {})
                    if value == cz.DEFAULT_FIGURE[key] or self._same_as_figure(key, value):
                        settings.pop(key, None)
                    else:
                        settings[key] = value
                    if not settings:
                        self._style["figures"].pop(self._number, None)
                    break
        self._timer.start()

    def _reset_figure(self):
        if self._number:
            self._style["figures"].pop(self._number, None)
            self._load_figure()
            self._timer.start()

    def _same_as_figure(self, key, value):
        own = self._fact(key)
        if own is None or value is None:
            return False
        if isinstance(own, (int, float)) and isinstance(value, (int, float)):
            return float(f"{float(value):.4g}") == float(f"{float(own):.4g}")
        return str(value) == str(own)

    def restore_defaults(self):
        self._reset_all()

    def _reset_all(self):
        self._style = cz.default_style()
        self._load_global()
        self._load_figure()
        self._timer.start()
