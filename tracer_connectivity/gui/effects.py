"""Motion and light: the animated welcome connectome, cross-fading pages, sliding panels,
glows and the notification toast."""

import math
import random

from PySide6.QtCore import (QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect,
                               QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget)

from . import theme
from .theme import COLORS


def _alpha(colour, alpha):
    colour = QColor(colour)
    colour.setAlpha(max(0, min(255, int(alpha))))
    return colour


def glow(widget, color=None, blur=28, alpha=110, dy=6):
    """Soft coloured shadow under a widget."""
    effect = QGraphicsDropShadowEffect(widget)
    colour = QColor(color or COLORS["accent"])
    colour.setAlpha(int(alpha * theme.GLOW))
    effect.setColor(colour)
    effect.setBlurRadius(blur)
    effect.setOffset(0, dy)
    widget.setGraphicsEffect(effect)
    return effect


def slide(widget, show, width, duration=220):
    """Animate a panel's width open or closed (the panel keeps exactly `width` when open)."""
    start = widget.width() if widget.isVisible() else 0
    if show:
        widget.setFixedWidth(start)
        widget.setVisible(True)
    animation = QVariantAnimation(widget)
    animation.setDuration(duration)
    animation.setStartValue(start)
    animation.setEndValue(width if show else 0)
    animation.setEasingCurve(QEasingCurve.OutCubic)
    animation.valueChanged.connect(lambda value: widget.setFixedWidth(int(value)))
    if not show:
        animation.finished.connect(lambda: widget.setVisible(False))
    animation.start(QVariantAnimation.DeleteWhenStopped)
    widget._slide = animation          # keep a reference while it runs
    return animation


class Stage(QStackedWidget):
    """Pages that cross-fade when changed; tab-like methods for the window code."""

    changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.labels = []
        self.currentChanged.connect(self._fade_in)
        self.currentChanged.connect(self.changed.emit)

    def addTab(self, widget, label):
        self.labels.append(label)
        return self.addWidget(widget)

    def setCurrentWidget(self, widget):
        page = widget
        while page is not None and self.indexOf(page) < 0:
            page = page.parentWidget()
        if page is not None:
            super().setCurrentWidget(page)

    def _fade_in(self, index):
        page = self.widget(index)
        if page is None or not self.isVisible():
            return
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", page)
        animation.setDuration(200)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.OutCubic)
        animation.finished.connect(lambda: page.setGraphicsEffect(None))
        animation.start(QPropertyAnimation.DeleteWhenStopped)
        page._fade = animation


class Constellation(QWidget):
    """Slowly drifting network of glowing nodes, with signals travelling along edges."""

    def __init__(self, nodes=46, seed=7):
        super().__init__()
        rng = random.Random(seed)
        self.nodes = [(rng.random(), rng.random(), rng.uniform(0, 6.28), rng.uniform(0.6, 1.4),
                       rng.random() < 0.18) for _ in range(nodes)]
        self.pulses = [(rng.randrange(nodes), rng.randrange(nodes), rng.random())
                       for _ in range(9)]
        self.t = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def showEvent(self, event):
        self.timer.start(33)
        super().showEvent(event)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def _tick(self):
        self.t += 0.033
        self.update()

    def _positions(self):
        w, h = self.width(), self.height()
        out = []
        for x, y, phase, speed, _ in self.nodes:
            dx = 0.018 * math.sin(self.t * 0.25 * speed + phase)
            dy = 0.022 * math.cos(self.t * 0.21 * speed + phase * 1.3)
            out.append(QPointF((x + dx) * w, (y + dy) * h))
        return out

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        halo = QRadialGradient(QPointF(w * 0.62, h * 0.45), max(w, h) * 0.6)
        halo.setColorAt(0, _alpha(COLORS["accent2"], 38 * theme.GLOW))
        halo.setColorAt(0.5, _alpha(COLORS["accent"], 14 * theme.GLOW))
        halo.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), halo)

        points = self._positions()
        reach = 0.19 * math.hypot(w, h)
        green, blue = QColor(COLORS["accent"]), QColor(COLORS["accent2"])
        edges = []
        for i in range(len(points)):
            for j in range(i + 1, len(points)):
                d = math.hypot(points[i].x() - points[j].x(), points[i].y() - points[j].y())
                if d < reach:
                    edges.append((i, j, 1 - d / reach))
        for i, j, strength in edges:
            gradient = QLinearGradient(points[i], points[j])
            a, b = QColor(green), QColor(blue)
            a.setAlphaF(0.32 * strength)
            b.setAlphaF(0.32 * strength)
            gradient.setColorAt(0, a)
            gradient.setColorAt(1, b)
            painter.setPen(QPen(gradient, 1.0 + 1.2 * strength))
            painter.drawLine(points[i], points[j])

        # signals moving along existing edges
        if edges:
            painter.setPen(Qt.NoPen)
            for k, (start, _, offset) in enumerate(self.pulses):
                i, j, _ = edges[(start * 7 + k * 13) % len(edges)]
                f = (self.t * 0.35 + offset) % 1.0
                p = points[i] * (1 - f) + points[j] * f
                dot = QRadialGradient(p, 9)
                dot.setColorAt(0, _alpha(COLORS["accent"], 230))
                dot.setColorAt(1, _alpha(COLORS["accent"], 0))
                painter.setBrush(dot)
                painter.drawEllipse(p, 9, 9)

        for (x, y, phase, speed, hub), p in zip(self.nodes, points):
            pulse = 0.5 + 0.5 * math.sin(self.t * 1.2 * speed + phase)
            radius = (5.5 if hub else 2.6) + (1.6 if hub else 0.6) * pulse
            colour = QColor(green if hub else QColor(COLORS["text"]))
            halo = QRadialGradient(p, radius * 4)
            glow_colour = QColor(green if hub else blue)
            glow_colour.setAlpha(int((70 + 60 * pulse if hub else 40) * theme.GLOW))
            halo.setColorAt(0, glow_colour)
            halo.setColorAt(1, QColor(0, 0, 0, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(halo)
            painter.drawEllipse(p, radius * 4, radius * 4)
            colour.setAlphaF(0.95 if hub else 0.75)
            painter.setBrush(colour)
            painter.drawEllipse(p, radius, radius)

        # a veil on the left keeps the welcome text readable over the network
        veil = QLinearGradient(QPointF(0, 0), QPointF(w * 0.72, 0))
        base = QColor(COLORS["bg"])
        for stop, alpha in ((0, 235), (0.45, 170), (1, 0)):
            base.setAlpha(alpha)
            veil.setColorAt(stop, base)
        painter.fillRect(self.rect(), veil)
        painter.end()


class Toast(QFrame):
    """Small notification that fades in at the bottom right and leaves by itself."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 18, 0)
        row.setSpacing(14)
        mark = QFrame()
        mark.setObjectName("toastMark")
        row.addWidget(mark)
        text = QVBoxLayout()
        text.setContentsMargins(0, 12, 0, 12)
        text.setSpacing(2)
        self.title = QLabel()
        self.title.setObjectName("toastTitle")
        self.body = QLabel()
        self.body.setObjectName("hint")
        text.addWidget(self.title)
        text.addWidget(self.body)
        row.addLayout(text)
        self.opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self._fade(0.0))
        self.hide()

    def show_message(self, title, body="", seconds=4.5):
        self.title.setText(title)
        self.body.setText(body)
        self.body.setVisible(bool(body))
        self.layout().activate()
        self.resize(max(320, self.sizeHint().width()), max(64, self.sizeHint().height()))
        self._place()
        self.raise_()
        self.show()
        self._fade(1.0)
        self.timer.start(int(seconds * 1000))

    def _place(self):
        parent = self.parentWidget()
        self.move(parent.width() - self.width() - 28, parent.height() - self.height() - 28)

    def _fade(self, target):
        animation = QPropertyAnimation(self.opacity, b"opacity", self)
        animation.setDuration(260)
        animation.setStartValue(self.opacity.opacity() if self.isVisible() else 0.0)
        animation.setEndValue(target)
        animation.setEasingCurve(QEasingCurve.OutCubic)
        if target == 0.0:
            animation.finished.connect(self.hide)
        animation.start(QPropertyAnimation.DeleteWhenStopped)
        self._animation = animation


class Spinner(QWidget):
    """Rotating gradient arc shown while a task runs."""

    def __init__(self, size=18):
        super().__init__()
        self.setFixedSize(size, size)
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def start(self):
        self.timer.start(16)
        self.show()

    def stop(self):
        self.timer.stop()
        self.hide()

    def _tick(self):
        self.angle = (self.angle + 6) % 360
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(2, 2, self.width() - 4, self.height() - 4)
        painter.setPen(QPen(QColor(COLORS["surface3"]), 2.4))
        painter.drawEllipse(rect)
        pen = QPen(QColor(COLORS["accent"]), 2.4)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect, -self.angle * 16, 100 * 16)
        painter.end()
