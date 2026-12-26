"""Shared desktop navigation and project collection."""
import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths, QSize, QProcess, QEvent, QRect, QPoint, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QDialogButtonBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMessageBox, QProgressBar, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget, QApplication, QStyle, QScrollArea, QSizePolicy, QMenu, QStyleOptionButton, QStylePainter,
)

from app.core.collection import delete_images, gallery
from app.core.auto_annotate import pending_images
from app.core.editor import Editor
from app.core.project import Project
from app.gui.main_window import Window
from app.gui.window_frame import BrandLabel, CustomTitleWindow
from app.gui.about import AboutDialog
from app.gui.new_project import NewProjectDialog
from app.gui.theme import FrameDelegate, STYLE, LIGHT, UBUNTU, accent, viewfinder, window_icon, app_icon
from app.gui.disabled_help import explain
from app.gui.i18n import Bindings, tr, say, quantity
from app.gui.export_page import ExportPage
from app.gui.training import TrainingPage
from app.gui.detection import DetectionPage
from app.gui.stage1_collect import ImportJob, Preview, Thumbnails


class RecentButton(QPushButton):
    """Keep the menu indicator clear even with unusually wide system fonts."""

    def paintEvent(self, event):
        option = QStyleOptionButton()
        self.initStyleOption(option)
        # Keep the full label for accessibility and constrain only its painted width.
        option.text = self.fontMetrics().elidedText(self.text(), Qt.ElideRight, max(0, self.width() - 40))
        with QStylePainter(self) as painter:
            painter.drawControl(QStyle.CE_PushButton, option)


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
        self.busy = False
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
        bar.setContentsMargins(8, 12, 8, 12)
        bar.setSpacing(5)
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
        self.appearance.addItem("Ubuntu", "ubuntu")
        bar.addWidget(self.appearance)
        self.language = QComboBox()
        self.language.addItem("English", "en")
        self.language.addItem("Қазақша", "kk")
        self.language.addItem("Русский", "ru")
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
        self.sidebar_new = self.button(action_layout, tr(self, "New project"), self.create)
        self.button(action_layout, tr(self, "Open project"), self.choose)
        self.recent_menu = QMenu(self)
        self.switch_recent = RecentButton("Open recent")
        self.switch_recent.setObjectName("recentProjects")
        self.switch_recent.setMenu(self.recent_menu)
        action_layout.addWidget(self.switch_recent)
        nav.addWidget(project_actions)
        self.about_button = self.button(nav, tr(self, "About"), self.show_about)
        self.stack = Pages()
        scroll = QScrollArea()
        self.page_view = scroll.viewport()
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
        self.training.use_model.clicked.connect(self.use_trained_model)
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
        self.continue_button = self.button(actions, "Next unannotated", self.next_unannotated)
        self.continue_button.hide()
        actions.setSpacing(8)
        self.preview = Preview()
        controls.addWidget(self.preview)
        self.preview.extract.clicked.connect(self.extract)
        info = QHBoxLayout()
        layout.addLayout(info)
        self.message = QLabel()
        self.message.setTextFormat(Qt.PlainText)
        self.message.setObjectName("hint")
        self.preview.warning.connect(lambda message: say(self.message, message))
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
        self.count = QLabel()
        self.count.setWordWrap(True)
        tools.addWidget(self.count, 1)
        self.filter = QComboBox()
        self.filter.addItems(["All images", "Annotated", "Unannotated", "Needs review"])
        self.filter.currentIndexChanged.connect(self.filter_items)
        tools.addWidget(self.filter)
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
        self.welcome = welcome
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
        description = QLabel(tr(self, "Label images, train a model and detect objects in live video."))
        description.setObjectName("intro")
        description.setWordWrap(True)
        intro.addWidget(description)
        intro.addSpacing(12)
        choices = QHBoxLayout()
        choices.setSpacing(12)
        self.launch_new = self.button(choices, tr(self, "New project"), self.create)
        self.launch_new.setObjectName("primary")
        self.button(choices, tr(self, "Open project"), self.choose)
        choices.addStretch()
        intro.addLayout(choices)
        self.launch_recent = QPushButton("Open recent")
        self.launch_recent.setObjectName("recentProjects")
        self.launch_recent.setMenu(self.recent_menu)
        intro.addWidget(self.launch_recent, 0, Qt.AlignLeft)
        self.launch_status = QLabel()
        self.launch_status.setObjectName("warning")
        self.launch_status.setWordWrap(True)
        self.launch_status.hide()
        intro.addWidget(self.launch_status)
        self.launch_about = QPushButton(tr(self, "About"))
        self.launch_about.clicked.connect(self.show_about)
        intro.addWidget(self.launch_about, 0, Qt.AlignLeft)
        intro.addStretch()
        welcome.addLayout(intro)
        guide = QWidget()
        self.guide = guide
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
        self.recent = settings.value("recentProjects", [], type=list) if settings is not None else []
        self.recent = [p for p in self.recent if isinstance(p, str) and p][:8]
        self.update_recent()
        explain(self.sidebar, "Wait for the current task to finish.")
        explain(self.language, "Wait for the current task to finish.")
        explain(self.export_button, "Create or open a project to begin.")
        explain(self.annotate, "No available images. Import photos or extract video frames first.")
        explain(self.controls, "Create or open a project to begin.")
        explain(self.grid, "Wait for the import to finish or cancel it.")
        explain(self.remove, "Select one or more images in the gallery.")
        explain(self.cancel, "Cancelling...")
        self.bindings = Bindings(self)
        if settings is not None:
            self.language.setCurrentIndex(max(0, self.language.findData(settings.value("language", "en"))))
            self.appearance.setCurrentIndex(max(0, self.appearance.findData(settings.value("theme", "graphite"))))
        self.apply_preferences()
        self.appearance.currentIndexChanged.connect(self.apply_preferences)
        self.language.currentIndexChanged.connect(self.apply_preferences)

    def show_about(self):
        dialog = AboutDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def apply_preferences(self, index=None):
        code = self.language.currentData()
        theme = self.appearance.currentData()
        light = theme == "light"
        if self.property("theme") != theme:
            self.setProperty("theme", theme)
            self.setProperty("light", light)
            self.setStyleSheet({"light": LIGHT, "ubuntu": UBUNTU}.get(theme, STYLE))
            self.update_window_icons()
            mark = viewfinder(light, accent(self))
            self.header_mark.setPixmap(mark.scaledToWidth(32, Qt.SmoothTransformation))
            self.launch_mark.setPixmap(mark.scaledToWidth(60, Qt.SmoothTransformation))
        if self.property("uiLanguage") != code:
            self.setProperty("uiLanguage", code)
            self.bindings.apply()
            for combo, names in ((self.appearance, ("Graphite", "Light", "Ubuntu")),
                                 (self.filter, ("All images", "Annotated", "Unannotated", "Needs review")),
                                 (self.detection.kind, ("Video file", "Camera", "RTSP stream"))):
                for i, name in enumerate(names):
                    combo.setItemText(i, tr(self, name))
            for widget, name in ((self.preview.slider, "Video frame"),
                                 (self.editor.timeline, "Annotation frame"),
                                 (self.appearance, "Theme"), (self.language, "Language"),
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
        self.busy = busy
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
        if self.busy:
            return
        folder = self.project_parent()
        if not self.store:
            documents = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
            folder = Path(documents) if documents and Path(documents).is_dir() else Path.home()
        NewProjectDialog(self, folder).open()

    def project_parent(self):
        return self.store.project.root.parent if self.store else Path.cwd()

    def video_folder(self):
        folder = getattr(self, "last_video_folder", None)
        return str(folder if folder and folder.is_dir() else self.project_parent())

    def remember_video(self, path):
        self.last_video_folder = Path(path).resolve().parent

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, tr(self, "Open project folder"), str(self.project_parent()))
        if path:
            self.open_project(path)

    def update_recent(self):
        current = self.store.project.root if self.store else None
        self.recent_menu.clear()
        for entry in self.recent:
            path = Path(entry)
            if path == current:
                continue
            label = f"{path.name}    ·    {path.parent}".replace("&", "&&")
            action = self.recent_menu.addAction(label)
            action.triggered.connect(lambda checked=False, p=path: self.open_project(p))
        for button in (self.launch_recent, self.switch_recent):
            button.setVisible(not self.recent_menu.isEmpty())

    def startup(self, path=None):
        if path is not None:
            self.open_project(path)
        elif self.settings is not None:
            previous = self.settings.value("lastProject", "", type=str)
            if previous:
                self.open_project(previous, restoring=True)

    def open_project(self, path, create=False, *, restoring=False, on_error=None):
        if self.busy:
            return
        try:
            project = Project.create(path) if create else Project.open(path)
            store = Editor(project)
            snapshot = gallery(store), pending_images(store)
        except (ValueError, OSError, sqlite3.Error) as exc:
            if on_error:
                on_error(exc)
            elif restoring:
                say(self.launch_status, "The last project could not be opened. Choose its folder or another project.")
                self.launch_status.show()
            else:
                QMessageBox.warning(self, tr(self, "Project"), tr(self, str(exc)))
            return
        self.preview.reset()
        self.store = store
        self.message.setToolTip("")
        self.sidebar.show()
        self.export_button.setEnabled(True)
        self.project_name.setText(project.name)
        self.project_name.setToolTip(str(project.root))
        self.controls.setEnabled(True)
        self.filter.setCurrentIndex(0)
        say(self.message, "Import photos or open a video. Double-click a thumbnail to annotate.")
        self.show_collection(snapshot)
        self.recent = [str(project.root), *(p for p in self.recent if Path(p) != project.root)][:8]
        self.update_recent()
        if self.settings is not None:
            self.settings.setValue("lastProject", str(project.root))
            self.settings.setValue("recentProjects", self.recent)
            self.settings.sync()
        return True

    def show_collection(self, snapshot=None):
        self.export_button.setChecked(False)
        self.stack.setCurrentWidget(self.page)
        self.collect.setChecked(True)
        self.annotate.setChecked(False)
        if self.store:
            self.refresh(snapshot)

    def update_stage(self):
        self.train_button.setChecked(self.stack.currentWidget() == self.training)
        self.detect_button.setChecked(self.stack.currentWidget() == self.detection)

    def use_trained_model(self):
        best = self.training.directory / "weights" / "best.pt"
        self.show_detection()
        self.detection.weights.setText(str(best))
        self.detection.clear_preview()
        self.detection.expand.setChecked(False)
        say(self.detection.status, "Select a source to begin.")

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

    def next_unannotated(self):
        keys = list(self.items)
        current = self.grid.currentItem()
        key = current.data(Qt.UserRole) if current else None
        if key is None and self.editor.store and self.editor.store.project == self.store.project:
            key = self.editor.image
        start = keys.index(key) + 1 if key in self.items else 0
        for key in keys[start:] + keys[:start]:
            item = self.items[key]
            if key not in self.pending and not item.data(Qt.UserRole + 1):
                self.show_editor(item)
                return

    def resize_icons(self, width):
        self.grid.setIconSize(QSize(width, width*2//3))
        self.grid.setGridSize(QSize(width+22, width*2//3+68))

    def eventFilter(self, watched, event):
        kind = event.type()
        if (kind == QEvent.Show and isinstance(watched, QDialogButtonBox)
                and watched.window().parentWidget() is not None
                and watched.window().parentWidget().window() is self):
            for role, caption in ((QDialogButtonBox.Yes, "Yes"), (QDialogButtonBox.No, "No"),
                                  (QDialogButtonBox.Cancel, "Cancel"), (QDialogButtonBox.Close, "Close")):
                button = watched.button(role)
                if button:
                    button.setText(tr(self, caption))
        if watched is self.page_view and kind == QEvent.Resize:
            compact = event.size().width() < 960
            self.guide.setVisible(not compact)
            margin = 20 if compact else 48
            self.welcome.setContentsMargins(margin, 32, margin, 32)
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
                self.resize_icons(max(90, min(240, self.grid.iconSize().width() + step)))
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

    def refresh(self, snapshot=None):
        try:
            (images, missing, annotated), pending = snapshot or (gallery(self.store), pending_images(self.store))
        except (ValueError, OSError, sqlite3.Error) as exc:
            say(self.message, "Collection failed: {0}", str(exc))
            return
        self.stop_thumbnails()
        self.items.clear()
        self.grid.clear()
        self.pending = pending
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
        self.continue_button.setVisible(len(images) > labeled + len(self.items.keys() & self.pending.keys()))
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
            tr(self, "Images (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)"))
        if paths:
            self.start(paths)

    def folder(self):
        path = QFileDialog.getExistingDirectory(self, tr(self, "Import folder"))
        if path:
            self.start([path])

    def video(self):
        path, _ = QFileDialog.getOpenFileName(self, tr(self, "Open video"), self.video_folder(),
            tr(self, "Video (*.mp4 *.avi *.mov *.mkv *.webm *.m4v)"))
        if path:
            self.load_video(path)

    def load_video(self, path):
        try:
            say(self.message, "Set In and Out on the timeline. The estimate excludes duplicate checks.")
            self.preview.load(path, self.store.project)
            self.remember_video(path)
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
        if self.busy or not self.store:
            return
        self.message.setToolTip("")
        self.preview.pause()
        if step is None and all(Path(p).is_file() for p in paths):
            total = len(paths)
        self.job = ImportJob(self.store.project, paths, step, total, bounds)
        self.set_busy(True)
        explain(self.controls, "Wait for the import to finish or cancel it.")
        explain(self.remove, "Wait for the import to finish or cancel it.")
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
        self.message.setToolTip("\n".join(self.job.unreadable))
        self.job = None
        self.progress.hide()
        self.cancel.hide()
        self.set_busy(False)
        self.controls.setEnabled(True)
        explain(self.remove, "Select one or more images in the gallery.")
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
