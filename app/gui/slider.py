"""Horizontal sliders with a common coordinate system for painting and seeking."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QSlider

from app.gui.theme import slider_colors


class HorizontalSlider(QSlider):
    inset = 14

    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.setMinimumSize(60, 34)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover)
        self._offset = 0

    def reversed_axis(self):
        return self.invertedAppearance() != (self.layoutDirection() == Qt.RightToLeft)

    def position(self, value):
        """Map a discrete value to its center in logical pixels."""
        span = self.width() - 2 * self.inset
        count = self.maximum() - self.minimum()
        if not count or span <= 0:
            return self.width() / 2
        delta = self.maximum() - value if self.reversed_axis() else value - self.minimum()
        return self.inset + span * delta / count

    def value_at(self, x):
        span = max(1, self.width() - 2 * self.inset)
        distance = min(span, max(0, x - self.inset))
        if self.reversed_axis():
            distance = span - distance
        return self.minimum() + int(distance * (self.maximum() - self.minimum()) / span + 0.5)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self.minimum() == self.maximum():
            event.ignore()
            return
        x = event.position().x()
        delta = x - self.position(self.sliderPosition())
        self._offset = delta if abs(delta) <= 9 else 0
        self.setSliderDown(True)
        if abs(delta) > 9:
            self.setSliderPosition(self.value_at(x))
        self.update()
        event.accept()

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self.setSliderPosition(self.value_at(event.position().x() - self._offset))
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.isSliderDown():
            self.setSliderDown(False)
            self.update()
            event.accept()

    def draw_marks(self, painter, color):
        """Optional overlay for frame range indicators."""

    def paintEvent(self, event):
        track, fill, rim = map(QColor, slider_colors(self))
        active = self.isEnabled() and (self.underMouse() or self.isSliderDown())
        y = self.height() / 2
        start = QPointF(self.position(self.minimum()), y)
        end = QPointF(self.position(self.maximum()), y)
        center = QPointF(self.position(self.sliderPosition()), y)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            for point, color in ((end, track), (center, fill)):
                if point != start:
                    painter.setPen(QPen(color, 6, Qt.SolidLine, Qt.RoundCap))
                    painter.drawLine(start, point)
            self.draw_marks(painter, fill)
            if self.hasFocus() and self.isEnabled():
                painter.setPen(QPen(fill, 1.5))
                painter.drawEllipse(center, 12.0, 12.0)
            painter.setPen(QPen(rim, 2))
            painter.setBrush(fill)
            radius = 9 if active else 8
            painter.drawEllipse(center, radius, radius)
