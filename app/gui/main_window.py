"""Desktop annotation workspace."""
import sqlite3
from dataclasses import dataclass

from PySide6.QtCore import Qt, QRectF, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QColorDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QVBoxLayout, QWidget, QComboBox,
    QTabWidget, QSizePolicy,
)

from app.core.annotations import representative_color
from app.core.editor import Editor
from app.core.tracks import TrackCommand, context
from app.core.project import Project
from app.gui.stage2_annotate import Canvas
from app.gui.stage1_collect import read_photo
from app.gui.theme import STYLE, class_swatch
from app.gui.slider import HorizontalSlider
from app.gui.disabled_help import explain
from app.gui.i18n import tr
from app.gui.auto_dialog import AutoDialog
from app.core.auto_annotate import pending_images, proposals, review


@dataclass
class BoxCommand:
    old: tuple | None
    new: tuple | None
    prediction: tuple | None = None
    first_color: str | None = None

    def apply(self, store, image, undo):
        before, after = (self.new, self.old) if undo else (self.old, self.new)
        result, self.prediction = store.change_with_origin(
            image, before, after, self.prediction, first_color=self.first_color)
        if undo:
            self.old = result
        else:
            self.new = result


class Window(QMainWindow):
    busy = Signal(bool)

    def __init__(self):
        super().__init__()
        self.auto_job = None
        self.pending = {}
        self.setWindowTitle("Vision Studio  /  Annotation")
        self.resize(1180, 770)
        self.setStyleSheet(STYLE)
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
        self.title.setTextFormat(Qt.PlainText)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.title.setObjectName("heading")
        self.auto = self.button(top, "Auto-annotate", self.auto_annotate)
        self.auto.setObjectName("primary")
        self.auto.setToolTip(tr(self, "Use a trained model to suggest boxes for review."))
        top.addWidget(self.title, 1)
        self.project_button = self.button(top, "Open project", self.choose)
        self.undo_button = self.button(top, "Undo", self.undo, "Ctrl+Z")
        self.redo_button = self.button(top, "Redo", self.redo, "Ctrl+Y")
        explain(self.undo_button, "No edits to undo on this frame.")
        explain(self.redo_button, "Undo an edit on this frame first.")
        self.update_history()
        self.canvas = Canvas()
        QShortcut("Escape", self, activated=self.canvas.cancel)
        self.button(top, "Fit", self.canvas.fit, "F")
        self.next_review = self.button(top, "Next suggestion", self.jump_pending)
        self.next_review.hide()
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        body.addWidget(self.canvas, 1)
        panel = QWidget()
        panel.setObjectName("panel")
        panel.setFixedWidth(304)
        body.setSpacing(16)
        inspector = QVBoxLayout(panel)
        inspector.setContentsMargins(8, 8, 8, 8)
        self.tabs = QTabWidget()
        inspector.addWidget(self.tabs)
        objects = QWidget()
        classes = QWidget()
        self.tabs.addTab(objects, "Boxes")
        self.tabs.addTab(classes, "Classes")
        side = QVBoxLayout(classes)
        side.setContentsMargins(12, 16, 12, 16)
        side.setSpacing(8)
        body.addWidget(panel)
        self.labels = QListWidget()
        side.addWidget(self.labels)
        self.button(side, "Add class", self.add_class).setObjectName("primary")
        row = QHBoxLayout()
        row.setSpacing(4)
        side.addLayout(row)
        self.class_actions = [
            self.button(row, "Rename", lambda: self.edit_class("name")),
            self.button(row, "Color", lambda: self.edit_class("color")),
            self.button(row, "Remove", lambda: self.edit_class("remove")),
        ]
        side = QVBoxLayout(objects)
        side.setContentsMargins(8, 12, 8, 8)
        side.setSpacing(8)
        self.active_class = QComboBox()
        self.active_class.currentIndexChanged.connect(self.labels.setCurrentRow)
        side.addWidget(self.active_class)
        self.color_hint = QLabel("Automatic color from the first box you draw. Override it under Classes.")
        self.color_hint.setObjectName("hint")
        self.color_hint.setWordWrap(True)
        self.color_hint.hide()
        side.addWidget(self.color_hint)
        self.objects = QListWidget()
        side.addWidget(self.objects)
        box_actions = QHBoxLayout()
        side.addLayout(box_actions)
        self.change_class = self.button(box_actions, "Change class", self.reclassify)
        self.remove_box = self.button(box_actions, "Delete box", self.delete_box)
        self.review_panel = QWidget()
        self.review_panel.setObjectName("review")
        decisions = QVBoxLayout(self.review_panel)
        self.review_text = QLabel()
        self.review_text.setWordWrap(True)
        decisions.addWidget(self.review_text)
        buttons = QHBoxLayout()
        decisions.addLayout(buttons)
        self.accept_box = self.button(buttons, "Accept", lambda: self.decide(True))
        self.reject_box = self.button(buttons, "Reject", lambda: self.decide(False))
        self.review_panel.hide()
        side.addWidget(self.review_panel)
        self.track_panel = QWidget()
        track_layout = QVBoxLayout(self.track_panel)
        track_layout.setContentsMargins(0, 0, 0, 0)
        self.track_choice = QComboBox()
        track_layout.addWidget(self.track_choice)
        actions = QHBoxLayout()
        track_layout.addLayout(actions)
        self.keyframe = self.button(actions, tr(self, "Set keyframe"), self.link_box)
        self.outside = self.button(actions, tr(self, "Outside"), self.mark_outside)
        self.track_choice.currentIndexChanged.connect(self.update_track_actions)
        self.track_panel.hide()
        side.addWidget(self.track_panel)
        self.members = {}
        self.outside_tracks = set()
        QShortcut("Delete", self, activated=self.delete_selected)
        timeline = QHBoxLayout()
        layout.addLayout(timeline)
        self.previous = self.button(timeline, "Previous", lambda: self.navigate(-1), "A")
        self.timeline = HorizontalSlider()
        self.timeline.setTracking(False)
        self.timeline.valueChanged.connect(lambda value: self.navigate(value - self.index))
        timeline.addWidget(self.timeline, 1)
        self.frame_number = QLabel()
        timeline.addWidget(self.frame_number)
        self.forward = self.button(timeline, "Next", lambda: self.navigate(1), "D")
        self.status = QLabel()
        self.status.setObjectName("hint")
        self.status.setWordWrap(True)
        gestures = QLabel(tr(self, "Scroll to pan · Ctrl + scroll to zoom · Shift + scroll horizontally"))
        gestures.setWordWrap(True)
        gestures.setObjectName("hint")
        side.addWidget(gestures)
        layout.addWidget(self.status)
        self.canvas.need_class.connect(self.add_class)
        self.canvas.edited.connect(self.edit)
        self.labels.currentRowChanged.connect(self.activate)
        self.objects.currentRowChanged.connect(self.select_box)
        self.canvas.selected.connect(self.select_row)
        for i in range(9):
            QShortcut(str(i+1), self, activated=lambda n=i: self.pick(n))

    def auto_annotate(self):
        if not self.store or self.auto_job:
            return
        self.canvas.cancel()
        try:
            dialog = AutoDialog(self, self.store.project, self.image)
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.warn(exc)
            return
        self.auto_job = dialog.process
        self.auto_dialog = dialog
        self.busy.emit(True)
        try:
            dialog.exec()
            added = dialog.count
        finally:
            self.auto_job = self.auto_dialog = None
            dialog.deleteLater()
            self.busy.emit(False)
        self.reload()
        if added and self.pending:
            self.tabs.setCurrentIndex(0)
            if self.image not in self.pending:
                self.jump_pending()

    def stop_auto(self):
        self.auto_dialog.reject()

    def jump_pending(self):
        for offset in range(1, len(self.images) + 1):
            target = (self.index + offset) % len(self.images)
            if self.images[target][0] in self.pending:
                self.navigate(target - self.index)
                self.tabs.setCurrentIndex(0)
                return

    def decide(self, accept, coords=None):
        key = self.canvas.selection
        suggestion = -key if key is not None and key < 0 else None
        try:
            review(self.store, self.image, accept, suggestion, coords)
        except (ValueError, sqlite3.Error) as exc:
            self.warn(exc)
            return
        self.future.clear()
        self.refresh_classes(self.canvas.active)
        self.reload()

    def button(self, layout, text, callback, key=None):
        button = QPushButton(text)
        button.clicked.connect(lambda: callback())
        layout.addWidget(button)
        if key:
            QShortcut(key, self, activated=callback)
            button.setToolTip(key)
        return button

    def warn(self, error):
        QMessageBox.warning(self, tr(self, "Annotation"), tr(self, str(error)))

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, tr(self, "Open project folder"))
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
        same_project = self.store and self.store.project.root == store.project.root
        if same_project and image_id is None and self.index >= 0:
            image_id = self.image
        self.store, self.images, self.missing = store, images, missing
        with QSignalBlocker(self.timeline):
            self.timeline.setRange(0, len(images) - 1)
        self.track_choice.clear()
        self.index = -1
        self.refresh_classes(self.canvas.active if same_project else None)
        self.tabs.setCurrentIndex(0 if self.canvas.classes else 1)
        start = next((i for i, row in enumerate(images) if row[0] == image_id), 0)
        self.navigate(start + 1)
        if self.image in self.pending:
            self.tabs.setCurrentIndex(0)
        return True

    def navigate(self, offset):
        index = self.index + offset
        if not 0 <= index < len(self.images):
            return
        self.index = index
        self.image, filename, w, h = self.images[index]
        self.history.clear()
        self.future.clear()
        image = read_photo(self.store.project.root / "images" / filename)
        readable = not image.isNull() and (image.width(), image.height()) == (w, h)
        explain(self.previous, "Already at the first frame.")
        explain(self.forward, "Already at the last frame.")
        self.canvas.load(QPixmap.fromImage(image) if readable else QPixmap())
        for widget in (self.canvas, self.objects, self.review_panel, self.track_panel):
            explain(widget, "Cannot read this image. Restore the original file or choose another frame.")
            widget.setEnabled(readable)
        self.title.setText(filename)
        self.title.setToolTip(filename)
        self.previous.setEnabled(index > 0)
        self.forward.setEnabled(index + 1 < len(self.images))
        with QSignalBlocker(self.timeline):
            self.timeline.setValue(index)
        self.reload()

    def refresh_classes(self, active=None):
        self.canvas.cancel()
        self.pending_colors = self.store.pending_colors()
        self.canvas.classes = {k: (n, c) for k, n, c in self.store.classes()}
        self.class_indices = {key: i for i, key in enumerate(self.canvas.classes)}
        self.labels.clear()
        with QSignalBlocker(self.active_class):
            self.active_class.clear()
            self.active_class.addItems([name for name, _ in self.canvas.classes.values()])
        for i, (key, (name, color)) in enumerate(self.canvas.classes.items()):
            item = QListWidgetItem(f"[{self.class_indices[key]}] {name}")
            if i < 9:
                item.setToolTip(tr(self, "Shortcut: {0}", i+1))
            icon = class_swatch(color)
            item.setIcon(icon)
            self.active_class.setItemIcon(i, icon)
            self.labels.addItem(item)
        keys = list(self.canvas.classes)
        if keys:
            self.pick(keys.index(active) if active in keys else 0)
        else:
            self.activate(-1)

    def pick(self, row):
        if row < self.labels.count():
            self.labels.setCurrentRow(row)

    def activate(self, row):
        for action in self.class_actions:
            explain(action, "Add or select a class first.")
            action.setEnabled(row >= 0)
        self.canvas.active = list(self.canvas.classes)[row] if row >= 0 else None
        self.color_hint.setVisible(self.canvas.active in self.pending_colors)
        with QSignalBlocker(self.active_class):
            self.active_class.setCurrentIndex(row)

    def add_class(self):
        if not self.store:
            return
        name, ok = QInputDialog.getText(self, tr(self, "New class"), tr(self, "Class name"))
        if ok:
            self.save_class(None, name, None)
            if self.canvas.classes:
                self.tabs.setCurrentIndex(0)

    def delete_selected(self):
        if self.labels.hasFocus():
            self.edit_class("remove")
        else:
            self.delete_box()

    def save_class(self, key, name, color):
        try:
            self.refresh_classes(self.store.set_class(key, name, color))
            self.reload()
        except sqlite3.IntegrityError as exc:
            self.warn("A class with this name already exists." if "classes.name" in str(exc) else exc)
        except (ValueError, sqlite3.Error) as exc:
            self.warn(exc)

    def edit_class(self, action):
        key = self.canvas.active
        if key is None:
            return
        name, color = self.canvas.classes[key]
        if action == "name":
            name, ok = QInputDialog.getText(self, tr(self, "Rename"), tr(self, "Class name"), text=name)
            if ok:
                self.save_class(key, name, None)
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
                    targets = {tr(self, "Move boxes to {0}", n): k for n, k in others.items()}
                    options = [*targets, tr(self, "Delete all associated boxes")]
                    choice, ok = QInputDialog.getItem(
                        self, tr(self, "Remove class"), tr(self, "{0} has {1} boxes across the project.", name, count),
                        options, 0, False)
                    if not ok:
                        return
                    if choice != options[-1]:
                        target = targets[choice]
                message = tr(self, "Remove class {0}?", name)
                if target is not None:
                    message += "\n" + tr(self, "Move {0} boxes to {1}.", count, self.canvas.classes[target][0])
                elif count:
                    message += "\n" + tr(self, "Permanently delete {0} boxes across the project.", count)
                message += "\n" + tr(self, "This clears undo history and cannot be undone.")
                if QMessageBox.question(self, tr(self, "Remove class"), message,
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
        self.canvas.cancel()
        self.update_history()
        self.canvas.boxes = self.store.boxes(self.image)
        self.pending = pending_images(self.store)
        self.next_review.setVisible(any(i != self.image for i in self.pending))
        self.review_panel.setVisible(self.image in self.pending)
        self.canvas.suggestions = {}
        for key, name, score, *coords in proposals(self.store, self.image):
            self.canvas.suggestions[-key] = (name, score)
            self.canvas.boxes.append((-key, -key, *coords))
        self.objects.clear()
        index, tracks = context(self.store, self.image)
        self.track_panel.setVisible(index is not None)
        active = self.track_choice.currentData()
        self.track_choice.clear()
        self.track_choice.addItem(tr(self, "New track"), None)
        self.members = {}
        self.outside_tracks = {t for t, _, _, origin in tracks if origin == "outside"}
        for track, cls, key, origin in tracks:
            name = tr(self, "Track {0} · {1}").format(track, self.canvas.classes[cls][0])
            if origin == "outside":
                name += tr(self, " · outside")
            self.track_choice.addItem(name, track)
            if active == track:
                self.track_choice.setCurrentIndex(self.track_choice.count() - 1)
            if key is not None:
                self.members[key] = (track, origin)
        self.canvas.interpolated = {k for k, (_, origin) in self.members.items() if origin == "interp"}
        counts = {}
        for box in self.canvas.boxes:
            if box[0] < 0:
                name, score = self.canvas.suggestions[box[0]]
                self.objects.addItem(tr(self, "{0} · {1:.0%} · review", name, score))
                continue
            cls = box[1]
            counts[cls] = counts.get(cls, 0) + 1
            label = f"{self.canvas.classes[cls][0]} #{counts[cls]}"
            if box[0] in self.members:
                track, origin = self.members[box[0]]
                kind = tr(self, "key") if origin == "keyframe" else tr(self, "interp")
                label += tr(self, " · T{0} · {1}").format(track, kind)
            self.objects.addItem(QListWidgetItem(self.active_class.itemIcon(self.class_indices[cls]), label))
        self.canvas.selection = None
        self.canvas.viewport().update()
        hints = [tr(self, "Autosave on")]
        if self.missing:
            hints.append(tr(self, "{0} missing files skipped", self.missing))
        if index is not None:
            hints.append(tr(self, "Source frame {0}", index))
        if self.image in self.pending:
            hints.append(tr(self, "Review dashed boxes. Editing a suggestion accepts it."))
        else:
            hints.append(tr(self, "Click two opposite corners to draw a box" if self.canvas.classes
                            else "Add a class, then draw a box around an object"))
        self.status.setText("   ·   ".join(hints))
        if not self.canvas.isEnabled():
            self.canvas.boxes.clear()
            self.objects.clear()
            self.review_panel.hide()
            self.track_panel.hide()
            self.status.setText(tr(self, "Cannot read this image. Restore the original file or choose another frame."))
        self.frame_number.setText(tr(self, "Frame {0} of {1}", self.index + 1, len(self.images)))
        self.update_track_actions()

    def translate_view(self, visible=True):
        self.tabs.setTabText(0, tr(self, "Boxes"))
        for i in range(min(9, self.labels.count())):
            self.labels.item(i).setToolTip(tr(self, "Shortcut: {0}", i+1))
        self.tabs.setTabText(1, tr(self, "Classes"))
        self.active_class.setPlaceholderText(tr(self, "Choose a class"))
        if visible and self.store and self.index >= 0:
            self.title.setText(self.images[self.index][1])
            key = self.canvas.selection
            self.reload()
            self.select_row(key)

    def update_track_actions(self):
        key = self.canvas.selection
        suggestion = key is not None and key < 0
        editable = self.canvas.isEnabled() and key is not None and not suggestion
        reason = None
        if not self.canvas.isEnabled():
            reason = "Cannot read this image. Restore the original file or choose another frame."
        elif suggestion:
            reason = "Accept the suggestion first or select an existing box."
        elif key is None:
            reason = "Select a box on this frame."
        explain(self.keyframe, reason)
        explain(self.remove_box, "Use Reject to remove a suggestion." if suggestion else reason)
        explain(self.change_class, reason,
                "Track boxes cannot be reclassified individually." if key in self.members else None,
                "Add another class first." if len(self.canvas.classes) < 2 else None)
        explain(self.outside, "Select an existing track or set a keyframe first.")
        self.keyframe.setEnabled(editable)
        self.remove_box.setEnabled(editable)
        self.change_class.setEnabled(editable and key not in self.members and len(self.canvas.classes) > 1)
        self.accept_box.setText(tr(self, "Accept" if suggestion else "Accept all"))
        self.reject_box.setText(tr(self, "Reject" if suggestion else "Reject all"))
        self.review_text.setText(tr(self, "Selected suggestion") if suggestion else
                                 tr(self, "Suggestions on this frame: {0}", len(self.canvas.suggestions)))
        track = self.track_choice.currentData()
        self.outside.setEnabled(track is not None)
        self.outside.setText(tr(self, "Clear outside") if track in self.outside_tracks else tr(self, "Outside"))

    def link_box(self):
        row = self.objects.currentRow()
        if row < 0:
            return
        box = self.canvas.boxes[row]
        command = TrackCommand(self.track_choice.currentData(), box, box)
        self.execute(command, False)

    def mark_outside(self):
        track = self.track_choice.currentData()
        action = "clear_outside" if track in self.outside_tracks else "outside"
        if track:
            self.execute(TrackCommand(track, None, None, action), False)

    def select_row(self, key):
        self.objects.setCurrentRow(next((i for i, b in enumerate(self.canvas.boxes) if b[0] == key), -1))

    def select_box(self, row):
        self.canvas.selection = self.canvas.boxes[row][0] if row >= 0 else None
        if self.canvas.selection in self.members:
            track, _ = self.members[self.canvas.selection]
            self.track_choice.setCurrentIndex(self.track_choice.findData(track))
        self.update_track_actions()
        self.canvas.viewport().update()

    def reclassify(self):
        row = self.objects.currentRow()
        if row < 0 or not self.change_class.isEnabled():
            return
        box = self.canvas.boxes[row]
        options = {name: key for key, (name, _) in self.canvas.classes.items() if key != box[1]}
        name, ok = QInputDialog.getItem(self, tr(self, "Change class"), tr(self, "Choose a class"),
                                        list(options), 0, False)
        if ok:
            self.edit(box, (box[0], options[name], *box[2:]))

    def delete_box(self):
        row = self.objects.currentRow()
        if row >= 0 and self.canvas.isEnabled():
            self.edit(self.canvas.boxes[row], None)

    def sample_color(self, box):
        """Sample the oriented source pixmap without overlays or viewport scaling."""
        import numpy as np

        _, _, left, top, right, bottom = box
        source = QRectF(left, top, right - left, bottom - top)
        if min(source.width(), source.height()) < 5 or not self.canvas.sceneRect().contains(source):
            return None
        # Nearest-neighbor sampling keeps discrete hues and bounds work for large frames.
        sample = QImage(64, 64, QImage.Format_RGB888)
        sample.fill(Qt.black)
        with QPainter(sample) as painter:
            painter.drawPixmap(QRectF(sample.rect()), self.canvas.source_item.pixmap(), source)
        return representative_color(np.frombuffer(sample.constBits(), np.uint8).reshape(64, 64, 3))

    def edit(self, old, new):
        if old and old[0] < 0:
            self.canvas.selection = old[0]
            self.decide(new is not None, new[2:] if new else None)
            return
        command = BoxCommand(old, new)
        if old is None and new and new[1] in self.pending_colors:
            command.first_color = self.sample_color(new)
        if old and old[0] in self.members:
            track, origin = self.members[old[0]]
            if new is None and origin == "interp":
                command = TrackCommand(track, old, None, "outside")
            else:
                command = TrackCommand(track, old, new, "edit")
        self.execute(command, False)

    def update_history(self):
        self.undo_button.setEnabled(bool(self.history))
        self.redo_button.setEnabled(bool(self.future))

    def execute(self, command, undo, *, replay=False):
        try:
            command.apply(self.store, self.image, undo)
        except (ValueError, sqlite3.Error) as exc:
            self.warn(exc)
            return False
        if replay:
            (self.history if undo else self.future).pop()
        else:
            self.future.clear()
        (self.future if undo else self.history).append(command)
        if (not replay and isinstance(command, BoxCommand) and command.old is None
                and command.new[1] in self.pending_colors):
            self.refresh_classes(self.canvas.active)
        self.reload()
        current = command.old if undo else command.new
        if current:
            self.select_row(current[0])
        return True

    def undo(self):
        if self.history:
            self.execute(self.history[-1], True, replay=True)

    def redo(self):
        if self.future:
            self.execute(self.future[-1], False, replay=True)
