"""Shared desktop navigation and project collection."""
import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton, QSlider,
    QStackedWidget, QVBoxLayout, QWidget,
)

from app.core.collection import delete_images, gallery
from app.core.editor import Editor
from app.core.project import Project
from app.gui.main_window import Window
from app.gui.export_page import ExportPage
from app.gui.stage1_collect import ImportJob, Preview, Thumbnails


class Workspace(QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1320, 840)
        self.setWindowTitle("Vision Studio")
        self.store = self.job = self.thumbs = None
        self.generation = 0
        self.items = {}
        self.editor = Window()
        self.setStyleSheet(self.editor.styleSheet() + """
            QPushButton:disabled {color:#8391a5}
            QPushButton:checked {background:#146459; color:white}
            QComboBox, QDoubleSpinBox {padding:6px; background:#27364c}
            QProgressBar::chunk {background:#52d6bb}
            QLabel#brand {font-size:20px; font-weight:bold; color:#70dfc6}
        """)
        root = QWidget()
        self.setCentralWidget(root)
        shell = QHBoxLayout(root)
        self.sidebar = QWidget()
        self.sidebar.setFixedWidth(174)
        nav = QVBoxLayout(self.sidebar)
        shell.addWidget(self.sidebar)
        brand = QLabel("Vision Studio")
        brand.setObjectName("brand")
        nav.addWidget(brand)
        nav.addSpacing(22)
        self.project_name = QLabel("No project")
        self.project_name.setWordWrap(True)
        nav.addWidget(self.project_name)
        self.button(nav, "New project", self.create)
        self.button(nav, "Open project", self.choose)
        nav.addSpacing(28)
        self.collect = self.button(nav, "Collection", self.show_collection)
        self.annotate = self.button(nav, "Annotation", self.show_editor)
        self.export_button = self.button(nav, "Export", self.show_export)
        self.export_button.setEnabled(False)
        for button in (self.collect, self.annotate, self.export_button):
            button.setCheckable(True)
        self.collect.setChecked(True)
        self.annotate.setEnabled(False)
        nav.addStretch()
        self.stack = QStackedWidget()
        shell.addWidget(self.stack, 1)
        self.page = QWidget()
        self.stack.addWidget(self.page)
        self.stack.addWidget(self.editor)
        self.export_page = ExportPage()
        self.export_page.busy.connect(self.sidebar.setDisabled)
        self.stack.addWidget(self.export_page)
        self.editor.project_button.hide()
        layout = QVBoxLayout(self.page)
        heading = QLabel("Image collection")
        heading.setObjectName("brand")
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
        actions.addWidget(QLabel("Or drop files and folders here"))
        self.preview = Preview()
        controls.addWidget(self.preview)
        self.preview.extract.clicked.connect(self.extract)
        info = QHBoxLayout()
        layout.addLayout(info)
        self.message = QLabel("Create or open a project to begin.")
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
        self.filter.addItems(["All images", "Annotated", "Unannotated"])
        self.filter.currentIndexChanged.connect(self.filter_items)
        tools.addWidget(self.filter)
        self.size_control = QSlider(Qt.Horizontal)
        self.size_control.setRange(90, 240)
        self.size_control.setValue(156)
        self.size_control.setFixedWidth(105)
        self.size_control.setToolTip("Thumbnail size")
        self.size_control.valueChanged.connect(self.resize_icons)
        tools.addWidget(self.size_control)
        self.remove = self.button(tools, "Delete selected", self.delete)
        self.grid = QListWidget()
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setAcceptDrops(False)
        self.grid.viewport().setAcceptDrops(False)
        self.grid.setDragEnabled(False)
        self.grid.setSpacing(6)
        self.resize_icons(156)
        self.grid.itemDoubleClicked.connect(self.show_editor)
        self.grid.itemSelectionChanged.connect(self.selection_changed)
        layout.addWidget(self.grid, 1)
        self.controls.setEnabled(False)
        self.remove.setEnabled(False)
        self.setAcceptDrops(True)

    @staticmethod
    def button(layout, text, callback):
        button = QPushButton(text)
        button.clicked.connect(lambda: callback())
        layout.addWidget(button)
        return button

    def create(self):
        path, _ = QFileDialog.getSaveFileName(self, "Create a new project folder",
                                              "NewProject", options=QFileDialog.DontConfirmOverwrite)
        if path:
            self.open_project(path, create=True)

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, "Open project folder")
        if path:
            self.open_project(path)

    def open_project(self, path, create=False):
        if self.job:
            return
        try:
            project = Project.create(path) if create else Project.open(path)
        except (ValueError, OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Project", str(exc))
            return
        self.preview.reset()
        self.store = Editor(project)
        self.export_button.setEnabled(True)
        self.project_name.setText(project.name)
        self.controls.setEnabled(True)
        self.filter.setCurrentIndex(0)
        self.message.setText("Import photos or open a video. Double-click a thumbnail to annotate.")
        self.show_collection()

    def show_collection(self):
        self.export_button.setChecked(False)
        self.stack.setCurrentWidget(self.page)
        self.collect.setChecked(True)
        self.annotate.setChecked(False)
        if self.store:
            self.refresh()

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

    def selection_changed(self):
        self.remove.setEnabled(not self.job and bool(self.grid.selectedItems()))

    def filter_items(self):
        status = self.filter.currentIndex()
        self.grid.clearSelection()
        for item in self.items.values():
            item.setHidden(status != 0 and item.data(Qt.UserRole+1) != (status == 1))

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
        labeled = 0
        for key, name, *_ in images:
            done = key in annotated
            labeled += int(done)
            item = QListWidgetItem(name + ("\nAnnotated" if done else "\nUnannotated"))
            item.setToolTip(name)
            item.setData(Qt.UserRole, key)
            item.setData(Qt.UserRole+1, done)
            self.grid.addItem(item)
            self.items[key] = item
        self.count.setText(f"{len(images)} images   ·   {labeled} annotated   ·   "
                           f"{len(images)-labeled} unannotated" + (f"   ·   {missing} missing" if missing else ""))
        self.filter_items()
        self.annotate.setEnabled(bool(images))
        self.thumbs = Thumbnails(self.generation, self.store.project.root / "images", images)
        self.thumbs.ready.connect(self.thumbnail)
        self.thumbs.start()

    def thumbnail(self, generation, key, image):
        if generation == self.generation and not image.isNull():
            self.items[key].setIcon(QIcon(QPixmap.fromImage(image)))

    def delete(self):
        ids = [item.data(Qt.UserRole) for item in self.grid.selectedItems()]
        if not ids or self.job:
            return
        answer = QMessageBox.question(self, "Delete images",
            f"Permanently delete {len(ids)} project images and their annotations?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self.stop_thumbnails()
            try:
                delete_images(self.store, ids)
                self.message.setText(f"Deleted {len(ids)} images")
            except (OSError, ValueError, sqlite3.Error) as exc:
                self.message.setText(str(exc))
            self.refresh()

    def files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Import images", "",
            "Images (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)")
        if paths:
            self.start(paths)

    def folder(self):
        path = QFileDialog.getExistingDirectory(self, "Import folder")
        if path:
            self.start([path])

    def video(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open video", "",
            "Video (*.mp4 *.avi *.mov *.mkv *.webm *.m4v)")
        if path:
            self.load_video(path)

    def load_video(self, path):
        try:
            self.preview.load(path)
            self.message.setText("Choose an interval to extract from the full video.")
        except (ValueError, OSError) as exc:
            self.message.setText(str(exc))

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
        self.start([self.preview.path], self.preview.step.value(), self.preview.total)

    def start(self, paths, step=None, total=0):
        if self.job or not self.store:
            return
        self.preview.pause()
        if step is None and all(Path(p).is_file() for p in paths):
            total = len(paths)
        self.job = ImportJob(self.store.project, paths, step, total)
        self.sidebar.setEnabled(False)
        self.controls.setEnabled(False)
        self.grid.setEnabled(False)
        self.remove.setEnabled(False)
        self.message.setText("Extracting frames..." if step else "Importing images...")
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
            self.message.setText("Cancelling...")

    def finish(self):
        self.message.setText(self.job.message)
        self.job = None
        self.progress.hide()
        self.cancel.hide()
        self.sidebar.setEnabled(True)
        self.controls.setEnabled(True)
        self.grid.setEnabled(True)
        self.refresh()

    def closeEvent(self, event):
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
        super().closeEvent(event)
