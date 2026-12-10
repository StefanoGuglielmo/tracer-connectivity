"""Figure viewer, table model, region browser and region lists."""

import os
import subprocess
import sys

import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator, QVBoxLayout, QWidget)


def open_path(path):
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


class ImageView(QGraphicsView):
    """Saved figure: wheel zooms at the cursor, drag moves, double-click fits."""

    zoom_changed = Signal(float)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.item = QGraphicsPixmapItem()
        self.item.setTransformationMode(Qt.SmoothTransformation)
        self.scene().addItem(self.item)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setBackgroundBrush(Qt.white)
        self.fitting = True

    def load(self, path):
        self.item.setPixmap(QPixmap(str(path)) if path else QPixmap())
        self.scene().setSceneRect(self.item.boundingRect())
        self.fit()

    def scale_factor(self):
        return self.transform().m11()

    def fit(self):
        if self.item.pixmap().isNull():
            return
        self.fitting = True
        self.fitInView(self.item, Qt.KeepAspectRatio)
        self.zoom_changed.emit(self.scale_factor())

    def actual_size(self):
        self.fitting = False
        self.resetTransform()
        self.zoom_changed.emit(1.0)

    def zoom_by(self, factor):
        new = self.scale_factor() * factor
        if not 0.02 <= new <= 8:
            return
        self.fitting = False
        self.scale(factor, factor)
        self.zoom_changed.emit(self.scale_factor())

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120
        if steps:
            self.zoom_by(1.2 ** steps)

    def mouseDoubleClickEvent(self, event):
        self.fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fitting:
            self.fit()


class ZoomBar(QWidget):

    def __init__(self, view, extra=()):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        for text, action, tip in (("Fit", view.fit, "Fit the whole figure in the window"),
                                  ("100%", view.actual_size, "Full resolution"),
                                  ("−", lambda: view.zoom_by(1 / 1.25), "Zoom out"),
                                  ("+", lambda: view.zoom_by(1.25), "Zoom in")):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.setFixedWidth(52)
            button.clicked.connect(action)
            row.addWidget(button)
        self.label = QLabel("")
        self.label.setMinimumWidth(56)
        row.addWidget(self.label)
        hint = QLabel("Wheel: zoom · Drag: move · Double-click: fit")
        hint.setStyleSheet("color: #666666;")
        row.addWidget(hint)
        row.addStretch()
        for widget in extra:
            row.addWidget(widget)
        view.zoom_changed.connect(lambda f: self.label.setText(f"{f * 100:.0f}%"))


class FigureWindow(QWidget):

    def __init__(self, title, path):
        super().__init__(None, Qt.Window)
        self.setWindowTitle(f"{title}  —  {path.name}")
        layout = QVBoxLayout(self)
        self.view = ImageView()
        folder = QPushButton("Open folder")
        folder.setToolTip(str(path.parent))
        folder.clicked.connect(lambda: open_path(path.parent))
        layout.addWidget(ZoomBar(self.view, extra=[folder]))
        layout.addWidget(self.view, 1)
        self.resize(1200, 850)
        self.view.load(path)


class FrameModel(QAbstractTableModel):
    """Read-only, sortable DataFrame view; low-n rows in orange."""

    def __init__(self, frame=None):
        super().__init__()
        self.frame = frame if frame is not None else pd.DataFrame()
        self._flag = (self.frame["low_n"].astype(str).str.lower().eq("true").to_numpy()
                      if "low_n" in self.frame.columns else None)

    def rowCount(self, parent=QModelIndex()):
        return len(self.frame)

    def columnCount(self, parent=QModelIndex()):
        return len(self.frame.columns)

    def data(self, index, role=Qt.DisplayRole):
        if role == Qt.ForegroundRole and self._flag is not None and self._flag[index.row()]:
            return QBrush(QColor("#b35900"))
        if role != Qt.DisplayRole:
            return None
        value = self.frame.iat[index.row(), index.column()]
        if isinstance(value, float):
            return "" if pd.isna(value) else f"{value:.4g}"
        return str(value)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return str(self.frame.columns[section])
        return str(self.frame.index[section])

    def sort(self, column, order=Qt.AscendingOrder):
        if self.frame.empty:
            return
        self.layoutAboutToBeChanged.emit()
        key = self.frame.columns[column]
        self.frame = self.frame.sort_values(key, ascending=order == Qt.AscendingOrder,
                                            kind="mergesort", na_position="last")
        if "low_n" in self.frame.columns:
            self._flag = self.frame["low_n"].astype(str).str.lower().eq("true").to_numpy()
        self.layoutChanged.emit()


class RegionBrowser(QWidget):
    """Atlas regions as a tree with experiment counts and search."""

    chosen = Signal(str, bool)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search regions (acronym or name)…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Region", "Exps"])
        self.tree.headerItem().setToolTip(1, "Experiments with the primary injection in the "
                                          "region, before injection QC (target-defined "
                                          "and SypEGFP experiments only when included)")
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        header = self.tree.header()
        header.setStretchLastSection(False)          # names get the space, not the counts
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.resizeSection(1, self.tree.fontMetrics().horizontalAdvance("00000") + 16)
        self.tree.setIndentation(14)
        self.tree.setMinimumHeight(280)
        self.tree.setToolTip(
            "Regions at or above the level used for injection QC and ranking.\n"
            "Exps = experiments whose primary injection lies in the region (before QC);\n"
            "regions without experiments can still be targets.\n"
            "Double-click: add as source.")
        self.tree.itemDoubleClicked.connect(lambda item, _: self.chosen.emit(
            item.data(0, Qt.UserRole), False))
        layout.addWidget(self.tree)
        row = QHBoxLayout()
        for text, to_targets in (("Add to sources ↓", False), ("Add to targets ↓", True)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, t=to_targets: self._emit_selected(t))
            row.addWidget(button)
        layout.addLayout(row)

    def populate(self, catalogue):
        self.tree.clear()
        items = {}
        for row in catalogue.sort_values(["depth", "acronym"]).itertuples():
            item = QTreeWidgetItem([f"{row.acronym}  —  {row.name}",
                                    str(row.n_experiments) if row.n_experiments else ""])
            item.setData(0, Qt.UserRole, row.acronym)
            item.setToolTip(0, f"{row.acronym}: {row.name} (id {row.structure_id})"
                            + (" — analysis level" if row.is_partition
                               else " — contains several analysis-level regions"))
            item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            if not row.n_experiments:
                item.setForeground(1, QBrush(QColor("#999999")))
            parent = items.get(row.parent_id)
            (parent.addChild(item) if parent is not None else self.tree.addTopLevelItem(item))
            items[row.structure_id] = item
        self.tree.sortItems(0, Qt.AscendingOrder)
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setExpanded(True)

    def _emit_selected(self, to_targets):
        for item in self.tree.selectedItems():
            self.chosen.emit(item.data(0, Qt.UserRole), to_targets)

    def _filter(self, text):
        text = text.strip().lower()
        iterator = QTreeWidgetItemIterator(self.tree)
        matches = []
        while iterator.value():
            item = iterator.value()
            item.setHidden(bool(text))
            if text and text in item.text(0).lower():
                matches.append(item)
            iterator += 1
        for item in matches:
            node = item
            while node is not None:
                node.setHidden(False)
                if node is not item:
                    node.setExpanded(True)
                node = node.parent()
        if len(matches) == 1:
            self.tree.setCurrentItem(matches[0])


class RegionList(QWidget):
    """Region specs ('ACR' or 'NAME=A+B') with remove, group and clear."""

    changed = Signal()

    def __init__(self, title):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(title)
        layout.addWidget(self.title)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setMinimumHeight(60)
        self.list.setMaximumHeight(110)
        layout.addWidget(self.list)
        buttons = QHBoxLayout()
        self.remove_button = QPushButton("Remove")
        self.group_button = QPushButton("Group…")
        self.group_button.setToolTip("Combine the selected regions into one named region "
                                     "(values are summed over its members)")
        self.clear_button = QPushButton("Clear")
        for b in (self.remove_button, self.group_button, self.clear_button):
            buttons.addWidget(b)
        layout.addLayout(buttons)
        self.remove_button.clicked.connect(self.remove_selected)
        self.group_button.clicked.connect(self.group_selected)
        self.clear_button.clicked.connect(self.clear)

    def specs(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def add(self, spec):
        if spec in self.specs():
            return
        name, members = spec.split("=", 1) if "=" in spec else (None, None)
        label = f"{name} = {members.replace('+', ' + ')}" if name else spec
        item = QListWidgetItem(label)
        item.setData(Qt.UserRole, spec)
        self.list.addItem(item)
        self.changed.emit()

    def set_specs(self, specs):
        self.list.clear()
        for spec in specs or []:
            self.add(spec)
        self.changed.emit()

    def clear(self):
        self.list.clear()
        self.changed.emit()

    def remove_selected(self):
        for item in self.list.selectedItems():
            self.list.takeItem(self.list.row(item))
        self.changed.emit()

    def group_selected(self):
        items = self.list.selectedItems()
        if len(items) < 2:
            QMessageBox.information(self, "Group regions",
                                    "Select two or more regions in this list to group.")
            return
        members = []
        for item in items:
            spec = item.data(Qt.UserRole)
            members += spec.split("=", 1)[1].split("+") if "=" in spec else [spec]
        name, ok = QInputDialog.getText(self, "Group regions",
                                        f"Name for the group of {' + '.join(members)}:")
        if not ok or not name.strip():
            return
        if any(c in name for c in '=+ \\/:*?"<>|'):
            QMessageBox.warning(self, "Group regions",
                                'The name cannot contain spaces or = + \\ / : * ? " < > |')
            return
        for item in items:
            self.list.takeItem(self.list.row(item))
        self.add(f"{name.strip()}={'+'.join(members)}")
