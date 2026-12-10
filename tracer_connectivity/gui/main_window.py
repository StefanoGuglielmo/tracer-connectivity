"""Main window: region choice, analysis settings and results."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QRadioButton, QScrollArea, QSpinBox, QSplitter, QTableView,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from .. import APP_NAME, figures, pipeline, regions, report
from ..config import Config, RunSpec, check_run_name
from . import tasks
from .dialogs import AboutDialog, ThresholdDialog
from .widgets import (FigureWindow, FrameModel, ImageView, RegionBrowser, RegionList, ZoomBar,
                      open_path)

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


class MainWindow(QMainWindow):
    def __init__(self, cfg: Config = None):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — anatomical connectivity from tracer experiments")
        self.cfg = cfg or Config()
        self.session = None
        self.run_dir = None
        self.tables = None
        self.task = None
        self.figure_sets = {}
        self.figure_files = []
        self.figure_windows = []
        self._pending = None

        self._menus()
        splitter = QSplitter()
        splitter.addWidget(self._controls())
        splitter.addWidget(self._results())
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([470, 890])
        self.setCentralWidget(splitter)
        self.resize(1360, 880)
        self._set_busy(True)
        self._start(tasks.Task(tasks.open_session, self.cfg), self._session_ready)

    def _menus(self):
        file_menu = self.menuBar().addMenu("&File")
        for text, slot, key in (("Open run…", self._open_run, QKeySequence.Open),
                                ("Load settings…", self._load_settings, None),
                                ("Save settings…", self._save_settings, QKeySequence.Save),
                                (None, None, None),
                                ("Open output folder", self._open_folder, None),
                                (None, None, None),
                                ("Quit", self.close, QKeySequence.Quit)):
            if text is None:
                file_menu.addSeparator()
                continue
            action = QAction(text, self)
            action.triggered.connect(slot)
            if key is not None:
                action.setShortcut(key)
            file_menu.addAction(action)
        help_menu = self.menuBar().addMenu("&Help")
        about = QAction("Methods and usage", self)
        about.triggered.connect(lambda: AboutDialog(self).exec())
        help_menu.addAction(about)

    def _controls(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)

        # 1. regions
        regions_box = QGroupBox("1. Regions")
        r = QVBoxLayout(regions_box)
        self.browser = RegionBrowser()
        self.browser.chosen.connect(self._add_region)
        r.addWidget(self.browser, 2)
        self.sources = RegionList("Source regions (injected)")
        self.sources.changed.connect(self._validate_regions)
        r.addWidget(self.sources)
        self.same_targets = QCheckBox("Targets = sources")
        self.same_targets.setChecked(True)
        self.same_targets.toggled.connect(self._targets_toggled)
        r.addWidget(self.same_targets)
        self.targets = RegionList("Target regions")
        self.targets.setEnabled(False)
        self.targets.changed.connect(self._validate_regions)
        r.addWidget(self.targets)
        self.region_status = QLabel("")
        self.region_status.setWordWrap(True)
        self.region_status.setTextFormat(Qt.RichText)
        self._region_error = ""
        r.addWidget(self.region_status)
        layout.addWidget(regions_box)

        # 2. analysis
        analysis_box = QGroupBox("2. Analysis")
        form = QFormLayout(analysis_box)
        self.threshold = QDoubleSpinBox()
        self.threshold.setRange(0.50, 1.00)
        self.threshold.setSingleStep(0.01)
        self.threshold.setDecimals(2)
        self.threshold.setValue(self.cfg.qc_threshold)
        self.threshold.setToolTip("Minimum fraction of each injection inside one source region "
                                  "(default 0.95). Regions that no experiment reaches can get "
                                  "their own threshold after loading.")
        form.addRow("Injection QC threshold", self.threshold)
        self.target_defined = QCheckBox("Include target-defined experiments")
        self.target_defined.setToolTip(
            "Target-defined experiments (Ai75 mice, retrograde CAV2-Cre injected in a target)\n"
            "label only the source neurons that project to that target, so they do not\n"
            "represent the whole output of the source region. Excluded by default.")
        self.target_defined.toggled.connect(self._experiment_types_changed)
        form.addRow(self.target_defined)
        self.sypegfp = QCheckBox("Include SypEGFP experiments")
        self.sypegfp.setToolTip(
            "SypEGFP experiments label synaptic terminals instead of whole axons, so their\n"
            "values measure something slightly different. Excluded by default.")
        self.sypegfp.toggled.connect(self._experiment_types_changed)
        form.addRow(self.sypegfp)
        self.ipsi_contra = QCheckBox("Ipsilateral / contralateral analysis")
        self.ipsi_contra.setToolTip(
            "Also measure each projection in the injected and in the other hemisphere\n"
            "(contra/ipsi ratio, laterality index, Fig12 and Fig13). The injected hemisphere\n"
            "is the one holding most of the injection.")
        form.addRow(self.ipsi_contra)
        self.run_name = QLineEdit()
        self.run_name.setPlaceholderText("default: region names")
        self.run_name.setToolTip("Name of the results folder inside the output folder")
        form.addRow("Run name", self.run_name)

        self.advanced = QGroupBox("Advanced")
        self.advanced.setCheckable(True)
        self.advanced.setChecked(False)
        adv = QFormLayout(self.advanced)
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
        browse = QPushButton("…")
        browse.setFixedWidth(32)
        browse.clicked.connect(self._choose_output_dir)
        out_row.addWidget(self.output_dir, 1)
        out_row.addWidget(browse)
        adv.addRow("Output folder", out_row)
        self.advanced.toggled.connect(self._advanced_toggled)
        self._advanced_toggled(False)
        form.addRow(self.advanced)
        layout.addWidget(analysis_box)

        layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(420)
        container = QWidget()
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll, 1)
        self.run_button = QPushButton("Run analysis")
        self.run_button.setStyleSheet("font-weight: bold; padding: 8px;")
        self.run_button.setToolTip("Load the experiments (downloading new ones once), run "
                                   "injection QC, strength and rank, save tables and figures")
        self.run_button.clicked.connect(self._run)
        outer.addWidget(self.run_button)
        return container

    def _figure_options(self):
        box = QGroupBox("Figure options")
        grid = QHBoxLayout(box)
        left, middle, right = QFormLayout(), QFormLayout(), QVBoxLayout()
        scale_row = QHBoxLayout()
        self.log_scale = QRadioButton("log")
        self.linear_scale = QRadioButton("linear")
        self.log_scale.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.log_scale)
        group.addButton(self.linear_scale)
        scale_row.addWidget(self.log_scale)
        scale_row.addWidget(self.linear_scale)
        left.addRow("Strength scale", scale_row)
        self.top_n = QSpinBox()
        self.top_n.setRange(5, 100)
        self.top_n.setValue(25)
        self.top_n.setToolTip("Fig7: number of strongest brain-wide targets per source")
        left.addRow("Target profile: top", self.top_n)
        self.top_connections = QSpinBox()
        self.top_connections.setRange(5, 500)
        self.top_connections.setValue(30)
        self.top_connections.setToolTip("Fig11: number of connections listed")
        left.addRow("Strongest connections: top", self.top_connections)
        self.layout_choice = QComboBox()
        self.layout_choice.addItems(["spring", "circular"])
        self.layout_choice.setToolTip("Fig6 layout (positions are not anatomical)")
        middle.addRow("Network: layout", self.layout_choice)
        self.min_n = QSpinBox()
        self.min_n.setRange(1, 50)
        self.min_n.setValue(1)
        self.min_n.setToolTip("Fig6: draw only connections with at least this many experiments")
        middle.addRow("Network: minimum n", self.min_n)
        self.network_top = QSpinBox()
        self.network_top.setRange(0, 500)
        self.network_top.setSpecialValueText("all")
        self.network_top.setToolTip("Fig6: draw only the N strongest connections")
        middle.addRow("Network: strongest only", self.network_top)
        self.include_self = QCheckBox("Include self connections")
        self.include_self.setToolTip("Also plot source = target in Fig2 and Fig5")
        right.addWidget(self.include_self)
        self.per_region = QCheckBox("One set per source region")
        self.per_region.setToolTip("All figures except the matrices (4, 10), saved in "
                                   "figures/by_region/<region>/; choose with 'Figures for'.")
        right.addWidget(self.per_region)
        self.update_figures_button = QPushButton("Redraw figures")
        self.update_figures_button.setToolTip("Draw the figures again with these options "
                                              "(no data reloaded)")
        self.update_figures_button.clicked.connect(self._make_figures)
        right.addWidget(self.update_figures_button)
        right.addStretch()
        grid.addLayout(left)
        grid.addLayout(middle)
        grid.addLayout(right)
        return box

    def _results(self):
        container = QWidget()
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        progress_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(True)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._cancel)
        progress_row.addWidget(self.progress_bar, 1)
        progress_row.addWidget(self.cancel_button)
        outer.addLayout(progress_row)
        self.status = QLabel("Loading the atlas structure ontology…")
        self.status.setWordWrap(True)
        outer.addWidget(self.status)

        self.summary_view = QTextBrowser()
        self.summary_view.setOpenExternalLinks(False)
        self.summary_view.setHtml(
            "<h3>No results yet</h3><p>1. Choose source (and target) regions on the left.<br>"
            "2. Press <b>Run analysis</b>.<br>Or open an earlier run with "
            "<b>File → Open run</b>.</p>"
            "<p><b>First run with new regions:</b> the experiments of those regions are "
            "downloaded from the Allen Institute (about 4 s per experiment, so several "
            "minutes for a large region; internet needed). They are kept in the local "
            "cache, so later runs with the same regions start in seconds. The line under "
            "the region lists shows how many experiments still have to be downloaded.</p>")
        self.tabs.addTab(self.summary_view, "Summary")

        figure_tab = QWidget()
        fl = QVBoxLayout(figure_tab)
        fl.addWidget(self._figure_options())
        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Figures for"))
        self.set_choice = QComboBox()
        self.set_choice.setMinimumWidth(130)
        self.set_choice.currentTextChanged.connect(self._show_set)
        top_row.addWidget(self.set_choice)
        self.figure_choice = QComboBox()
        self.figure_choice.currentIndexChanged.connect(self._show_figure)
        top_row.addWidget(self.figure_choice, 1)
        window_button = QPushButton("Open in new window")
        window_button.clicked.connect(self._open_figure_window)
        top_row.addWidget(window_button)
        folder_button = QPushButton("Open figure folder")
        folder_button.clicked.connect(self._open_figure_folder)
        top_row.addWidget(folder_button)
        fl.addLayout(top_row)
        self.figure_view = ImageView()
        fl.addWidget(ZoomBar(self.figure_view))
        fl.addWidget(self.figure_view, 1)
        self.tabs.addTab(figure_tab, "Figures")

        table_tab = QWidget()
        tl = QVBoxLayout(table_tab)
        table_row = QHBoxLayout()
        self.table_choice = QComboBox()
        self.table_choice.currentIndexChanged.connect(lambda _: self._show_table())
        table_row.addWidget(self.table_choice, 1)
        csv_button = QPushButton("Open CSV")
        csv_button.setToolTip("Open this table in the default program (e.g. Excel)")
        csv_button.clicked.connect(self._open_csv)
        table_row.addWidget(csv_button)
        tl.addLayout(table_row)
        self.table_view = QTableView()
        self.table_view.setSortingEnabled(True)
        tl.addWidget(self.table_view, 1)
        hint = QLabel("Click a column header to sort. Orange rows: fewer valid experiments "
                      "than the low-n flag (exploratory).")
        hint.setStyleSheet("color: #666666;")
        tl.addWidget(hint)
        self.tabs.addTab(table_tab, "Tables")

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.tabs.addTab(self.log_view, "Log")
        return container

    def log(self, text):
        self.log_view.appendPlainText(text)

    def _set_busy(self, busy):
        for w in (self.run_button, self.update_figures_button):
            w.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
        self.run_button.setText("Working…" if busy else "Run analysis")
        if not busy:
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
        if to_download == tasks.FIGURES:
            self.progress_bar.setFormat("%v of %m figure sets")
            self.status.setText(f"Drawing figures: set {min(done + 1, total)} of {total} "
                                "(the window stays usable)")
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
        self.targets.setEnabled(not same)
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
            self.region_status.setText("")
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
        colour = "#2b7a2b" if ok else "#b00020"
        html = f'<span style="color:{colour}">{"✓" if ok else "✗"} {text}</span>'
        if note:
            note_text, download = note
            html += (f'<br><span style="color:{"#b35900" if download else "#666666"}">'
                     f'{note_text}</span>')
        self.region_status.setText(html)

    def _advanced_toggled(self, on):
        for w in self.advanced.findChildren(QWidget):
            w.setVisible(on)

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
        self.status.setText("Running injection QC, strength, rank and atlas sections…")
        self._start(tasks.Task(tasks.analyse_and_save, loaded, cfg, thresholds,
                               self._pending["name"]), self._run_finished)

    def _run_finished(self, out_dir):
        self._show_run(out_dir)
        self._make_figures()

    def _show_run(self, run_dir, figure_sets=None):
        self.run_dir = Path(run_dir)
        self.tables = figures.load_run(self.run_dir)
        self.status.setText(f"Results in {self.run_dir}")
        self.setWindowTitle(f"{APP_NAME} — {self.run_dir.name}")
        self.summary_view.setHtml(report.summary_html(self.tables, self.run_dir))
        self.table_choice.blockSignals(True)
        self.table_choice.clear()
        for key, label in TABLE_NAMES.items():
            if key in self.tables:
                self.table_choice.addItem(f"{label}   ({key}.csv)", key)
        self.table_choice.blockSignals(False)
        self.table_choice.setCurrentIndex(0)
        self._show_table()
        self._set_figure_sets(figure_sets or {})
        self.tabs.setCurrentWidget(self.summary_view)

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
                "top_connections": self.top_connections.value()}

    def _make_figures(self):
        if self.tables is None:
            QMessageBox.information(self, "Figures", "Run an analysis or open a run first.")
            return
        if self._busy():
            return
        self._start(tasks.Task(tasks.draw_figures, self.tables, self._options(),
                               self.run_dir / "figures", self.per_region.isChecked()),
                    self._figures_ready)

    def _figures_ready(self, sets):
        self._set_figure_sets(sets)
        self.status.setText(f"Done. Results and figures saved in {self.run_dir}")
        self.tabs.setCurrentIndex(1)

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

    def _show_set(self, name):
        files = self.figure_sets.get(name)
        if files is None:
            return
        previous = self.figure_choice.currentText()
        self.figure_files = files
        labels = [label for label, _ in files]
        self.figure_choice.blockSignals(True)
        self.figure_choice.clear()
        self.figure_choice.addItems(labels)
        self.figure_choice.blockSignals(False)
        self.figure_choice.setCurrentIndex(labels.index(previous) if previous in labels else 0)
        self._show_figure(self.figure_choice.currentIndex())

    def _show_figure(self, index):
        if not self.figure_files or index < 0:
            return
        self.figure_view.load(self.figure_files[index][1])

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
        event.accept()
