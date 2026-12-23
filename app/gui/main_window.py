"""Desktop annotation workspace."""
import sqlite3
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QColorDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from app.core.editor import Editor
from app.core.project import Project
from app.gui.stage2_annotate import Canvas


@dataclass
class BoxCommand:
    old: tuple | None
    new: tuple | None

    def apply(self, store, image, undo):
        if undo:
            self.old = store.change(image, self.new, self.old)
        else:
            self.new = store.change(image, self.old, self.new)


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Vision Studio  /  Annotation")
        self.resize(1180, 770)
        self.setStyleSheet("""
            QWidget {background:#161f2e; color:#e6edf7; font: 14px 'Segoe UI'}
            QPushButton {background:#27364c; border-radius:5px; padding:8px 12px}
            QPushButton:hover {background:#375071}
            QPushButton#primary {background:#12665e; font-weight:bold}
            QListWidget {background:#101826; border:0; padding:5px}
            QListWidget::item {padding:7px}
            QListWidget::item:selected {background:#304761}
            QLabel#heading {color:#70dfc6; font-weight:bold}
        """)
        self.store = None
        self.images = []
        self.index = -1
        self.history, self.future = [], []
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 12)
        top = QHBoxLayout()
        layout.addLayout(top)
        self.title = QLabel("Open a project folder to start")
        self.title.setObjectName("heading")
        top.addWidget(self.title, 1)
        self.project_button = self.button(top, "Open project", self.choose)
        self.button(top, "Undo", self.undo, "Ctrl+Z")
        self.button(top, "Redo", self.redo, "Ctrl+Y")
        self.canvas = Canvas()
        QShortcut("Escape", self, activated=self.canvas.cancel)
        self.button(top, "Fit", self.canvas.fit, "F")
        self.button(top, "Previous", lambda: self.navigate(-1), "A")
        self.button(top, "Next", lambda: self.navigate(1), "D")
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        body.addWidget(self.canvas, 1)
        panel = QWidget()
        panel.setFixedWidth(250)
        side = QVBoxLayout(panel)
        body.addWidget(panel)
        side.addWidget(QLabel("CLASSES"))
        self.labels = QListWidget()
        side.addWidget(self.labels)
        self.button(side, "+  Add class", self.add_class).setObjectName("primary")
        row = QHBoxLayout()
        side.addLayout(row)
        self.button(row, "Rename", lambda: self.edit_class("name"))
        self.button(row, "Color", lambda: self.edit_class("color"))
        self.button(row, "Remove", lambda: self.edit_class("remove"))
        side.addWidget(QLabel("BOXES"))
        self.objects = QListWidget()
        side.addWidget(self.objects)
        self.button(side, "Delete box", self.delete_box)
        QShortcut("Delete", self, activated=self.delete_selected)
        self.status = QLabel("Click two corners   ?   Esc cancels   ·   Shift + click to overlap   ·   Wheel to zoom   ·   Right drag to pan")
        layout.addWidget(self.status)
        self.canvas.need_class.connect(self.add_class)
        self.canvas.edited.connect(self.edit)
        self.labels.currentRowChanged.connect(self.activate)
        self.objects.currentRowChanged.connect(self.select_box)
        self.canvas.selected.connect(self.select_row)
        for i in range(9):
            QShortcut(str(i+1), self, activated=lambda n=i: self.pick(n))

    def button(self, layout, text, callback, key=None):
        button = QPushButton(text)
        button.clicked.connect(lambda: callback())
        layout.addWidget(button)
        if key:
            QShortcut(key, self, activated=callback)
            button.setToolTip(key)
        return button

    def warn(self, error):
        QMessageBox.warning(self, "Annotation", str(error))

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, "Open project folder")
        if path:
            self.open_project(path)

    def open_project(self, path, image_id=None):
        try:
            store = Editor(Project.open(path))
            images, missing = store.images()
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.warn(exc)
            return
        if not images:
            self.warn("No available images. Import photos or extract video frames first.")
            return
        self.store, self.images, self.missing = store, images, missing
        self.index = -1
        self.refresh_classes()
        start = next((i for i, row in enumerate(images) if row[0] == image_id), 0)
        self.navigate(start + 1)
        return True

    def navigate(self, offset):
        index = self.index + offset
        if not 0 <= index < len(self.images):
            return
        self.index = index
        self.image, filename, w, h = self.images[index]
        self.history.clear()
        self.future.clear()
        image = QImage(str(self.store.project.root / "images" / filename))
        if image.isNull() or (image.width(), image.height()) != (w, h):
            import cv2
            import numpy as np
            data = np.fromfile(self.store.project.root / "images" / filename, dtype=np.uint8)
            frame = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
            if frame is not None and frame.shape[:2] == (h, w):
                image = QImage(frame.data, w, h, frame.strides[0], QImage.Format_BGR888).copy()
            else:
                image = QImage()
        self.canvas.load(QPixmap.fromImage(image))
        self.canvas.setEnabled(not image.isNull())
        self.title.setText(f"{self.store.project.name}   /   {index+1} of {len(self.images)}   /   {filename}")
        self.reload()
        if image.isNull():
            self.warn("Unreadable image or changed dimensions. Use Next to continue.")

    def refresh_classes(self, active=None):
        self.canvas.cancel()
        self.canvas.classes = {k: (n, c) for k, n, c in self.store.classes()}
        self.class_indices = {key: i for i, key in enumerate(self.canvas.classes)}
        self.labels.clear()
        for i, (key, (name, color)) in enumerate(self.canvas.classes.items()):
            item = QListWidgetItem(f"[{self.class_indices[key]}] {name}")
            if i < 9:
                item.setToolTip(f"Shortcut: {i+1}")
            item.setForeground(QColor(color))
            self.labels.addItem(item)
        keys = list(self.canvas.classes)
        self.pick(keys.index(active) if active in keys else 0)

    def pick(self, row):
        if row < self.labels.count():
            self.labels.setCurrentRow(row)

    def activate(self, row):
        self.canvas.active = list(self.canvas.classes)[row] if row >= 0 else None

    def add_class(self):
        if not self.store:
            return
        name, ok = QInputDialog.getText(self, "New class", "Class name")
        if ok:
            self.save_class(None, name, None)

    def delete_selected(self):
        if self.labels.hasFocus():
            self.edit_class("remove")
        else:
            self.delete_box()

    def save_class(self, key, name, color):
        try:
            self.refresh_classes(self.store.set_class(key, name, color))
            self.reload()
        except (ValueError, sqlite3.Error) as exc:
            self.warn(exc)

    def edit_class(self, action):
        key = self.canvas.active
        if key is None:
            return
        name, color = self.canvas.classes[key]
        if action == "name":
            name, ok = QInputDialog.getText(self, "Rename", "Class name", text=name)
            if ok:
                self.save_class(key, name, color)
        elif action == "color":
            choice = QColorDialog.getColor(QColor(color), self)
            if choice.isValid():
                self.save_class(key, name, choice.name())
        else:
            try:
                count = self.store.class_count(key)
                target = None
                if count:
                    others = {n: k for k, (n, _) in self.canvas.classes.items() if k != key}
                    options = [f"Move boxes to {n}" for n in others] + ["Delete all associated boxes"]
                    choice, ok = QInputDialog.getItem(
                        self, "Remove class", f"{name} has {count} boxes across the project.",
                        options, 0, False)
                    if not ok:
                        return
                    if choice != options[-1]:
                        target = others[choice.removeprefix("Move boxes to ")]
                message = f"Remove class {name}?"
                if target is not None:
                    message += f"\nMove {count} boxes to {self.canvas.classes[target][0]}."
                elif count:
                    message += f"\nPermanently delete {count} boxes across the project."
                message += "\nThis clears undo history and cannot be undone."
                if QMessageBox.question(self, "Remove class", message,
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                self.store.remove_class(key, target, delete_count=count if target is None else 0)
                self.history.clear()
                self.future.clear()
                self.refresh_classes()
                self.reload()
            except (ValueError, sqlite3.Error) as exc:
                self.warn(exc)

    def reload(self):
        self.canvas.boxes = self.store.boxes(self.image)
        self.objects.clear()
        counts = {}
        for box in self.canvas.boxes:
            cls = box[1]
            counts[cls] = counts.get(cls, 0) + 1
            self.objects.addItem(f"{self.canvas.classes[cls][0]} #{counts[cls]}")
        self.canvas.selection = None
        self.canvas.viewport().update()
        self.status.setText(f"Autosave on    ·    {self.missing} missing files skipped    ·    "
                            "Click two corners   ?   Esc cancels    ·    Shift + click to overlap    ·    Wheel to zoom    ·    Right drag to pan")

    def select_row(self, key):
        self.objects.setCurrentRow(next((i for i, b in enumerate(self.canvas.boxes) if b[0] == key), -1))

    def select_box(self, row):
        self.canvas.selection = self.canvas.boxes[row][0] if row >= 0 else None
        self.canvas.viewport().update()

    def delete_box(self):
        row = self.objects.currentRow()
        if row >= 0:
            self.edit(self.canvas.boxes[row], None)

    def edit(self, old, new):
        if self.execute(BoxCommand(old, new), False):
            self.future.clear()

    def execute(self, command, undo):
        try:
            command.apply(self.store, self.image, undo)
        except (ValueError, sqlite3.Error) as exc:
            self.warn(exc)
            return False
        (self.future if undo else self.history).append(command)
        self.reload()
        current = command.old if undo else command.new
        if current:
            self.select_row(current[0])
        return True

    def undo(self):
        if self.history and self.execute(self.history[-1], True):
            self.history.pop()

    def redo(self):
        if self.future and self.execute(self.future[-1], False):
            self.future.pop()
