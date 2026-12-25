"""Shared desktop navigation and project collection."""
import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QProcess, QEvent, QRect, QPoint, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QProgressBar, QPushButton, QSlider,
    QStackedWidget, QVBoxLayout, QWidget, QApplication, QStyle, QScrollArea, QSizePolicy,
)

from app.core.collection import delete_images, gallery
from app.core.auto_annotate import pending_images
from app.core.editor import Editor
from app.core.project import Project
from app.gui.main_window import Window
from app.gui.window_frame import BrandLabel, CustomTitleWindow
from app.gui.theme import FrameDelegate, STYLE, LIGHT, viewfinder, window_icon, app_icon
from app.gui.i18n import Bindings, tr, say, quantity
from app.gui.export_page import ExportPage
from app.gui.training import TrainingPage
from app.gui.detection import DetectionPage
from app.gui.stage1_collect import ImportJob, Preview, Thumbnails


def fit_to_screen(rect, available):
    """Keep the complete client area inside one monitor, including negative origins."""
    result = QRect(rect.topLeft(), rect.size().boundedTo(available.size()))
    result.moveLeft(max(available.left(), min(rect.x(), available.right() - result.width() + 1)))
    result.moveTop(max(available.top(), min(rect.y(), available.bottom() - result.height() + 1)))
    return result


class Pages(QStackedWidget):
    def minimumSizeHint(self):
        page = self.currentWidget()
        return page.minimumSizeHint().expandedTo(page.minimumSize()) if page else QSize()


class Workspace(CustomTitleWindow):
    def __init__(self, settings=None):
        super().__init__()
        self._window_drag_offset = None
        self._resize_drag = None
        self._resize_margin = 7
        self.settings = settings
        self.set_initial_size(QSize(1320, 840).boundedTo(self.screen().availableGeometry().size() * 0.92))
        self.setWindowTitle("Vision Studio")
        if self.windowIcon().isNull():
            self.setWindowIcon(app_icon())
        self.store = self.job = self.thumbs = None
        self.generation = 0
        self.items = {}
        self.pending = {}
        self.editor = Window()
        self.editor.setStyleSheet("")
        self.setStyleSheet(STYLE)
        root = QWidget()
        self.setCentralWidget(root)
        shell = QVBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.header = QWidget()
        self.header.setObjectName("header")
        bar = QHBoxLayout(self.header)
        bar.setContentsMargins(16, 12, 16, 12)
        bar.setSpacing(8)
        self.header_mark = QLabel()
        bar.addWidget(self.header_mark)
        brand = BrandLabel("Vision Studio")
        brand.setObjectName("brand")
        bar.addWidget(brand)
        bar.addSpacing(8)
        self.project_name = QLabel()
        self.project_name.setTextFormat(Qt.PlainText)
        self.project_name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.project_name, 1)
        self.appearance = QComboBox()
        self.appearance.addItem("Graphite", "graphite")
        self.appearance.addItem("Light", "light")
        bar.addWidget(self.appearance)
        self.language = QComboBox()
        self.language.addItem("English", "en")
        self.language.addItem("Қазақша", "kk")
        self.language.setObjectName("language")
        bar.addWidget(self.language)
        for label in (self.header_mark, brand, self.project_name):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.minimize_button = self.window_button(self.showMinimized)
        self.maximize_button = self.window_button(self.toggle_maximized)
        self.close_button = self.window_button(self.close)
        self.close_button.setObjectName("closeWindow")
        bar.addWidget(self.minimize_button)
        bar.addWidget(self.maximize_button)
        bar.addWidget(self.close_button)
        shell.addWidget(self.header)
        body = QHBoxLayout()
        body.setSpacing(0)
        shell.addLayout(body, 1)
        self.sidebar = QWidget()
        self.sidebar.setObjectName("rail")
        self.sidebar.setFixedWidth(176)
        nav = QVBoxLayout(self.sidebar)
        nav.setContentsMargins(12, 24, 12, 16)
        nav.setSpacing(4)
        body.addWidget(self.sidebar)
        self.collect = self.button(nav, "Collection", self.show_collection)
        self.annotate = self.button(nav, "Annotation", self.show_editor)
        self.export_button = self.button(nav, "Export", self.show_export)
        self.train_button = self.button(nav, "Training", self.show_training)
        self.detect_button = self.button(nav, "Detection", self.show_detection)
        self.export_button.setEnabled(False)
        for button in (self.collect, self.annotate, self.export_button, self.train_button, self.detect_button):
            button.setObjectName("stage")
            button.setCheckable(True)
        self.collect.setChecked(True)
        self.annotate.setEnabled(False)
        nav.addStretch()
        project_actions = QWidget()
        project_actions.setObjectName("projectActions")
        action_layout = QVBoxLayout(project_actions)
        action_layout.setContentsMargins(8, 8, 8, 8)
        action_layout.setSpacing(8)
        self.button(action_layout, tr(self, "New project"), self.create)
        self.button(action_layout, tr(self, "Open project"), self.choose)
        nav.addWidget(project_actions)
        self.stack = Pages()
        scroll = QScrollArea()
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.stack)
        body.addWidget(scroll, 1)
        self.stack.currentChanged.connect(self.stack.updateGeometry)
        self.page = QWidget()
        self.stack.addWidget(self.page)
        self.stack.addWidget(self.editor)
        self.export_page = ExportPage()
        self.export_page.busy.connect(self.set_busy)
        self.stack.addWidget(self.export_page)
        self.training = TrainingPage()
        self.training.busy.connect(self.set_busy)
        self.stack.addWidget(self.training)
        self.detection = DetectionPage()
        self.detection.busy.connect(self.set_busy)
        self.stack.addWidget(self.detection)
        self.stack.currentChanged.connect(self.update_stage)
        self.editor.project_button.hide()
        self.editor.busy.connect(self.set_busy)
        layout = QVBoxLayout(self.page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        heading = QLabel("Image collection")
        heading.setObjectName("title")
        layout.addWidget(heading)
        self.controls = QWidget()
        layout.addWidget(self.controls)
        controls = QVBoxLayout(self.controls)
        controls.setContentsMargins(0, 0, 0, 0)
        actions = QHBoxLayout()
        controls.addLayout(actions)
        self.button(actions, "Import images", self.files).setObjectName("primary")
        self.button(actions, "Import folder", self.folder)
        self.button(actions, "Open video", self.video)
        actions.addStretch()
        actions.setSpacing(8)
        self.preview = Preview()
        controls.addWidget(self.preview)
        self.preview.extract.clicked.connect(self.extract)
        info = QHBoxLayout()
        layout.addLayout(info)
        self.message = QLabel()
        self.message.setObjectName("hint")
        self.preview.warning.connect(self.message.setText)
        self.message.setWordWrap(True)
        info.addWidget(self.message, 1)
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(250)
        info.addWidget(self.progress)
        self.cancel = self.button(info, "Cancel", self.interrupt)
        self.progress.hide()
        self.cancel.hide()
        tools = QHBoxLayout()
        layout.addLayout(tools)
        self.count = QLabel("0 images")
        tools.addWidget(self.count, 1)
        self.filter = QComboBox()
        self.filter.addItems(["All images", "Annotated", "Unannotated", "Needs review"])
        self.filter.currentIndexChanged.connect(self.filter_items)
        tools.addWidget(self.filter)
        self.size_control = QSlider(Qt.Horizontal)
        self.size_control.setRange(90, 240)
        self.size_control.setValue(156)
        self.size_control.valueChanged.connect(self.resize_icons)
        self.remove = self.button(tools, "Delete selected", self.delete)
        self.grid = QListWidget()
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setAcceptDrops(False)
        self.grid.viewport().setAcceptDrops(False)
        self.grid.setDragEnabled(False)
        self.grid.setSpacing(8)
        self.grid.setItemDelegate(FrameDelegate(self.grid))
        self.resize_icons(156)
        self.grid.itemDoubleClicked.connect(self.show_editor)
        self.grid.itemSelectionChanged.connect(self.selection_changed)
        layout.addWidget(self.grid, 1)
        self.empty = QLabel(self.grid.viewport())
        self.empty.setObjectName("hint")
        self.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.empty.setAlignment(Qt.AlignCenter)
        overlay = QVBoxLayout(self.grid.viewport())
        overlay.addWidget(self.empty)

        self.start_page = QWidget()
        welcome = QHBoxLayout(self.start_page)
        welcome.setContentsMargins(48, 32, 48, 32)
        welcome.setSpacing(64)
        welcome.addStretch()
        intro = QVBoxLayout()
        intro.setSpacing(16)
        intro.addStretch()
        mark = QLabel()
        intro.addWidget(mark)
        title = QLabel("Vision Studio")
        title.setObjectName("launchTitle")
        intro.addWidget(title)
        description = QLabel(tr(self, "Label frames, train a model and detect objects\nin live video"))
        description.setObjectName("intro")
        intro.addWidget(description)
        intro.addSpacing(12)
        choices = QHBoxLayout()
        choices.setSpacing(12)
        self.button(choices, tr(self, "New project"), self.create).setObjectName("primary")
        self.button(choices, tr(self, "Open project"), self.choose)
        choices.addStretch()
        intro.addLayout(choices)
        intro.addStretch()
        welcome.addLayout(intro)
        guide = QWidget()
        guide.setObjectName("panel")
        guide.setMinimumWidth(400)
        steps = QVBoxLayout(guide)
        steps.setContentsMargins(28, 24, 28, 24)
        steps.setSpacing(0)
        for number, (stage, detail) in enumerate((
            (tr(self, "Collection"), tr(self, "Import photos or extract video frames")),
            (tr(self, "Annotation"), tr(self, "Draw boxes and assign classes")),
            (tr(self, "Export"), tr(self, "Split and save a training dataset")),
            (tr(self, "Training"), tr(self, "Track loss and mAP by epoch")),
            (tr(self, "Detection"), tr(self, "Run a model on video or a camera")),
        ), 1):
            row = QHBoxLayout()
            row.setSpacing(16)
            index = QLabel(f"{number:02}")
            index.setObjectName("step")
            row.addWidget(index)
            labels = QVBoxLayout()
            labels.setContentsMargins(0, 12, 0, 12)
            labels.setSpacing(4)
            name = QLabel(stage)
            name.setObjectName("heading")
            labels.addWidget(name)
            hint = QLabel(detail)
            hint.setWordWrap(True)
            hint.setObjectName("hint")
            labels.addWidget(hint)
            row.addLayout(labels, 1)
            steps.addLayout(row)
        welcome.addWidget(guide, 0, Qt.AlignVCenter)
        welcome.addStretch()
        QApplication.instance().installEventFilter(self)
        self.stack.addWidget(self.start_page)
        self.stack.setCurrentWidget(self.start_page)
        self.sidebar.hide()
        self.controls.setEnabled(False)
        self.remove.setEnabled(False)
        self.setAcceptDrops(True)
        self.launch_mark = mark
        self.bindings = Bindings(self)
        if settings is not None:
            self.language.setCurrentIndex(int(settings.value("language") == "kk"))
            self.appearance.setCurrentIndex(int(settings.value("theme") == "light"))
        self.apply_preferences()
        self.appearance.currentIndexChanged.connect(self.apply_preferences)
        self.language.currentIndexChanged.connect(self.apply_preferences)

    def apply_preferences(self, index=None):
        code = self.language.currentData()
        light = self.appearance.currentData() == "light"
        if self.property("light") != light:
            self.setProperty("light", light)
            self.setStyleSheet(LIGHT if light else STYLE)
            self.update_window_icons()
            mark = viewfinder(light)
            self.header_mark.setPixmap(mark.scaledToWidth(32, Qt.SmoothTransformation))
            self.launch_mark.setPixmap(mark.scaledToWidth(60, Qt.SmoothTransformation))
        if self.property("uiLanguage") != code:
            self.setProperty("uiLanguage", code)
            self.bindings.apply()
            for combo, names in ((self.appearance, ("Graphite", "Light")),
                                 (self.filter, ("All images", "Annotated", "Unannotated", "Needs review")),
                                 (self.detection.kind, ("Video file", "Camera", "RTSP stream"))):
                for i, name in enumerate(names):
                    combo.setItemText(i, tr(self, name))
            for widget, name in ((self.appearance, "Theme"), (self.language, "Language"),
                                 (self.minimize_button, "Minimize"), (self.close_button, "Close"),
                                 (self.maximize_button, "Restore" if self._is_expanded() else "Maximize")):
                widget.setToolTip(tr(self, name))
                widget.setAccessibleName(tr(self, name))
            for label in self.findChildren(QLabel):
                if hasattr(label, "ui_message") and label.text():
                    source, values = label.ui_message
                    say(label, source, *values)
            self.preview.step.setSuffix(tr(self, " seconds"))
            self.preview.play.setText(tr(self, "Pause" if self.preview.timer.isActive() else "Play range"))
            self.preview.estimate()
            self.training.update_view()
            self.training.translate_device()
            self.detection.camera.setPrefix(tr(self, "Camera index  "))
            self.detection.toggle(self.detection.expand.isChecked())
            self.export_page.describe()
            if self.store:
                self.describe_gallery()
            self.editor.translate_view(self.stack.currentWidget() is self.editor)
        if self.settings is not None and index is not None:
            self.settings.setValue("language", code)
            self.settings.setValue("theme", self.appearance.currentData())
            self.settings.sync()

    def set_busy(self, busy):
        self.sidebar.setDisabled(busy)
        self.language.setDisabled(busy)

    def _resize_edges_at(self, point):
        rect = self.geometry()
        if not rect.contains(point):
            return Qt.Edges()
        margin = self._resize_margin
        edges = Qt.Edges()
        if point.x() <= rect.left() + margin:
            edges |= Qt.LeftEdge
        elif point.x() >= rect.right() - margin:
            edges |= Qt.RightEdge
        if point.y() <= rect.top() + margin:
            edges |= Qt.TopEdge
        elif point.y() >= rect.bottom() - margin:
            edges |= Qt.BottomEdge
        return edges

    def _end_window_drag(self):
        self._window_drag_offset = None
        if self._resize_drag is not None:
            self._resize_drag = None
            self.unsetCursor()

    def _resize_window(self, point):
        edges, origin, rect = self._resize_drag
        delta = point - origin
        if self._is_expanded():
            if delta.manhattanLength() < QApplication.startDragDistance():
                return
            self.showNormal()
        bounds = QRect(rect)
        if edges & Qt.LeftEdge:
            bounds.setLeft(min(rect.left() + delta.x(), rect.right() - self.minimumWidth() + 1))
        if edges & Qt.RightEdge:
            bounds.setWidth(max(self.minimumWidth(), rect.width() + delta.x()))
        if edges & Qt.TopEdge:
            bounds.setTop(min(rect.top() + delta.y(), rect.bottom() - self.minimumHeight() + 1))
        if edges & Qt.BottomEdge:
            bounds.setHeight(max(self.minimumHeight(), rect.height() + delta.y()))
        self.setGeometry(fit_to_screen(bounds, self.screen().availableGeometry()))

    def _move_window(self, point):
        if self._is_expanded():
            origin = self.geometry().topLeft() + self._window_drag_offset
            if (point - origin).manhattanLength() >= QApplication.startDragDistance():
                self.restore_window(point)
                # Continue this same drag in the window manager so Snap can take over.
                handle = self.windowHandle()
                if handle and handle.startSystemMove():
                    self._window_drag_offset = None
            return
        screen = QApplication.screenAt(point) or self.screen()
        target = QRect(point - self._window_drag_offset, self.size())
        self.setGeometry(fit_to_screen(target, screen.availableGeometry()))

    def _update_resize_cursor(self, edges):
        if edges in (Qt.LeftEdge | Qt.TopEdge, Qt.RightEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeFDiagCursor)
        elif edges in (Qt.RightEdge | Qt.TopEdge, Qt.LeftEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeBDiagCursor)
        elif edges & (Qt.LeftEdge | Qt.RightEdge):
            self.setCursor(Qt.SizeHorCursor)
        elif edges & (Qt.TopEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeVerCursor)
        elif self.cursor().shape() in (Qt.SizeFDiagCursor, Qt.SizeBDiagCursor,
                                       Qt.SizeHorCursor, Qt.SizeVerCursor):
            self.unsetCursor()

    def _handle_window_mouse(self, watched, event):
        point = event.globalPosition().toPoint()
        if event.type() == QEvent.MouseMove:
            if not event.buttons() & Qt.LeftButton:
                self._end_window_drag()
                self._update_resize_cursor(self._resize_edges_at(point))
            elif self._window_drag_offset is not None:
                self._move_window(point)
                return True
            elif self._resize_drag is not None:
                self._resize_window(point)
                return True
            return False

        if event.button() != Qt.LeftButton:
            return False
        # Restoring can change the mouse grab and lose the previous release.
        self._end_window_drag()
        if event.type() == QEvent.MouseButtonDblClick:
            if watched is self.header:
                self.toggle_maximized()
                return True
            return False
        handle = self.windowHandle()
        edges = self._resize_edges_at(point)
        if edges:
            if self._is_expanded() or not handle or not handle.startSystemResize(edges):
                self._resize_drag = (edges, point, self.geometry())
            return True
        if watched is self.header:
            if self._is_expanded() or not handle or not handle.startSystemMove():
                self._window_drag_offset = point - self.geometry().topLeft()
            return True
        return False

    def window_button(self, callback):
        button = QPushButton()
        button.setObjectName("windowButton")
        button.setFixedSize(32, 28)
        button.setIconSize(QSize(16, 16))
        button.clicked.connect(callback)
        return button

    def _is_expanded(self):
        # Qt can also report full screen when the work area fills the monitor.
        return self.isMaximized() or self.isFullScreen()

    def toggle_maximized(self):
        if self._is_expanded():
            self.restore_window()
        else:
            self.showMaximized()

    def restore_window(self, point=None):
        screen = (QApplication.screenAt(point) if point is not None else None) or self.screen()
        available = screen.availableGeometry()
        expanded_width = self.width()
        offset = self._window_drag_offset
        saved = self.restore_geometry()
        size = saved.size() if saved.isValid() else QSize(1320, 840)
        if size.width() >= available.width() or size.height() >= available.height():
            size = size.boundedTo(available.size() * 0.92)
        size = size.expandedTo(self.minimumSize())
        target = QRect(saved.topLeft(), size)
        if point is not None:
            x = round(offset.x() * size.width() / expanded_width)
            self._window_drag_offset = QPoint(x, offset.y())
            target.moveTopLeft(point - self._window_drag_offset)
        elif not available.intersects(target):
            target.moveCenter(available.center())
        self.setGeometry(fit_to_screen(target, available))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and hasattr(self, "close_button"):
            self.update_window_icons()
            if (event.oldState() & (Qt.WindowMaximized | Qt.WindowFullScreen)
                    and not self._is_expanded() and self._window_drag_offset is None
                    and self._resize_drag is None):
                QTimer.singleShot(0, self.ensure_visible)

    def ensure_visible(self):
        if self.isVisible() and not (self._is_expanded() or self.isMinimized()):
            self.setGeometry(fit_to_screen(self.geometry(), self.screen().availableGeometry()))

    def update_window_icons(self):
        light = self.property("light")
        self.minimize_button.setIcon(window_icon(QStyle.SP_TitleBarMinButton, light))
        self.close_button.setIcon(window_icon(QStyle.SP_TitleBarCloseButton, light))
        icon = QStyle.SP_TitleBarNormalButton if self._is_expanded() else QStyle.SP_TitleBarMaxButton
        self.maximize_button.setIcon(window_icon(icon, light))
        caption = tr(self, "Restore" if self._is_expanded() else "Maximize")
        self.maximize_button.setToolTip(caption)
        self.maximize_button.setAccessibleName(caption)

    @staticmethod
    def button(layout, text, callback):
        button = QPushButton(text)
        button.clicked.connect(lambda: callback())
        layout.addWidget(button)
        return button

    def create(self):
        path, _ = QFileDialog.getSaveFileName(self, tr(self, "Create a new project folder"),
                                              "NewProject", options=QFileDialog.DontConfirmOverwrite)
        if path:
            self.open_project(path, create=True)

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, tr(self, "Open project folder"))
        if path:
            self.open_project(path)

    def startup(self, path=None):
        if path is not None:
            self.open_project(path)
        elif self.settings is not None:
            previous = self.settings.value("lastProject", "", type=str)
            if previous:
                self.open_project(previous, restoring=True)

    def open_project(self, path, create=False, *, restoring=False):
        if self.job:
            return
        try:
            project = Project.create(path) if create else Project.open(path)
        except (ValueError, OSError, sqlite3.Error) as exc:
            if not restoring:
                QMessageBox.warning(self, tr(self, "Project"), tr(self, str(exc)))
            return
        self.preview.reset()
        self.store = Editor(project)
        self.sidebar.show()
        self.export_button.setEnabled(True)
        self.project_name.setText(project.name)
        self.controls.setEnabled(True)
        self.filter.setCurrentIndex(0)
        say(self.message, "Import photos or open a video. Double-click a thumbnail to annotate.")
        self.show_collection()
        if self.settings is not None:
            self.settings.setValue("lastProject", str(project.root))
            self.settings.sync()

    def show_collection(self):
        self.export_button.setChecked(False)
        self.stack.setCurrentWidget(self.page)
        self.collect.setChecked(True)
        self.annotate.setChecked(False)
        if self.store:
            self.refresh()

    def update_stage(self):
        self.train_button.setChecked(self.stack.currentWidget() == self.training)
        self.detect_button.setChecked(self.stack.currentWidget() == self.detection)

    def show_detection(self):
        self.preview.pause()
        for button in (self.collect, self.annotate, self.export_button):
            button.setChecked(False)
        self.detect_button.setChecked(True)
        self.detection.load(self.store.project)
        self.stack.setCurrentWidget(self.detection)

    def show_training(self):
        self.preview.pause()
        for button in (self.collect, self.annotate, self.export_button):
            button.setChecked(False)
        self.train_button.setChecked(True)
        page = self.export_page
        project = self.store.project
        self.training.load(project, page.last_yaml if page.project == project else None)
        self.stack.setCurrentWidget(self.training)

    def show_export(self):
        self.preview.pause()
        self.collect.setChecked(False)
        self.annotate.setChecked(False)
        self.export_button.setChecked(True)
        self.export_page.load(self.store.project)
        self.stack.setCurrentWidget(self.export_page)

    def show_editor(self, item=None):
        if self.job or not self.items:
            return
        self.preview.pause()
        if self.stack.currentWidget() == self.editor:
            self.annotate.setChecked(True)
            return
        key = item.data(Qt.UserRole) if item is not None else None
        if not self.editor.open_project(self.store.project.root, key):
            self.show_collection()
            return
        self.stack.setCurrentWidget(self.editor)
        self.export_button.setChecked(False)
        self.collect.setChecked(False)
        self.annotate.setChecked(True)

    def resize_icons(self, width):
        self.grid.setIconSize(QSize(width, width*2//3))
        self.grid.setGridSize(QSize(width+22, width*2//3+68))

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            self._end_window_drag()
        elif watched is self and kind in (QEvent.WindowDeactivate, QEvent.Hide):
            self._end_window_drag()
        elif kind in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if (isinstance(watched, QWidget) and watched.window() is self
                    and self._handle_window_mouse(watched, event)):
                return True
        if (kind == QEvent.Wheel and watched in (self.grid, self.grid.viewport())
                and event.modifiers() & Qt.ControlModifier):
            delta = event.angleDelta().y()
            if delta:
                step = 12 if delta > 0 else -12
                self.size_control.setValue(self.size_control.value() + step)
            return True
        return super().eventFilter(watched, event)

    def selection_changed(self):
        self.remove.setEnabled(not self.job and bool(self.grid.selectedItems()))

    def filter_items(self):
        status = self.filter.currentIndex()
        self.grid.clearSelection()
        for key, item in self.items.items():
            category = 3 if key in self.pending else 1 if item.data(Qt.UserRole+1) else 2
            item.setHidden(status != 0 and status != category)

        visible = any(not item.isHidden() for item in self.items.values())
        self.empty.setVisible(not visible)
        say(self.empty, "No images match this filter" if self.items else
            "Drop images or folders here, or open a video to extract frames")

    def stop_thumbnails(self):
        self.generation += 1
        if self.thumbs:
            self.thumbs.requestInterruption()
            self.thumbs.wait()
            self.thumbs = None

    def refresh(self):
        self.stop_thumbnails()
        self.items.clear()
        self.grid.clear()
        images, missing, annotated = gallery(self.store)
        self.pending = pending_images(self.store)
        labeled = 0
        for key, name, *_ in images:
            done = key in annotated and key not in self.pending
            labeled += int(done)
            item = QListWidgetItem()
            item.setToolTip(name)
            item.setData(Qt.UserRole, key)
            item.setData(Qt.UserRole+1, done)
            self.grid.addItem(item)
            self.items[key] = item
        self.gallery_stats = len(images), labeled, missing
        self.describe_gallery()
        self.filter_items()
        self.annotate.setEnabled(bool(images))
        self.thumbs = Thumbnails(self.generation, self.store.project.root / "images", images)
        self.thumbs.ready.connect(self.thumbnail)
        self.thumbs.start()

    def describe_gallery(self):
        if not hasattr(self, "gallery_stats"):
            return
        total, labeled, missing = self.gallery_stats
        pending = len(self.items.keys() & self.pending.keys())
        for key, item in self.items.items():
            state = "Annotated" if item.data(Qt.UserRole + 1) else "Unannotated"
            if key in self.pending:
                state = "Needs review"
            item.setText(item.toolTip() + "\n" + tr(self, state))
        self.count.setText("   ·   ".join((quantity(self, total, "{0} image", "{0} images"),
                                          tr(self, "{0} annotated", labeled),
                                          tr(self, "{0} unannotated", total - labeled - pending))) +
                           (tr(self, "   ·   {0} to review", pending) if pending else "") +
                           (tr(self, "   ·   {0} missing", missing) if missing else ""))

    def thumbnail(self, generation, key, image):
        if generation == self.generation and not image.isNull():
            self.items[key].setIcon(QIcon(QPixmap.fromImage(image)))

    def delete(self):
        ids = [item.data(Qt.UserRole) for item in self.grid.selectedItems()]
        if not ids or self.job:
            return
        answer = QMessageBox.question(self, tr(self, "Delete images"),
            tr(self, "Permanently delete {0} project images and their annotations?", len(ids)),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self.stop_thumbnails()
            try:
                delete_images(self.store, ids)
                say(self.message, "Deleted {0} images", len(ids))
            except (OSError, ValueError, sqlite3.Error) as exc:
                say(self.message, str(exc))
            self.refresh()

    def files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr(self, "Import images"), "",
            "Images (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)")
        if paths:
            self.start(paths)

    def folder(self):
        path = QFileDialog.getExistingDirectory(self, tr(self, "Import folder"))
        if path:
            self.start([path])

    def video(self):
        path, _ = QFileDialog.getOpenFileName(self, tr(self, "Open video"), "",
            "Video (*.mp4 *.avi *.mov *.mkv *.webm *.m4v)")
        if path:
            self.load_video(path)

    def load_video(self, path):
        try:
            say(self.message, "Set In and Out on the timeline. The estimate excludes duplicate checks.")
            self.preview.load(path, self.store.project)
        except (ValueError, OSError, sqlite3.Error) as exc:
            say(self.message, str(exc))

    def dragEnterEvent(self, event):
        if (self.store and not self.job and self.page.isVisible() and event.mimeData().hasUrls()
                and all(url.isLocalFile() for url in event.mimeData().urls())):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls()]
        if not self.store or self.job or not paths or not self.page.isVisible():
            return
        event.acceptProposedAction()
        if len(paths) == 1 and Path(paths[0]).suffix.lower() in {".mp4",".avi",".mov",".mkv",".webm",".m4v"}:
            self.load_video(paths[0])
        else:
            self.start(paths)

    def extract(self):
        start, end = self.preview.slider.bounds
        self.start([self.preview.path], self.preview.step.value(), end - start + 1, (start, end))

    def start(self, paths, step=None, total=0, bounds=(0, None)):
        if self.job or not self.store:
            return
        self.preview.pause()
        if step is None and all(Path(p).is_file() for p in paths):
            total = len(paths)
        self.job = ImportJob(self.store.project, paths, step, total, bounds)
        self.set_busy(True)
        self.controls.setEnabled(False)
        self.grid.setEnabled(False)
        self.remove.setEnabled(False)
        say(self.message, "Extracting frames..." if step else "Importing images...")
        self.cancel.setEnabled(True)
        self.cancel.show()
        self.progress.setRange(0, 100 if total else 0)
        self.progress.setValue(0)
        self.progress.show()
        self.job.progress.connect(self.progress.setValue)
        self.job.finished.connect(self.finish)
        self.job.start()

    def interrupt(self):
        if self.job:
            self.job.requestInterruption()
            self.cancel.setEnabled(False)
            say(self.message, "Cancelling...")

    def finish(self):
        say(self.message, *self.job.result_message)
        self.job = None
        self.progress.hide()
        self.cancel.hide()
        self.set_busy(False)
        self.controls.setEnabled(True)
        self.grid.setEnabled(True)
        self.refresh()

    def closeEvent(self, event):
        if self.editor.auto_job is not None:
            self.editor.auto_job.finished.connect(self.close)
            self.editor.stop_auto()
            event.ignore()
            return
        if self.detection.job:
            self.detection.job.finished.connect(self.close)
            self.detection.interrupt()
            event.ignore()
            return
        if self.training.running:
            if QMessageBox.question(self, tr(self, "Training"), tr(self, "Stop training and close Vision Studio?"),
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                self.training.process.finished.connect(self.close)
                self.training.interrupt()
            event.ignore()
            return
        if self.training.probe.state() != QProcess.NotRunning:
            self.training.probe.kill()
            self.training.probe.waitForFinished(2000)
        if self.export_page.job:
            self.export_page.interrupt()
            self.export_page.job.finished.connect(self.close)
            event.ignore()
            return
        if self.job:
            self.interrupt()
            self.job.finished.connect(self.close)
            event.ignore()
            return
        self.preview.reset()
        self.stop_thumbnails()
        QApplication.instance().removeEventFilter(self)
        super().closeEvent(event)
