"""Main window: region choice, analysis settings and results."""

import json
import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
    QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QScrollArea,
    QSpinBox, QStackedWidget, QTableView, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, figures, pipeline, regions, report
from ..config import Config, RunSpec, check_run_name
from . import tasks, theme
from ..figures import customize as cz
from .customize_panel import PANEL_WIDTH, CustomizePanel
from .dialogs import AboutDialog, ThresholdDialog
from .effects import Constellation, Spinner, Stage, Toast, glow, slide
from .widgets import (FigureList, FigureWindow, FrameModel, ImageView, RegionBrowser,
                      RegionList, ZoomBar, flat_button, open_path)

TABLE_NAMES = {
    "strength_cells": "Strength per connection",
    "rank_cells": "Rank per connection",
    "cohort_sizes": "Experiments per connection",
    "strength_median_matrix": "Strength matrix (medians)",
    "strength_experiments": "Strength per experiment",
    "rank_experiments": "Rank per experiment",
    "target_profile": "Brain-wide target profile",
    "experiment_qc": "Injection QC per experiment",
    "pair_qc": "Experiment × target (injection in target)",
    "rejections": "QC decisions (counts)",
    "ipsi_contra_cells": "Ipsi/contra per connection",
    "ipsi_contra_experiments": "Ipsi/contra per experiment",
    "ipsi_contra_injections": "Injected hemisphere per experiment",
}


SETUP_WIDTH = 410
OPTIONS_WIDTH = 300
PAGES = ("Summary", "Figures", "Tables", "Log")


def card(title=None, step=None, hint=None):
    """A rounded panel with an optional numbered title row."""
    frame = QFrame()
    frame.setProperty("card", True)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 14, 16, 16)
    layout.setSpacing(10)
    if title:
        row = QHBoxLayout()
        row.setSpacing(10)
        if step is not None:
            badge = QLabel(str(step))
            badge.setObjectName("stepBadge")
            badge.setAlignment(Qt.AlignCenter)
            row.addWidget(badge)
        label = QLabel(title)
        label.setObjectName("cardTitle")
        row.addWidget(label)
        row.addStretch()
        if hint:
            note = QLabel(hint)
            note.setObjectName("hint")
            row.addWidget(note)
        layout.addLayout(row)
    return frame, layout


def section(text):
    label = QLabel(text.upper())
    label.setObjectName("sectionLabel")
    return label


class Kpi(QFrame):
    """A key number with its caption and a thin gradient line."""

    def __init__(self, label):
        super().__init__()
        self.setObjectName("kpi")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 18, 12)
        layout.setSpacing(2)
        self.value = QLabel("-")
        self.value.setObjectName("kpiValue")
        caption = QLabel(label.upper())
        caption.setObjectName("kpiLabel")
        bar = QFrame()
        bar.setObjectName("kpiBar")
        bar.setFixedWidth(26)
        layout.addWidget(bar)
        layout.addSpacing(6)
        layout.addWidget(self.value)
        layout.addWidget(caption)

    def set(self, value, tip=""):
        self.value.setText(str(value))
        self.setToolTip(tip)


class Welcome(QWidget):
    """First screen: what the program does, in three steps, over a moving connectome."""

    def __init__(self):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        self.network = Constellation()
        grid.addWidget(self.network, 0, 0)
        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(56, 56, 56, 40)
        col.setSpacing(10)
        eyebrow = section("Anterograde tracer connectivity · Allen Mouse Brain Atlas")
        col.addWidget(eyebrow)
        col.addSpacing(6)
        title = QLabel("Map the projections")
        title.setObjectName("heroTitle")
        accent = QLabel("between brain regions.")
        accent.setObjectName("heroAccent")
        col.addWidget(title)
        col.addWidget(accent)
        col.addStretch(1)
        tiles = QHBoxLayout()
        tiles.setSpacing(14)
        for number, head, body in (
                ("01", "Choose regions", "Search the atlas tree and double-click a region to "
                                         "add it. Targets are the same regions unless you "
                                         "switch off Targets = sources."),
                ("02", "Set the analysis", "Injection QC threshold, experiment types and the "
                                           "optional ipsilateral/contralateral analysis."),
                ("03", "Run", "Tables, a summary and figures are saved in the output folder. "
                              "Open run reopens an earlier analysis.")):
            tile = QFrame()
            tile.setObjectName("stepTile")
            t = QVBoxLayout(tile)
            t.setContentsMargins(18, 16, 18, 18)
            t.setSpacing(6)
            n = QLabel(number)
            n.setObjectName("stepNumber")
            h = QLabel(head)
            h.setObjectName("stepHead")
            b = QLabel(body)
            b.setObjectName("stepText")
            b.setWordWrap(True)
            t.addWidget(n)
            t.addWidget(h)
            t.addWidget(b)
            t.addStretch()
            tiles.addWidget(tile, 1)
        col.addLayout(tiles)
        col.addSpacing(12)
        notice = QFrame()
        notice.setObjectName("notice")
        nl = QHBoxLayout(notice)
        nl.setContentsMargins(16, 12, 16, 12)
        note = QLabel("<b>First run with new regions:</b> their experiments are downloaded from "
                      "the Allen Institute (about 4 s per experiment, so several minutes for a "
                      "large region; internet needed). They are kept in the local cache, so "
                      "later runs with the same regions start in seconds. The Run card shows "
                      "how many experiments still have to be downloaded.")
        note.setWordWrap(True)
        nl.addWidget(note)
        col.addWidget(notice)
        grid.addWidget(content, 0, 0)


class MainWindow(QMainWindow):
    def __init__(self, cfg: Config = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} - anatomical connectivity from tracer experiments")
        self.cfg = cfg or Config()
        self.session = None
        self.run_dir = None
        self.tables = None
        self.task = None
        self.figure_sets = {}
        self.figure_files = []
        self.figure_windows = []
        self._pending = None
        self._announce = False
        self.figure_style = cz.default_style()       # what the panel shows
        self.applied_style = cz.default_style()      # what the saved figures were drawn with
        self._preview_task = None
        self._preview_again = False
        self._preview_dir = Path(tempfile.mkdtemp(prefix="tracer_preview_"))
        self._preview_count = 0
        self._facts_cache = {}

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        stage = self._stage()                  # built first: the rail refers to its pages
        root.addWidget(self._rail())
        self.setup_column = self._controls()
        root.addWidget(self.setup_column)
        root.addWidget(stage, 1)
        self.setCentralWidget(central)
        self.toast = Toast(central)
        theme.on_change(self._theme_changed)
        try:                               # "Same as Windows" follows the system setting
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._system_theme_changed)
        except AttributeError:
            pass
        self.resize(1500, 920)
        self._set_busy(True)
        self._start(tasks.Task(tasks.open_session, self.cfg), self._session_ready)

    # ---- layout -----------------------------------------------------------------------

    def _rail(self):
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(80)
        col = QVBoxLayout(rail)
        col.setContentsMargins(8, 14, 8, 14)
        col.setSpacing(6)
        logo = QLabel()
        self._logo = logo
        logo.setPixmap(QIcon(str(theme.logo_path())).pixmap(QSize(42, 42)))
        logo.setAlignment(Qt.AlignHCenter)
        logo.setToolTip(f"{APP_NAME} {__version__}")
        col.addWidget(logo)
        col.addSpacing(14)

        def rail_button(text, name, tip, checkable=True):
            button = QToolButton()
            button.setText(text)
            theme.bind_icon(button, name, "muted", size=22)
            button.setIconSize(QSize(22, 22))
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setCheckable(checkable)
            button.setToolTip(tip)
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedSize(64, 58)
            return button

        self.setup_toggle = rail_button("Setup", "setup", "Show or hide the setup column")
        self.setup_toggle.setChecked(True)
        self.setup_toggle.toggled.connect(
            lambda on: slide(self.setup_column, on, SETUP_WIDTH))
        col.addWidget(self.setup_toggle, 0, Qt.AlignHCenter)
        line = QFrame()
        line.setFixedHeight(1)
        line.setObjectName("railLine")
        col.addWidget(line)
        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        for i, (text, name) in enumerate(zip(PAGES, ("summary", "figures", "tables", "log"))):
            button = rail_button(text, name, f"Show the {text.lower()}")
            self.nav.addButton(button, i)
            col.addWidget(button, 0, Qt.AlignHCenter)
        self.nav.button(0).setChecked(True)
        self.nav.idClicked.connect(self.tabs.setCurrentIndex)
        self.tabs.changed.connect(lambda i: self.nav.button(i).setChecked(True))
        col.addStretch()

        def action(text, slot, key=None):
            act = QAction(text, self)
            act.triggered.connect(slot)
            if key is not None:
                act.setShortcut(key)
            self.addAction(act)            # shortcuts work without a menu bar
            return act

        open_run = rail_button("Open run", "open", "Open the results of an earlier run "
                                                   "(Ctrl+O)", checkable=False)
        open_run.clicked.connect(self._open_run)
        action("Open run", self._open_run, QKeySequence.Open)
        settings = rail_button("Settings", "settings", "Load or save settings", False)
        menu = QMenu(settings)
        menu.addAction(action("Load settings…", self._load_settings))
        menu.addAction(action("Save settings…", self._save_settings, QKeySequence.Save))
        menu.addSeparator()
        menu.addAction(action("Open output folder", self._open_folder))
        menu.addSeparator()
        appearance = menu.addMenu("Appearance")
        self.theme_actions = QActionGroup(self)
        self.theme_actions.setExclusive(True)
        for choice, text in (("system", "Same as Windows"), ("light", "Light"),
                             ("dark", "Dark")):
            act = appearance.addAction(text)
            act.setCheckable(True)
            act.setData(choice)
            act.setChecked(choice == theme.saved_choice())
            self.theme_actions.addAction(act)
        self.theme_actions.triggered.connect(lambda act: self._set_theme(act.data()))
        action("Switch light/dark", self._toggle_theme, QKeySequence("Ctrl+Shift+L"))
        settings.setMenu(menu)
        settings.setPopupMode(QToolButton.InstantPopup)
        help_button = rail_button("Help", "help", "Methods and usage", False)
        help_button.clicked.connect(lambda: AboutDialog(self).exec())
        action("Quit", self.close, QKeySequence.Quit)
        action("Run analysis", self._run, QKeySequence("Ctrl+R"))
        for button in (open_run, settings, help_button):
            col.addWidget(button, 0, Qt.AlignHCenter)
        return rail

    def _controls(self):
        column = QFrame()
        column.setObjectName("setup")
        column.setFixedWidth(SETUP_WIDTH)
        outer = QVBoxLayout(column)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        head = QVBoxLayout()
        head.setContentsMargins(20, 20, 20, 8)
        head.setSpacing(2)
        title = QLabel("New analysis")
        title.setObjectName("setupTitle")
        subtitle = QLabel("Choose regions, set the analysis, run.")
        subtitle.setObjectName("setupSubtitle")
        head.addWidget(title)
        head.addWidget(subtitle)
        outer.addLayout(head)

        panel = QWidget()
        panel.setObjectName("setupInner")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 8, 10, 8)
        layout.setSpacing(12)

        # 1. regions
        regions_card, r = card("Regions", 1, "double-click to add")
        self.browser = RegionBrowser()
        self.browser.chosen.connect(self._add_region)
        r.addWidget(self.browser, 1)
        r.addWidget(section("Sources (injected)"))
        self.sources = RegionList("Sources")
        self.sources.changed.connect(self._validate_regions)
        r.addWidget(self.sources)
        self.same_targets = QCheckBox("Targets = sources")
        self.same_targets.setChecked(True)
        self.same_targets.setToolTip("Switch off to choose different target regions")
        self.same_targets.toggled.connect(self._targets_toggled)
        r.addWidget(self.same_targets)
        self.targets_label = section("Targets")
        r.addWidget(self.targets_label)
        self.targets = RegionList("Targets")
        self.targets.changed.connect(self._validate_regions)
        r.addWidget(self.targets)
        self.targets.setVisible(False)
        self.targets_label.setVisible(False)
        layout.addWidget(regions_card, 1)

        # 2. analysis
        analysis_card, a = card("Analysis", 2)
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.threshold = QDoubleSpinBox()
        self.threshold.setRange(0.50, 1.00)
        self.threshold.setSingleStep(0.01)
        self.threshold.setDecimals(2)
        self.threshold.setValue(self.cfg.qc_threshold)
        self.threshold.setToolTip("Minimum fraction of each injection inside one source region "
                                  "(default 0.95). Regions that no experiment reaches can get "
                                  "their own threshold after loading.")
        form.addRow("Injection QC threshold", self.threshold)
        self.run_name = QLineEdit()
        self.run_name.setPlaceholderText("default: region names")
        self.run_name.setToolTip("Name of the results folder inside the output folder")
        form.addRow("Run name", self.run_name)
        a.addLayout(form)
        a.addSpacing(4)
        a.addWidget(section("Experiments"))
        self.target_defined = QCheckBox("Include target-defined experiments")
        self.target_defined.setToolTip(
            "Target-defined experiments (Ai75 mice, retrograde CAV2-Cre injected in a target)\n"
            "label only the source neurons that project to that target, so they do not\n"
            "represent the whole output of the source region. Excluded by default.")
        self.target_defined.toggled.connect(self._experiment_types_changed)
        a.addWidget(self.target_defined)
        self.sypegfp = QCheckBox("Include SypEGFP experiments")
        self.sypegfp.setToolTip(
            "SypEGFP experiments label synaptic terminals instead of whole axons, so their\n"
            "values measure something slightly different. Excluded by default.")
        self.sypegfp.toggled.connect(self._experiment_types_changed)
        a.addWidget(self.sypegfp)
        a.addSpacing(4)
        a.addWidget(section("Extra analysis"))
        self.ipsi_contra = QCheckBox("Ipsilateral / contralateral analysis")
        self.ipsi_contra.setToolTip(
            "Also measure each projection in the injected and in the other hemisphere\n"
            "(contra/ipsi ratio, laterality index, Fig12 and Fig13). The injected hemisphere\n"
            "is the one holding most of the injection.")
        a.addWidget(self.ipsi_contra)

        self.advanced = flat_button("Advanced settings", checkable=True,
                                    icon_name="sliders")
        self.advanced.setStyleSheet("text-align: left;")
        a.addWidget(self.advanced)
        self.advanced_box = QWidget()
        adv = QFormLayout(self.advanced_box)
        adv.setContentsMargins(0, 0, 0, 0)
        adv.setHorizontalSpacing(14)
        adv.setVerticalSpacing(10)
        self.low_n = QSpinBox()
        self.low_n.setRange(1, 100)
        self.low_n.setValue(self.cfg.low_n)
        self.low_n.setToolTip("Connections with fewer valid experiments are flagged as "
                              "exploratory (tables, Summary). Does not change any value.")
        adv.addRow("Low-n flag below", self.low_n)
        self.spill = QDoubleSpinBox()
        self.spill.setRange(0.0, 0.5)
        self.spill.setDecimals(3)
        self.spill.setSingleStep(0.005)
        self.spill.setValue(self.cfg.max_target_spill)
        self.spill.setToolTip("Changes the QC rule. A connection keeps an experiment only if "
                              "its injection fraction in the target is at most this value.\n"
                              "0 (default) = no injection at all in the target.")
        adv.addRow("Max injection in target", self.spill)
        out_row = QHBoxLayout()
        self.output_dir = QLineEdit(str(self.cfg.output_dir))
        browse = QPushButton()
        theme.bind_icon(browse, "folder")
        browse.setFixedWidth(38)
        browse.setToolTip("Choose the output folder")
        browse.clicked.connect(self._choose_output_dir)
        out_row.addWidget(self.output_dir, 1)
        out_row.addWidget(browse)
        adv.addRow("Output folder", out_row)
        a.addWidget(self.advanced_box)
        self.advanced.toggled.connect(self._advanced_toggled)
        self._advanced_toggled(False)
        layout.addWidget(analysis_card)

        scroll = QScrollArea()
        scroll.setObjectName("setupScroll")
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setObjectName("setupInner")
        outer.addWidget(scroll, 1)

        # 3. run (always visible)
        run_card, rc = card("Run", 3)
        self.region_status = QLabel("Add at least one source region.")
        self.region_status.setWordWrap(True)
        self.region_status.setTextFormat(Qt.RichText)
        self._region_error = ""
        rc.addWidget(self.region_status)
        progress_row = QHBoxLayout()
        progress_row.setSpacing(10)
        self.spinner = Spinner()
        progress_row.addWidget(self.spinner)
        self.status = QLabel("Loading the atlas structure ontology…")
        self.status.setObjectName("statusText")
        self.status.setWordWrap(True)
        progress_row.addWidget(self.status, 1)
        self.percent = QLabel("")
        self.percent.setObjectName("percent")
        progress_row.addWidget(self.percent)
        rc.addLayout(progress_row)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        rc.addWidget(self.progress_bar)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.run_button = QPushButton("Run analysis")
        self.run_button.setObjectName("primary")
        theme.bind_icon(self.run_button, "play", "accent_text", "accent_text")
        self.run_button.setIconSize(QSize(16, 16))
        self.run_button.setCursor(Qt.PointingHandCursor)
        self.run_button.setToolTip("Load the experiments (downloading new ones once), run "
                                   "injection QC, strength and rank, save tables and figures "
                                   "(Ctrl+R)")
        self.run_button.clicked.connect(self._run)
        glow(self.run_button, blur=34, alpha=90, dy=8)
        theme.on_change(lambda: glow(self.run_button, blur=34, alpha=90, dy=8))
        buttons.addWidget(self.run_button, 1)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setObjectName("danger")
        self.cancel_button.clicked.connect(self._cancel)
        buttons.addWidget(self.cancel_button)
        rc.addLayout(buttons)
        run_wrap = QVBoxLayout()
        run_wrap.setContentsMargins(14, 6, 10, 14)
        run_wrap.addWidget(run_card)
        outer.addLayout(run_wrap)
        return column

    def _figure_options(self):
        panel, box = card("Figure options")
        panel.setFixedWidth(OPTIONS_WIDTH)
        form = QFormLayout()
        form.setVerticalSpacing(10)
        scale_row = QHBoxLayout()
        self.log_scale = QRadioButton("log")
        self.linear_scale = QRadioButton("linear")
        self.log_scale.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.log_scale)
        group.addButton(self.linear_scale)
        scale_row.addWidget(self.log_scale)
        scale_row.addWidget(self.linear_scale)
        scale_row.addStretch()
        form.addRow("Strength scale", scale_row)
        self.top_n = QSpinBox()
        self.top_n.setRange(5, 100)
        self.top_n.setValue(25)
        self.top_n.setToolTip("Fig7: number of strongest brain-wide targets per source")
        form.addRow("Target profile: top", self.top_n)
        self.top_connections = QSpinBox()
        self.top_connections.setRange(5, 500)
        self.top_connections.setValue(30)
        self.top_connections.setToolTip("Fig11: number of connections listed")
        form.addRow("Strongest connections", self.top_connections)
        box.addLayout(form)
        box.addWidget(section("Network (Fig6)"))
        net = QFormLayout()
        net.setVerticalSpacing(10)
        self.layout_choice = QComboBox()
        self.layout_choice.addItems(["spring", "circular"])
        self.layout_choice.setToolTip("Fig6 layout (positions are not anatomical)")
        net.addRow("Layout", self.layout_choice)
        self.min_n = QSpinBox()
        self.min_n.setRange(1, 50)
        self.min_n.setValue(1)
        self.min_n.setToolTip("Fig6: draw only connections with at least this many experiments")
        net.addRow("Minimum n", self.min_n)
        self.network_top = QSpinBox()
        self.network_top.setRange(0, 500)
        self.network_top.setSpecialValueText("all")
        self.network_top.setToolTip("Fig6: draw only the N strongest connections")
        net.addRow("Strongest only", self.network_top)
        box.addLayout(net)
        box.addWidget(section("Content"))
        self.include_self = QCheckBox("Include self connections")
        self.include_self.setToolTip("Also plot source = target in Fig2 and Fig5")
        box.addWidget(self.include_self)
        self.per_region = QCheckBox("One set per source region")
        self.per_region.setToolTip("All figures except the matrices (4, 10), saved in "
                                   "figures/by_region/<region>/; choose with 'Figures for'.")
        box.addWidget(self.per_region)
        self.split_lines = QCheckBox("Cre lines and wild type apart")
        self.split_lines.setToolTip(
            "Draw Cre-line experiments as filled and wild-type experiments as open circles.\n"
            "By default they are drawn together. The analysis always uses both together.")
        box.addWidget(self.split_lines)
        box.addStretch()
        self.update_figures_button = QPushButton("Redraw figures")
        self.update_figures_button.setObjectName("secondary")
        theme.bind_icon(self.update_figures_button, "redraw", "accent")
        self.update_figures_button.setToolTip("Draw the figures again with these options "
                                              "(no data reloaded)")
        self.update_figures_button.clicked.connect(self._make_figures)
        box.addWidget(self.update_figures_button)
        return panel

    def _run_header(self):
        header = QWidget()
        col = QVBoxLayout(header)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        top = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        eyebrow = section("Run")
        self.run_title = QLabel("")
        self.run_title.setObjectName("runTitle")
        self.run_meta = QLabel("")
        self.run_meta.setObjectName("runMeta")
        titles.addWidget(eyebrow)
        titles.addWidget(self.run_title)
        titles.addWidget(self.run_meta)
        top.addLayout(titles, 1)
        folder = QPushButton("Open folder")
        theme.bind_icon(folder, "folder")
        folder.setToolTip("Open the run folder")
        folder.clicked.connect(self._open_folder)
        top.addWidget(folder, 0, Qt.AlignBottom)
        col.addLayout(top)
        col.addSpacing(10)
        kpis = QHBoxLayout()
        kpis.setSpacing(12)
        self.stat_sources = Kpi("Source regions")
        self.stat_targets = Kpi("Target regions")
        self.stat_experiments = Kpi("Experiments accepted")
        self.stat_connections = Kpi("Connections")
        self.stat_qc = Kpi("Injection QC")
        for chip in (self.stat_sources, self.stat_targets, self.stat_experiments,
                     self.stat_connections, self.stat_qc):
            kpis.addWidget(chip, 1)
        col.addLayout(kpis)
        header.setVisible(False)
        return header

    def _stage(self):
        stage = QWidget()
        stage.setObjectName("stage")
        outer = QVBoxLayout(stage)
        outer.setContentsMargins(26, 22, 26, 22)
        outer.setSpacing(16)
        self.stats_row = self._run_header()
        outer.addWidget(self.stats_row)
        self.tabs = Stage()
        outer.addWidget(self.tabs, 1)

        self.summary_pages = QStackedWidget()
        self.welcome = Welcome()
        self.summary_pages.addWidget(self.welcome)
        self.summary_view = QTextBrowser()
        self.summary_view.setOpenExternalLinks(False)
        self.summary_pages.addWidget(self.summary_view)
        self.tabs.addTab(self.summary_pages, "Summary")

        figure_tab = QFrame()
        figure_tab.setProperty("card", True)
        fl = QHBoxLayout(figure_tab)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)
        side = QWidget()
        side.setFixedWidth(212)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 14, 0, 0)
        sl.setSpacing(8)
        sl.addWidget(section("Figures for"))
        self.set_choice = QComboBox()
        self.set_choice.currentTextChanged.connect(self._show_set)
        sl.addWidget(self.set_choice)
        self.figure_choice = FigureList()
        self.figure_choice.currentIndexChanged.connect(self._show_figure)
        sl.addWidget(self.figure_choice, 1)
        fl.addWidget(side)

        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(16, 12, 16, 16)
        ml.setSpacing(10)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(4)
        self.figure_title = QLabel("No figures yet")
        self.figure_title.setObjectName("cardTitle")
        toolbar.addWidget(self.figure_title)
        toolbar.addStretch()
        self.figure_view = ImageView()
        toolbar.addWidget(ZoomBar(self.figure_view))
        toolbar.addSpacing(8)
        window_button = flat_button("New window", "Open this figure in its own window",
                                    "window")
        window_button.clicked.connect(self._open_figure_window)
        folder_button = flat_button("Files", "Open the folder with the figure files "
                                             "(PNG, SVG, PDF)", "folder")
        folder_button.clicked.connect(self._open_figure_folder)
        self.options_toggle = flat_button("Options", "Figure options", "sliders",
                                          checkable=True)
        self.customize_toggle = flat_button("Customize", "Colours, fonts, axes and size of "
                                                         "the figures", "palette",
                                            checkable=True)
        for b in (window_button, folder_button, self.options_toggle, self.customize_toggle):
            toolbar.addWidget(b)
        ml.addLayout(toolbar)
        view_row = QHBoxLayout()
        view_row.setSpacing(14)
        view_row.addWidget(self.figure_view, 1)
        self.options_panel = self._figure_options()
        self.options_panel.setVisible(False)
        self.options_toggle.toggled.connect(lambda on: self._drawer(self.options_panel, on))
        view_row.addWidget(self.options_panel)
        self.customize_panel = CustomizePanel()
        self.customize_panel.setVisible(False)
        self.customize_panel.changed.connect(self._style_edited)
        self.customize_panel.apply_requested.connect(self._apply_style)
        self.customize_panel.save_requested.connect(self._save_style)
        self.customize_panel.load_requested.connect(self._load_style)
        self.customize_toggle.toggled.connect(self._customize_toggled)
        view_row.addWidget(self.customize_panel)
        ml.addLayout(view_row, 1)
        fl.addWidget(main, 1)
        self.tabs.addTab(figure_tab, "Figures")

        table_tab = QFrame()
        table_tab.setProperty("card", True)
        tl = QVBoxLayout(table_tab)
        tl.setContentsMargins(16, 14, 16, 14)
        tl.setSpacing(10)
        table_row = QHBoxLayout()
        self.table_choice = QComboBox()
        self.table_choice.currentIndexChanged.connect(lambda _: self._show_table())
        table_row.addWidget(self.table_choice, 1)
        csv_button = QPushButton("Open CSV")
        theme.bind_icon(csv_button, "download")
        csv_button.setToolTip("Open this table in the default program (e.g. Excel)")
        csv_button.clicked.connect(self._open_csv)
        table_row.addWidget(csv_button)
        tl.addLayout(table_row)
        self.table_view = QTableView()
        self.table_view.setSortingEnabled(True)
        self.table_view.setAlternatingRowColors(True)
        self.table_view.setShowGrid(False)
        self.table_view.verticalHeader().setVisible(False)
        self.table_view.verticalHeader().setDefaultSectionSize(30)
        tl.addWidget(self.table_view, 1)
        hint = QLabel("Click a column header to sort. Amber rows: fewer valid experiments "
                      "than the low-n flag (exploratory).")
        hint.setObjectName("hint")
        tl.addWidget(hint)
        self.tabs.addTab(table_tab, "Tables")

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("log")
        self.log_view.setReadOnly(True)
        self.tabs.addTab(self.log_view, "Log")
        return stage

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.toast.isVisible():
            self.toast._place()

    def log(self, text):
        self.log_view.appendPlainText(text)

    def _set_busy(self, busy):
        for w in (self.run_button, self.update_figures_button):
            w.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
        self.cancel_button.setVisible(busy)
        self.progress_bar.setVisible(busy)
        self.percent.setVisible(busy)
        self.run_button.setText("Working…" if busy else "Run analysis")
        if busy:
            self.spinner.start()
        else:
            self.spinner.stop()
            self.percent.setText("")
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.setFormat("")

    def _start(self, task, on_done):
        self.task = task
        task.message.connect(self.log)
        task.progress.connect(self._progress)
        task.done.connect(on_done)
        task.failed.connect(self._failed)
        task.cancelled.connect(self._cancelled)
        task.finished.connect(lambda t=task: self._task_finished(t))
        self._set_busy(True)
        task.start()

    def _task_finished(self, task):
        if task is self.task:
            self._set_busy(False)

    def _busy(self):
        return self.task is not None and self.task.isRunning()

    def _cancel(self):
        if self._busy():
            self.task.requestInterruption()
            self.status.setText("Cancelling after the current step…")

    def _progress(self, done, total, downloaded, to_download):
        self.progress_bar.setRange(0, max(total, 1))
        self.progress_bar.setValue(done)
        self.percent.setText(f"{100 * done / max(total, 1):.0f}%")
        if to_download == tasks.FIGURES:
            self.progress_bar.setFormat("%v of %m figures")
            self.status.setText(f"Drawing figures: {min(done + 1, total)} of {total}"
                                if done < total else "Figures drawn")
            return
        self.progress_bar.setFormat("%v of %m experiments")
        if to_download and downloaded < to_download:
            seconds = self.session.atlas.seconds_per_download if self.session else 4
            left = (to_download - downloaded) * seconds / 60
            self.status.setText(f"Downloading new experiments: {downloaded} of {to_download} "
                                f"(about {left:.0f} min left)")
        else:
            self.status.setText("Loading experiments from the local cache")

    def _cancelled(self, text):
        self.log("CANCELLED: " + text)
        self.status.setText("Cancelled. Downloaded experiments are kept in the cache.")

    def _failed(self, text):
        self.log("ERROR: " + text)
        self.status.setText("Error; see the Log tab.")
        QMessageBox.critical(self, "Error", text[:2000])

    def _current_config(self):
        return Config(qc_threshold=round(self.threshold.value(), 2),
                      low_n=self.low_n.value(), max_target_spill=round(self.spill.value(), 3),
                      include_target_defined=self.target_defined.isChecked(),
                      include_sypegfp=self.sypegfp.isChecked(),
                      ipsi_contra=self.ipsi_contra.isChecked(),
                      cache_dir=self.cfg.cache_dir,
                      output_dir=self._current_output_dir()).validate()

    def _session_ready(self, result):
        self.session, catalogue = result
        self.browser.populate(catalogue)
        self.log(f"{len(catalogue)} selectable regions; {len(self.session.catalogue)} "
                 f"experiments in the atlas catalogue. Ready.")
        self.status.setText("Ready. Choose source regions and press Run analysis.")

    def _experiment_types_changed(self):
        # the experiment counts in the region tree follow these choices
        if self.session is not None:
            excluded = Config(include_target_defined=self.target_defined.isChecked(),
                              include_sypegfp=self.sypegfp.isChecked()).excluded_types()
            self.browser.populate(self.session.region_catalogue(excluded))
            self._validate_regions()

    def _add_region(self, spec, to_targets):
        if to_targets:
            self.same_targets.setChecked(False)
            self.targets.add(spec)
        else:
            self.sources.add(spec)

    def _targets_toggled(self, same):
        self.targets.setVisible(not same)
        self.targets_label.setVisible(not same)
        if not same and not self.targets.specs():
            self.targets.set_specs(self.sources.specs())
        self._validate_regions()

    def _region_specs(self):
        sources = self.sources.specs()
        targets = None if self.same_targets.isChecked() else self.targets.specs()
        return sources, targets

    def _validate_regions(self):
        if self.session is None:
            return False
        sources, targets = self._region_specs()
        if not sources:
            self.region_status.setText("Add at least one source region.")
            return False
        if targets is not None and not targets:
            self._region_message("Add target regions or tick 'Targets = sources'.", False)
            return False
        try:
            src, tgt = regions.resolve(sources, targets, self.session.ontology)
        except ValueError as error:
            self._region_message(str(error), False)
            return False
        self._region_message(f"{len(src)} sources × {len(tgt)} targets = "
                             f"{len(src) * len(tgt)} connections", True, self._download_note(src))
        return True

    def _download_note(self, sources):
        """How many experiments of these sources still have to be downloaded."""
        excluded = Config(include_target_defined=self.target_defined.isChecked(),
                          include_sypegfp=self.sypegfp.isChecked()).excluded_types()
        session = self.session
        ids = pipeline.select_experiments(session.catalogue, session.ontology, sources,
                                          excluded)["experiment_id"]
        missing = len(session.atlas.missing_from_cache(ids))
        if not missing:
            return f"{len(ids)} experiments, all already downloaded.", False
        return (f"{len(ids)} experiments, {missing} not yet downloaded: the first run "
                f"downloads them from the Allen Institute ({self._duration(missing)}, internet "
                "needed). Later runs use the local copy."), True

    def _duration(self, n_experiments):
        minutes = n_experiments * self.session.atlas.seconds_per_download / 60
        return "less than a minute" if minutes < 1 else f"about {minutes:.0f} min"

    def _region_message(self, text, ok, note=None):
        self._region_error = "" if ok else text
        c = theme.COLORS
        html = (f'<span style="color:{c["success"] if ok else c["danger"]}; font-weight:600">'
                f'{"✓" if ok else "✗"} {text}</span>')
        if note:
            note_text, download = note
            if download:
                html += (f'<table width="100%" cellpadding="6" style="margin-top:6px">'
                         f'<tr><td style="background:{c["warning_soft"]}; '
                         f'color:{c["warning"]}">{note_text}</td></tr></table>')
            else:
                html += f'<br><span style="color:{c["text2"]}">{note_text}</span>'
        self.region_status.setText(html)

    def _advanced_toggled(self, on):
        self.advanced_box.setVisible(on)
        self.advanced.setText("Hide advanced settings" if on else "Advanced settings")

    def _choose_output_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "Output folder", self.output_dir.text())
        if folder:
            self.output_dir.setText(folder)

    def _spec_from_form(self):
        sources, targets = self._region_specs()
        return RunSpec(sources=sources, targets=targets, name=self.run_name.text().strip(),
                       qc_threshold=round(self.threshold.value(), 2),
                       max_target_spill=round(self.spill.value(), 3), low_n=self.low_n.value(),
                       include_target_defined=self.target_defined.isChecked(),
                       include_sypegfp=self.sypegfp.isChecked(),
                       ipsi_contra=self.ipsi_contra.isChecked())

    def _apply_spec(self, spec: RunSpec):
        self.sources.set_specs(spec.sources)
        same = not spec.targets
        self.same_targets.setChecked(same)
        self.targets.set_specs(spec.targets or [])
        self.run_name.setText(spec.name or "")
        self.threshold.setValue(float(spec.qc_threshold))
        self.low_n.setValue(int(spec.low_n))
        self.spill.setValue(float(spec.max_target_spill))
        self.target_defined.setChecked(bool(spec.include_target_defined))
        self.sypegfp.setChecked(bool(spec.include_sypegfp))
        self.ipsi_contra.setChecked(bool(spec.ipsi_contra))
        if spec.max_target_spill or spec.low_n != Config().low_n:
            self.advanced.setChecked(True)
        self._spec_region_thresholds = dict(spec.region_thresholds or {})
        self._validate_regions()

    def _save_settings(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save settings",
                                              str(self.cfg.output_dir / "settings.json"),
                                              "Settings (*.json)")
        if path:
            pipeline.save_spec(self._spec_from_form(), path)
            self.log(f"Settings saved in {path}")

    def _load_settings(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load settings", str(self.cfg.output_dir),
                                              "Settings or run_parameters (*.json)")
        if not path:
            return
        try:
            self._apply_spec(pipeline.load_spec(path))
        except (ValueError, KeyError, OSError) as error:
            QMessageBox.warning(self, "Load settings", f"Cannot read {path}:\n{error}")
            return
        self.log(f"Settings loaded from {path}")

    def _run(self):
        if self.session is None or self._busy():
            return
        if not self.sources.specs():
            QMessageBox.warning(self, "Run", "Add at least one source region.")
            return
        if not self._validate_regions():
            QMessageBox.warning(self, "Regions", self._region_error)
            return
        sources, targets = self._region_specs()
        spec = self._spec_from_form()
        try:
            name = check_run_name(spec.name or spec.default_name())
            cfg = self._current_config()
            session = self.session
            plan = pipeline.plan(session, sources, targets, cfg)
        except (ValueError, pipeline.LoadError) as error:
            QMessageBox.warning(self, "Run", str(error))
            return
        if plan["n_experiments"] == 0:
            QMessageBox.warning(self, "Run", "No experiment has its primary injection in the "
                                             "source regions.")
            return
        if (cfg.output_dir / name).exists():
            answer = QMessageBox.question(
                self, "Run name", f"A run named '{name}' already exists in\n{cfg.output_dir}."
                "\n\nReplace its tables and figures?")
            if answer != QMessageBox.Yes:
                return
        per_region = ", ".join(f"{k}: {v}" for k, v in plan["per_region"].items())
        if not plan["anatomy_ready"]:
            self.log("The atlas annotation will be downloaded once for the coronal figures.")
        if plan["n_to_download"]:
            answer = QMessageBox.question(
                self, "First-time download",
                f"{plan['n_experiments']} experiments have their primary injection in the "
                f"source regions ({per_region}).\n\n"
                f"{plan['n_to_download']} of them have not been downloaded yet. They will be "
                "downloaded now from the Allen Institute: "
                f"{self._duration(plan['n_to_download'])} (internet needed).\n\n"
                "This happens only the first time: the data are kept in the local cache "
                "and later runs with these regions start in "
                "seconds. You can cancel at any time; experiments already downloaded are "
                "kept.\n\nContinue?")
            if answer != QMessageBox.Yes:
                return
        self.log(f"\n=== Run '{name}' (QC threshold {cfg.qc_threshold})")
        if plan["excluded"]:
            self.log(f"Excluded: {pipeline.describe_excluded(plan['excluded'])} experiments")
        self.log(f"Experiments: {plan['n_experiments']} ({per_region}); "
                 f"to download: {plan['n_to_download']}")
        self.progress_bar.setRange(0, plan["n_experiments"])
        self.progress_bar.setValue(0)
        self.tabs.setCurrentWidget(self.log_view)
        self._pending = {"cfg": cfg, "name": name,
                         "thresholds": dict(getattr(self, "_spec_region_thresholds", {}))}
        self._start(tasks.Task(tasks.load_data, session, sources, targets, cfg), self._loaded)

    def _loaded(self, loaded):
        # ask for a region-specific threshold where no experiment passes the default
        cfg = self._pending["cfg"]
        source_names = {r.name for r in loaded["sources"]}
        thresholds = {k: v for k, v in self._pending["thresholds"].items() if k in source_names}
        preview = pipeline.threshold_preview(loaded, cfg, thresholds)
        for _, row in preview[(preview["n_accepted"] == 0)
                              & (preview["n_experiments"] > 0)].iterrows():
            if row["region"] in thresholds:
                continue
            dialog = ThresholdDialog(self, row)
            if dialog.exec() == QDialog.Accepted:
                thresholds[row["region"]] = round(dialog.value.value(), 2)
                self.log(f"{row['region']}: QC threshold set to "
                         f"{thresholds[row['region']]} (median fraction "
                         f"{row['median_fraction']:.2f}, max {row['max_fraction']:.3f})")
            else:
                self.log(f"{row['region']}: no experiment reaches {cfg.qc_threshold}; "
                         "threshold kept, no data for this region")
        self.progress_bar.setRange(0, 0)
        self.percent.setText("")
        self.status.setText("Running injection QC, strength, rank and atlas sections…")
        self._start(tasks.Task(tasks.analyse_and_save, loaded, cfg, thresholds,
                               self._pending["name"]), self._run_finished)

    def _run_finished(self, out_dir):
        self._show_run(out_dir)
        self._make_figures()

    def _show_run(self, run_dir, figure_sets=None):
        self._facts_cache = {}
        self.run_dir = Path(run_dir)
        self.tables = figures.load_run(self.run_dir)
        self.status.setText(f"Results in {self.run_dir}")
        self.setWindowTitle(f"{APP_NAME} - {self.run_dir.name}")
        self._update_stats()
        self.summary_view.setHtml(report.summary_html(self.tables, self.run_dir,
                                                      dark=theme.is_dark()))
        self.summary_pages.setCurrentWidget(self.summary_view)
        self.table_choice.blockSignals(True)
        self.table_choice.clear()
        for key, label in TABLE_NAMES.items():
            if key in self.tables:
                self.table_choice.addItem(f"{label}   ({key}.csv)", key)
        self.table_choice.blockSignals(False)
        self.table_choice.setCurrentIndex(0)
        self._show_table()
        try:
            style = cz.run_style(self.run_dir / "figures")
        except (OSError, ValueError) as error:
            self.log(f"Figure style of this run could not be read: {error}")
            style = cz.default_style()
        if figure_sets is not None or not cz.is_default(style):
            self.figure_style, self.applied_style = style, cz.copy_style(style)
            self.customize_panel.set_style(style)
            self._update_dirty()
        self._set_figure_sets(figure_sets or {})
        self.tabs.setCurrentWidget(self.summary_view)

    def _update_stats(self):
        meta, tables = self.tables["metadata"], self.tables
        sources, targets = list(meta.get("sources", [])), list(meta.get("targets", []))
        self.run_title.setText(self.run_dir.name)
        self.run_title.setToolTip(str(self.run_dir))
        shown = ", ".join(sources[:6]) + (" …" if len(sources) > 6 else "")
        self.run_meta.setText(f"Sources {shown}   ·   {self.run_dir.parent}")
        self.stat_sources.set(len(sources), ", ".join(sources))
        self.stat_targets.set(len(targets), ", ".join(targets))
        qc = tables.get("experiment_qc")
        if qc is not None and "accepted" in qc:
            accepted = qc["accepted"].astype(str).str.lower().eq("true")
            self.stat_experiments.set(f"{int(accepted.sum())} / {len(qc)}",
                                      "Experiments that passed injection QC / considered")
        self.stat_connections.set(len(sources) * len(targets))
        thresholds = meta.get("qc_thresholds") or {}
        values = sorted(set(thresholds.values())) if isinstance(thresholds, dict) else []
        default = meta.get("spec", {}).get("qc_threshold", values[0] if values else "-")
        self.stat_qc.set(default if len(values) <= 1 else f"{default}*",
                         "" if len(values) <= 1 else "Region-specific thresholds: " +
                         ", ".join(f"{k} {v}" for k, v in thresholds.items()))
        self.stats_row.setVisible(True)

    def _open_run(self):
        if self._busy():
            return
        folder = QFileDialog.getExistingDirectory(self, "Open run folder",
                                                  str(self._current_output_dir()))
        if not folder:
            return
        try:
            self._show_run(folder, figures.existing_figures(folder))
        except FileNotFoundError as error:
            QMessageBox.warning(self, "Open run", str(error))
            return
        meta = self.tables["metadata"]
        try:
            spec = pipeline.spec_from_metadata(meta, self.session.ontology)
            spec.name = Path(folder).name
            self._apply_spec(spec)
        except (KeyError, ValueError) as error:
            self.log(f"Settings of this run could not be restored: {error}")
        self.log(f"Opened run {folder}")
        if not self.figure_sets:
            self.status.setText(f"Results in {folder} (no figures yet: press Redraw figures)")

    def _current_output_dir(self):
        return Path(self.output_dir.text().strip() or self.cfg.output_dir)

    def _options(self):
        return {"scale": "log" if self.log_scale.isChecked() else "linear",
                "self": self.include_self.isChecked(),
                "top": self.top_n.value(), "min_n": self.min_n.value(),
                "layout": self.layout_choice.currentText(),
                "network_top": self.network_top.value(),
                "top_connections": self.top_connections.value(),
                "split_lines": self.split_lines.isChecked(),
                "style": cz.copy_style(self.figure_style)}

    def _make_figures(self):
        if self.tables is None:
            QMessageBox.information(self, "Figures", "Run an analysis or open a run first.")
            return
        if self._busy():
            return
        if self._preview_task is not None:      # figures share the style state: one at a time
            self._preview_again = False
            self._preview_task.wait()
        options = self._options()
        self._drawn_style = options["style"]
        self._start(tasks.Task(tasks.draw_figures, self.tables, options,
                               self.run_dir / "figures", self.per_region.isChecked()),
                    self._figures_ready)

    def _figures_ready(self, sets):
        self.applied_style = cz.copy_style(self._drawn_style)
        self._update_dirty()
        self._set_figure_sets(sets)
        self.status.setText(f"Done. Results and figures saved in {self.run_dir}")
        self.tabs.setCurrentIndex(1)
        n = sum(len(files) for files in sets.values())
        self.toast.show_message("Analysis complete",
                                f"{n} figures and the tables are in {self.run_dir.name}.")

    def _set_figure_sets(self, sets):
        self.figure_sets = sets
        current = self.set_choice.currentText()
        self.set_choice.blockSignals(True)
        self.set_choice.clear()
        self.set_choice.addItems(list(sets))
        self.set_choice.blockSignals(False)
        if sets:
            self.set_choice.setCurrentText(current if current in sets else figures.ALL_REGIONS)
            self._show_set(self.set_choice.currentText())
        else:
            self.figure_choice.clear()
            self.figure_files = []
            self.figure_view.load(None)
            self.figure_title.setText("No figures yet")

    def _show_set(self, name):
        files = self.figure_sets.get(name)
        if files is None:
            return
        previous = self.figure_choice.currentText()
        self.figure_files = files
        labels = [label for label, _ in files]
        self.figure_choice.blockSignals(True)
        self.figure_choice.set_figures(files)
        self.figure_choice.blockSignals(False)
        self.figure_choice.setCurrentIndex(labels.index(previous) if previous in labels else 0)
        self._show_figure(self.figure_choice.currentIndex())

    def _show_figure(self, index):
        if not self.figure_files or index < 0:
            return
        label, path = self.figure_files[index]
        self._show_figure_title(index)
        self.figure_view.load(path)
        self.customize_panel.set_figure(label.split()[0], label.split("  ", 1)[0])
        self.customize_panel.set_warnings([])
        self._schedule_preview()

    # ---- appearance --------------------------------------------------------------------

    def _set_theme(self, choice):
        theme.switch(QApplication.instance(), choice)
        for act in self.theme_actions.actions():
            act.setChecked(act.data() == choice)

    def _toggle_theme(self):
        self._set_theme("light" if theme.is_dark() else "dark")

    def _system_theme_changed(self, *_):
        if theme.saved_choice() == "system":
            theme.switch(QApplication.instance(), "system", save=False)

    def _theme_changed(self):
        self._logo.setPixmap(QIcon(str(theme.logo_path())).pixmap(QSize(42, 42)))
        if self.tables is not None and self.run_dir is not None:
            self.summary_view.setHtml(report.summary_html(self.tables, self.run_dir,
                                                          dark=theme.is_dark()))
        self.table_view.viewport().update()
        self.customize_panel.refresh_theme()
        if self.session is not None:
            self._validate_regions()          # the Run card message carries colours

    # ---- figure customization ---------------------------------------------------------

    def _drawer(self, panel, on):
        """Options and Customize share the space next to the figure: one at a time."""
        other, toggle = ((self.customize_panel, self.customize_toggle)
                         if panel is self.options_panel else
                         (self.options_panel, self.options_toggle))
        if on and toggle.isChecked():
            toggle.blockSignals(True)
            toggle.setChecked(False)
            toggle.blockSignals(False)
            other.setVisible(False)
        width = OPTIONS_WIDTH if panel is self.options_panel else PANEL_WIDTH
        slide(panel, on, width)

    def _dirty(self):
        return cz.clean(self.figure_style) != cz.clean(self.applied_style)

    def _update_dirty(self):
        self.customize_panel.set_dirty(self._dirty() and self.tables is not None)

    def _style_edited(self):
        self.figure_style = self.customize_panel.style()
        self._update_dirty()
        if self._dirty():
            self._schedule_preview()
        else:                                    # back to what is saved: show the file
            index = self.figure_choice.currentIndex()
            if self.figure_files and index >= 0:
                self.figure_view.load(self.figure_files[index][1])
                self._show_figure_title(index)
            self.customize_panel.set_warnings([])
            self._schedule_preview()

    def _customize_toggled(self, on):
        self._drawer(self.customize_panel, on)
        if on:
            self._schedule_preview()

    def _schedule_preview(self):
        """Read the shown figure's own values for the panel and, with unsaved changes, draw
        a preview. Runs in the background; only when the panel is open."""
        if (self.tables is None or not self.figure_files or self._busy()
                or not self.customize_toggle.isChecked()):
            return
        index = max(self.figure_choice.currentIndex(), 0)
        label = self.figure_files[index][0]
        number = label.split()[0]
        region = self.set_choice.currentText()
        only = None if region in ("", figures.ALL_REGIONS) else region
        options = self._options()
        dirty = self._dirty()
        key = json.dumps([region, number, {k: v for k, v in options.items() if k != "style"},
                          cz.clean(options["style"])["global"]], sort_keys=True, default=str)
        if not dirty and key in self._facts_cache:   # nothing to draw: values already known
            self.customize_panel.set_facts(self._facts_cache[key])
            return
        if self._preview_task is not None and self._preview_task.isRunning():
            self._preview_again = True
            return
        path = None
        if dirty:
            self._preview_count += 1
            path = self._preview_dir / f"preview_{self._preview_count % 4}.png"
        task = tasks.Task(tasks.inspect_figure, self.tables, options, only, number, path)
        task.done.connect(lambda result, i=index, k=key: self._preview_ready(result, i, k))
        task.failed.connect(lambda message: self.customize_panel.set_warnings(
            [f"Preview not available: {message.strip().splitlines()[-1]}"]))
        task.finished.connect(self._preview_finished)
        self._preview_task = task
        self.customize_panel.state.setText("Drawing the preview…" if dirty else
                                           "Reading the figure…")
        task.start()

    def _preview_ready(self, result, index, key):
        self._facts_cache[key] = result["facts"]
        current = self.figure_choice.currentIndex() == index
        if current:
            self.customize_panel.set_facts(result["facts"])
        if result["path"] is not None and current and self._dirty():
            self.figure_view.load(result["path"])
            self._show_figure_title(index, preview=True)
            self.customize_panel.set_warnings(result["warnings"])
        self._update_dirty()

    def _preview_finished(self):
        if self._preview_again:
            self._preview_again = False
            self._schedule_preview()

    def _show_figure_title(self, index, preview=False):
        label = self.figure_files[index][0]
        region = self.set_choice.currentText()
        self.figure_title.setText(label.split("  ", 1)[-1] + (
            "" if region in ("", figures.ALL_REGIONS) else f"  ·  {region}") +
            ("   ·   preview" if preview else ""))

    def _apply_style(self):
        self.figure_style = self.customize_panel.style()
        self._make_figures()

    def _save_style(self):
        start = (self.run_dir / "figures" if self.run_dir else self.cfg.output_dir)
        path, _ = QFileDialog.getSaveFileName(self, "Save figure style",
                                              str(Path(start) / "my_figure_style.json"),
                                              "Figure style (*.json)")
        if path:
            cz.save_style(self.customize_panel.style(), path)
            self.log(f"Figure style saved in {path}")

    def _load_style(self):
        start = (self.run_dir if self.run_dir else self.cfg.output_dir)
        path, _ = QFileDialog.getOpenFileName(self, "Load figure style", str(start),
                                              "Figure style (*.json)")
        if not path:
            return
        try:
            style = cz.load_style(path)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Load figure style", f"Cannot read {path}:\n{error}")
            return
        self.customize_panel.set_style(style)
        self._style_edited()
        self.log(f"Figure style loaded from {path} (press Apply to save the figures)")

    def _open_figure_window(self):
        index = self.figure_choice.currentIndex()
        if not self.figure_files or index < 0:
            QMessageBox.information(self, "Figures", "No figure to show yet.")
            return
        label, path = self.figure_files[index]
        region = self.set_choice.currentText()
        title = label.split("  ", 1)[-1] + ("" if region == figures.ALL_REGIONS
                                            else f"  ({region})")
        window = FigureWindow(title, path)
        window.show()
        self.figure_windows = [w for w in self.figure_windows if w.isVisible()] + [window]

    def _open_figure_folder(self):
        if self.figure_files:
            open_path(self.figure_files[max(self.figure_choice.currentIndex(), 0)][1].parent)
        elif self.run_dir:
            open_path(self.run_dir)

    def _show_table(self):
        name = self.table_choice.currentData()
        if not self.tables or name not in self.tables:
            return
        self.table_view.setModel(FrameModel(self.tables[name]))
        self.table_view.resizeColumnsToContents()

    def _open_csv(self):
        name = self.table_choice.currentData()
        if self.run_dir and name:
            open_path(self.run_dir / f"{name}.csv")

    def _open_folder(self):
        folder = self.run_dir or self._current_output_dir()
        folder.mkdir(parents=True, exist_ok=True)
        open_path(folder)

    def closeEvent(self, event):
        if self._busy():
            answer = QMessageBox.question(self, "Quit", "A task is still running. Cancel it "
                                          "and quit? (Downloaded data are kept.)")
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.task.requestInterruption()
            self.task.wait(10000)
        if self._preview_task is not None:
            self._preview_task.wait(5000)
        shutil.rmtree(self._preview_dir, ignore_errors=True)
        event.accept()
