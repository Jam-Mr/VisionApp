"""Interactive bounding boxes in source image coordinates."""
from app.gui import theme
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPen, QPainter
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView


class Canvas(QGraphicsView):
    edited = Signal(object, object)
    selected = Signal(object)
    need_class = Signal()

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setBackgroundBrush(QColor(theme.CANVAS))
        self.setMouseTracking(True)
        self.boxes = []
        self.interpolated = set()
        self.suggestions = {}
        self.classes = {}
        self.active = self.selection = self.drag = self.pan = None
        self.zoom = 0
        self.pointer = None

    def load(self, pixmap):
        self.pointer = None
        self.scene().clear()
        self.scene().addPixmap(pixmap)
        self.setSceneRect(QRectF(pixmap.rect()))
        self.selection = self.drag = self.pan = None
        self.fit()

    def fit(self):
        self.zoom = 0
        if not self.sceneRect().isEmpty():
            self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.zoom:
            self.fit()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if not delta:
            event.accept()
            return
        if event.modifiers() & Qt.ControlModifier:
            level = max(0, min(16, self.zoom + (1 if delta > 0 else -1)))
            if level != self.zoom:
                anchor = event.position().toPoint()
                scene_anchor = self.mapToScene(anchor)
                self.scale(1.2 ** (level-self.zoom), 1.2 ** (level-self.zoom))
                mapped = self.mapFromScene(scene_anchor)
                self.horizontalScrollBar().setValue(
                    self.horizontalScrollBar().value() + mapped.x() - anchor.x())
                self.verticalScrollBar().setValue(
                    self.verticalScrollBar().value() + mapped.y() - anchor.y())
                self.zoom = level
            if not level:
                self.fit()
        else:
            amount = max(24, self.viewport().height() // 8)
            bar = self.horizontalScrollBar() if event.modifiers() & Qt.ShiftModifier else self.verticalScrollBar()
            bar.setValue(bar.value() - (amount if delta > 0 else -amount))
        event.accept()

    @staticmethod
    def rect(box):
        return QRectF(QPointF(*box[2:4]), QPointF(*box[4:]))

    @staticmethod
    def corners(rect):
        return [rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft()]

    def hovered_box(self):
        if self.pointer is None or self.drag or self.pan is not None:
            return None
        transform = self.viewportTransform()
        smallest = None
        area = float("inf")
        for box in reversed(self.boxes):
            rect = self.rect(box)
            bounds = transform.mapRect(rect).adjusted(-0.5, -0.5, 0.5, 0.5)
            if bounds.contains(self.pointer) and rect.width() * rect.height() < area:
                smallest = box
                area = rect.width() * rect.height()
        return smallest

    def leaveEvent(self, event):
        self.pointer = None
        self.viewport().update()
        super().leaveEvent(event)

    def drawForeground(self, painter, area):
        scale = self.transform().m11()
        hovered = self.hovered_box()
        visible = [b for b in self.boxes if not self.drag or b != self.drag[0]]
        if self.drag:
            visible.append(self.preview)
        for box in visible:
            key, cls = box[:2]
            name, color = self.classes.get(cls, ("?", theme.TEXT))
            rect = self.rect(box)
            style = Qt.DashLine if key in self.interpolated else Qt.SolidLine
            if key in self.suggestions:
                label, score = self.suggestions[key]
                name, color, style = f"{label} {score:.0%}", theme.ACCENT, Qt.DashDotLine
            painter.setPen(QPen(QColor(color), 2 / scale, style))
            painter.drawRect(rect)
            if key == self.selection or self.drag and box == self.preview:
                for point in self.corners(rect):
                    size = 8 / scale
                    painter.fillRect(QRectF(point.x()-size/2, point.y()-size/2, size, size), QColor(color))
            if box != hovered:
                continue
            painter.save()
            painter.translate(rect.topLeft())
            painter.scale(1/scale, 1/scale)
            width = painter.fontMetrics().horizontalAdvance(name) + 14
            label = QRectF(0, -22 if rect.top()*scale > 22 else 0, width, 22)
            painter.fillRect(label, QColor(theme.PANEL))
            painter.setPen(Qt.white)
            painter.drawText(label, Qt.AlignCenter, name)
            painter.restore()

    def cancel(self):
        self.drag = None
        self.viewport().update()

    def mousePressEvent(self, event):
        self.pointer = event.position()
        if event.button() in (Qt.RightButton, Qt.MiddleButton):
            self.pan = event.position().toPoint()
            return
        if event.button() != Qt.LeftButton or self.sceneRect().isEmpty():
            return
        p = self.mapToScene(event.position().toPoint())
        if self.drag and self.drag[1] == "draw":
            if self.sceneRect().contains(p):
                self.mouseMoveEvent(event)
                rect = self.rect(self.preview)
                if min(rect.width(), rect.height()) >= 1:
                    self.cancel()
                    self.edited.emit(None, self.preview)
            return
        self.press_point = event.position()
        self.start = p
        if not event.modifiers() & Qt.ShiftModifier:
            for box in reversed(self.boxes):
                corners = self.corners(self.rect(box))
                for i, corner in enumerate(corners):
                    if (corner-p).manhattanLength()*self.transform().m11() < 12:
                        self.start = corners[(i+2)%4]
                        self.begin(box, "resize")
                        return
                if self.rect(box).contains(p):
                    self.begin(box, "move")
                    return
        if not self.sceneRect().contains(p):
            return
        if self.active is None:
            self.need_class.emit()
            return
        self.begin(None, "draw")

    def begin(self, box, mode):
        self.selection = box[0] if box else None
        self.selected.emit(self.selection)
        self.drag = (box, mode)
        self.preview = box or (None, self.active, self.start.x(), self.start.y(),
                               self.start.x(), self.start.y())
        self.viewport().update()

    def mouseMoveEvent(self, event):
        previous = self.hovered_box()
        self.pointer = event.position()
        if previous != self.hovered_box():
            self.viewport().update()
        if self.pan is not None:
            delta = event.position().toPoint() - self.pan
            self.pan = event.position().toPoint()
            for bar, offset in [(self.horizontalScrollBar(), delta.x()),
                                (self.verticalScrollBar(), delta.y())]:
                bar.setValue(bar.value()-offset)
        elif self.drag:
            old, mode = self.drag
            p = self.mapToScene(event.position().toPoint())
            area = self.sceneRect()
            if mode == "move":
                rect = self.rect(old).translated(p-self.start)
                rect.moveLeft(max(0, min(rect.left(), area.width()-rect.width())))
                rect.moveTop(max(0, min(rect.top(), area.height()-rect.height())))
            else:
                rect = QRectF(self.start, p).normalized().intersected(area)
            self.preview = (*self.preview[:2], rect.left(), rect.top(), rect.right(), rect.bottom())
            self.viewport().update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            self.pan = None
            self.viewport().update()
        elif self.drag and self.drag[1] != "draw":
            self.mouseMoveEvent(event)
            old, mode = self.drag
            self.drag = None
            rect = self.rect(self.preview)
            if (event.position() != self.press_point and min(rect.width(), rect.height()) >= 1
                    and self.preview != old):
                self.edited.emit(old, self.preview)
            self.viewport().update()
