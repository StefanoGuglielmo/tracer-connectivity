"""Figure viewer, table model, region browser and region lists."""

import os
import subprocess
import sys

import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QGraphicsDropShadowEffect, QGraphicsPixmapItem, QGraphicsScene,
    QGraphicsView, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator,
    QVBoxLayout, QWidget)

from . import theme
from .theme import COLORS


def flat_button(text, tip=None, icon_name=None, checkable=False):
    button = QPushButton(text)
    button.setProperty("flat", True)
    button.setCursor(Qt.PointingHandCursor)
    button.setCheckable(checkable)
    if icon_name:
        theme.bind_icon(button, icon_name)
        button.setIconSize(QSize(16, 16))
    if tip:
        button.setToolTip(tip)
    return button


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
        self.setObjectName("lightbox")
        self.setFrameShape(QGraphicsView.NoFrame)
        self.shadow = QGraphicsDropShadowEffect()
        self.shadow.setBlurRadius(46)
        self.shadow.setOffset(0, 10)
        self.item.setGraphicsEffect(self.shadow)  # the figure lies on the canvas like a slide
        self.fitting = True
        self._theme()
        theme.on_change(self._theme)

    def _theme(self):
        self.setBackgroundBrush(QColor(COLORS["canvas"]))
        self.shadow.setColor(QColor(0, 0, 0, theme.SHADOW_ALPHA))

    def load(self, path):
        self.item.setPixmap(QPixmap(str(path)) if path else QPixmap())
        rect = self.item.boundingRect()
        margin = 0.05 * max(rect.width(), rect.height())
        self.scene().setSceneRect(rect.adjusted(-margin, -margin, margin, margin))
        self.fit()

    def scale_factor(self):
        return self.transform().m11()

    def fit(self):
        if self.item.pixmap().isNull():
            return
        self.fitting = True
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)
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
        row.setSpacing(2)
        for name, action, tip in (("fit", view.fit, "Fit the whole figure (double-click)"),
                                  ("one", view.actual_size, "Full resolution (100%)"),
                                  ("minus", lambda: view.zoom_by(1 / 1.25), "Zoom out (wheel)"),
                                  ("plus", lambda: view.zoom_by(1.25), "Zoom in (wheel)")):
            button = flat_button("", tip, name)
            button.setFixedSize(32, 30)
            button.clicked.connect(action)
            row.addWidget(button)
        self.label = QLabel("")
        self.label.setObjectName("mono")
        self.label.setMinimumWidth(48)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setToolTip("Wheel: zoom · Drag: move · Double-click: fit")
        row.addWidget(self.label)
        for widget in extra:
            row.addWidget(widget)
        view.zoom_changed.connect(lambda f: self.label.setText(f"{f * 100:.0f}%"))


class FigureWindow(QWidget):

    def __init__(self, title, path):
        super().__init__(None, Qt.Window)
        self.setWindowTitle(f"{title} - {path.name}")
        layout = QVBoxLayout(self)
        self.view = ImageView()
        folder = flat_button("Open folder", icon_name="folder")
        folder.setToolTip(str(path.parent))
        folder.clicked.connect(lambda: open_path(path.parent))
        bar = QHBoxLayout()
        bar.addStretch()
        bar.addWidget(ZoomBar(self.view, extra=[folder]))
        layout.addLayout(bar)
        layout.addWidget(self.view, 1)
        self.resize(1200, 850)
        self.view.load(path)


class FrameModel(QAbstractTableModel):
    """Read-only, sortable DataFrame view; low-n rows in orange on a pale orange band."""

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
        if self._flag is not None and self._flag[index.row()]:
            if role == Qt.ForegroundRole:
                return QBrush(QColor(COLORS["warning"]))
            if role == Qt.BackgroundRole:
                return QBrush(QColor(COLORS["warning_soft"]))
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
        self._catalogue = None
        self._mono = QFont("JetBrains Mono")
        self._mono.setPointSizeF(9)
        self.search = QLineEdit()
        theme.bind_icon(self.search.addAction(QIcon(), QLineEdit.LeadingPosition), "search",
                        "muted")
        self.search.setPlaceholderText("Search regions by acronym or name")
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
        self.tree.setIndentation(16)
        self.tree.setMinimumHeight(220)
        self.tree.setAlternatingRowColors(False)
        self.tree.setToolTip(
            "Regions at or above the level used for injection QC and ranking.\n"
            "Exps = experiments whose primary injection lies in the region (before QC);\n"
            "regions without experiments can still be targets.\n"
            "Double-click: add as source.")
        self.tree.itemDoubleClicked.connect(lambda item, _: self.chosen.emit(
            item.data(0, Qt.UserRole), False))
        layout.addWidget(self.tree)
        row = QHBoxLayout()
        for text, to_targets in (("Add to sources", False), ("Add to targets", True)):
            button = QPushButton(text)
            theme.bind_icon(button, "plus", "text2")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, t=to_targets: self._emit_selected(t))
            row.addWidget(button)
        layout.addLayout(row)

    def populate(self, catalogue):
        if self._catalogue is None:
            theme.on_change(lambda: self.populate(self._catalogue))
        self._catalogue = catalogue
        expanded = self._expanded()
        self.tree.clear()
        items = {}
        for row in catalogue.sort_values(["depth", "acronym"]).itertuples():
            item = QTreeWidgetItem([f"{row.acronym} - {row.name}",
                                    str(row.n_experiments) if row.n_experiments else ""])
            item.setData(0, Qt.UserRole, row.acronym)
            item.setToolTip(0, f"{row.acronym}: {row.name} (id {row.structure_id})"
                            + (" - analysis level" if row.is_partition
                               else " - contains several analysis-level regions"))
            item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            item.setForeground(1, QBrush(QColor(COLORS["text2"] if row.n_experiments
                                                else COLORS["border2"])))
            item.setFont(1, self._mono)
            parent = items.get(row.parent_id)
            (parent.addChild(item) if parent is not None else self.tree.addTopLevelItem(item))
            items[row.structure_id] = item
        self.tree.sortItems(0, Qt.AscendingOrder)
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setExpanded(True)
        if expanded:                    # redrawn for a new theme: keep the tree as it was
            for item in items.values():
                item.setExpanded(item.data(0, Qt.UserRole) in expanded)
            self._filter(self.search.text())

    def _expanded(self):
        found = set()
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value():
            if iterator.value().isExpanded():
                found.add(iterator.value().data(0, Qt.UserRole))
            iterator += 1
        return found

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
        layout.setSpacing(4)
        self.title = title
        self.list = QListWidget()
        self.list.setObjectName("chips")
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setFlow(QListView.LeftToRight)
        self.list.setWrapping(True)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setSpacing(0)
        self.list.setMinimumHeight(38)
        self.list.setMaximumHeight(150)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.list.setToolTip("Click to select (Ctrl/Shift for several), then Remove or Group")
        layout.addWidget(self.list)
        self.empty = QLabel("None yet: double-click a region in the tree, or select it and "
                            "press Add.")
        self.empty.setObjectName("hint")
        self.empty.setWordWrap(True)
        layout.addWidget(self.empty)
        buttons = QHBoxLayout()
        buttons.setSpacing(2)
        self.remove_button = flat_button("Remove", "Remove the selected regions", "x")
        self.group_button = flat_button("Group…", "Combine the selected regions into one "
                                                   "named region (values are summed over its "
                                                   "members)", "group")
        self.clear_button = flat_button("Clear all", None, "trash")
        for b in (self.remove_button, self.group_button, self.clear_button):
            buttons.addWidget(b)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.remove_button.clicked.connect(self.remove_selected)
        self.group_button.clicked.connect(self.group_selected)
        self.clear_button.clicked.connect(self.clear)
        self.changed.connect(self._update_empty)
        self._update_empty()

    def _fit_height(self):
        """Grow with the chips (up to the maximum height) instead of scrolling early."""
        rect = QRect()
        for i in range(self.list.count()):
            rect = rect.united(self.list.visualItemRect(self.list.item(i)))
        self.list.setFixedHeight(max(38, min(150, rect.height() + 12)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self._fit_height)

    def _update_empty(self):
        QTimer.singleShot(0, self._fit_height)
        empty = self.list.count() == 0
        self.empty.setVisible(empty)
        self.list.setVisible(not empty)
        for b in (self.remove_button, self.group_button, self.clear_button):
            b.setVisible(not empty)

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


class FigureList(QListWidget):
    """Figure thumbnails with the label below; used like a combo box by the window."""

    currentIndexChanged = Signal(int)
    THUMB = QSize(168, 112)

    def __init__(self):
        super().__init__()
        self.setObjectName("thumbs")
        self.setIconSize(self.THUMB)
        self.setViewMode(QListView.IconMode)
        self.setFlow(QListView.TopToBottom)
        self.setWrapping(False)
        self.setMovement(QListView.Static)
        self.setResizeMode(QListView.Adjust)
        self.setSpacing(2)
        self.setUniformItemSizes(False)
        self.setWordWrap(True)
        self.setTextElideMode(Qt.ElideNone)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._labels = []
        self._icons = {}
        self.currentRowChanged.connect(self.currentIndexChanged.emit)

    def _icon(self, path):
        key = (str(path), path.stat().st_mtime if path.exists() else 0)
        if key not in self._icons:
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                pixmap = pixmap.scaled(self.THUMB - QSize(14, 14), Qt.KeepAspectRatio,
                                       Qt.SmoothTransformation)
            canvas = QPixmap(self.THUMB)
            canvas.fill(Qt.transparent)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.Antialiasing)
            card = QPainterPath()
            card.addRoundedRect(0.5, 0.5, self.THUMB.width() - 1, self.THUMB.height() - 1, 6, 6)
            painter.fillPath(card, QColor(COLORS["lightbox"]))
            painter.setClipPath(card)
            painter.drawPixmap((self.THUMB.width() - pixmap.width()) // 2,
                               (self.THUMB.height() - pixmap.height()) // 2, pixmap)
            painter.setClipping(False)
            painter.setPen(QColor("#d9dee6"))       # visible edge on light backgrounds
            painter.drawPath(card)
            painter.end()
            thumb = QIcon(canvas)
            thumb.addPixmap(canvas, QIcon.Selected)    # no selection tint over the figure
            self._icons[key] = thumb
        return self._icons[key]

    def set_figures(self, files):
        self.clear()
        self._labels = [label for label, _ in files]
        for label, path in files:
            number, _, title = label.partition("  ")
            item = QListWidgetItem(self._icon(path), f"{number}  {title.strip()}")
            item.setToolTip(f"{label}\n{path.name}")
            item.setSizeHint(QSize(self.THUMB.width() + 12, self.THUMB.height() + 48))
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            self.addItem(item)

    def clear(self):
        super().clear()
        self._labels = []

    # combo-box style access
    def currentIndex(self):
        return self.currentRow()

    def setCurrentIndex(self, index):
        self.setCurrentRow(index)

    def itemText(self, index):
        return self._labels[index] if 0 <= index < len(self._labels) else ""

    def currentText(self):
        return self.itemText(self.currentRow())
