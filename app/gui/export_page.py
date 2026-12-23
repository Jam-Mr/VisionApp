"""Desktop dataset statistics and background export."""
import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from app.core.exporters import EXPORTERS
from app.core.exporters.base import inspect_dataset, split_counts


class ExportJob(QThread):
    progress = Signal(int)

    def __init__(self, project, target, fmt, seed, options):
        super().__init__()
        self.project, self.target, self.options = project, target, options
        self.exporter = EXPORTERS[fmt](seed)
        self.result = None
        self.message = ""
        self.percent = -1

    def checkpoint(self):
        if self.isInterruptionRequested():
            raise InterruptedError

    def report(self, done, total):
        value = min(99, done * 100 // total)
        if value != self.percent:
            self.progress.emit(value)
            self.percent = value

    def run(self):
        try:
            self.result = self.exporter.export(self.project, self.target, **self.options,
                                               progress=self.report, checkpoint=self.checkpoint)
            self.message = f"Exported to {self.target}"
        except InterruptedError:
            self.message = "Export cancelled. No dataset was published."
        except Exception as exc:
            self.message = f"Export failed: {exc}"


class ExportPage(QWidget):
    busy = Signal(bool)

    def __init__(self):
        super().__init__()
        self.project = self.data = self.job = None
        self.last_yaml = None
        layout = QVBoxLayout(self)
        title = QLabel("Dataset export")
        title.setObjectName("brand")
        layout.addWidget(title)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.warning = QLabel()
        self.warning.setStyleSheet("color:#ffcb7c")
        self.warning.setWordWrap(True)
        self.warning.setTextFormat(Qt.PlainText)
        layout.addWidget(self.warning)
        self.form = QWidget()
        layout.addWidget(self.form, 1)
        grid = QGridLayout(self.form)
        grid.setContentsMargins(0, 12, 0, 12)
        grid.setSpacing(14)
        grid.setRowStretch(7, 1)
        grid.addWidget(QLabel("Class distribution   /   boxes"), 0, 0)
        self.classes = QListWidget()
        grid.addWidget(self.classes, 1, 0, 7, 1)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(2, 2)
        grid.setColumnStretch(3, 1)
        grid.addWidget(QLabel("Format"), 0, 1)
        self.fmt = QComboBox()
        for key, name in (("yolo", "YOLO"), ("coco", "COCO"), ("voc", "Pascal VOC")):
            self.fmt.addItem(name, key)
        grid.addWidget(self.fmt, 0, 2, 1, 2)
        self.fmt.currentIndexChanged.connect(self.default_path)
        self.parts, self.counts = [], []
        for i, (name, value) in enumerate(zip(("Training", "Validation", "Testing"), (80, 20, 0)), 1):
            grid.addWidget(QLabel(name), i, 1)
            control = QSpinBox()
            control.setRange(0, 100)
            control.setSuffix(" %")
            control.setValue(value)
            control.valueChanged.connect(self.update_counts)
            self.parts.append(control)
            grid.addWidget(control, i, 2)
            count = QLabel()
            self.counts.append(count)
            grid.addWidget(count, i, 3)
        self.seed = QSpinBox()
        self.seed.setRange(0, 2147483647)
        self.seed.setValue(42)
        grid.addWidget(QLabel("Random seed"), 4, 1)
        grid.addWidget(self.seed, 4, 2, 1, 2)
        self.skip = QCheckBox("Skip unannotated images")
        self.skip.setChecked(True)
        self.skip.toggled.connect(self.update_counts)
        self.decode = QCheckBox("Verify image contents and dimensions")
        self.decode.setChecked(True)
        grid.addWidget(self.skip, 5, 1, 1, 3)
        grid.addWidget(self.decode, 6, 1, 1, 3)
        self.validation = QLabel()
        self.validation.setWordWrap(True)
        self.validation.setAlignment(Qt.AlignTop)
        self.validation.setStyleSheet("color:#70dfc6")
        grid.addWidget(self.validation, 7, 1, 1, 3)
        grid.addWidget(QLabel("New output folder"), 8, 0)
        self.path = QLineEdit()
        self.path.setStyleSheet("padding:8px; background:#101826")
        self.path.textChanged.connect(self.update_counts)
        grid.addWidget(self.path, 9, 0, 1, 3)
        browse = QPushButton("Browse")
        browse.clicked.connect(self.browse)
        grid.addWidget(browse, 9, 3)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.progress = QProgressBar()
        actions.addWidget(self.progress, 1)
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(self.interrupt)
        self.cancel.hide()
        actions.addWidget(self.cancel)
        self.run = QPushButton("Export dataset")
        self.run.setObjectName("primary")
        self.run.clicked.connect(self.start)
        actions.addWidget(self.run)

    def load(self, project):
        if self.project != project:
            self.last_yaml = None
            self.project = project
            self.default_path()
            self.status.clear()
            self.progress.setValue(0)
        self.classes.clear()
        self.data = None
        self.warning.clear()
        self.summary.clear()
        try:
            self.data = inspect_dataset(project)
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.warning.setText(str(exc))
            self.update_counts()
            return
        counts = self.data.counts
        for idx, name in enumerate(self.data.names):
            self.classes.addItem(f"[{idx}]   {name}   |   {counts[idx]} boxes")
        total = len(self.data.samples)
        labeled = len(self.data.selected(True))
        self.summary.setText(f"{total} images   |   {labeled} annotated   |   "
                             f"{total-labeled} unannotated   |   {sum(counts.values())} boxes"
                             f"   |   {len(self.data.names)} " + ("class" if len(self.data.names) == 1 else "classes"))
        if self.data.missing:
            self.warning.setText(f"{len(self.data.missing)} image files missing. "
                                 "Missing unlabeled files are excluded.")
        self.update_counts()

    def default_path(self):
        if self.project:
            self.suggest(self.project.root / "datasets")

    def suggest(self, parent):
        stem = self.fmt.currentData()
        target = parent / stem
        index = 1
        while target.exists():
            index += 1
            target = parent / f"{stem}_{index}"
        self.path.setText(str(target))

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose parent folder", str(self.project.root))
        if folder:
            self.suggest(Path(folder))

    def update_counts(self):
        self.run.setEnabled(False)
        for label in self.counts:
            label.clear()
        self.validation.clear()
        self.validation.setStyleSheet("color:#ffcb7c")
        if not self.data:
            return
        train, val, test = [control.value() for control in self.parts]
        try:
            if train + val + test != 100:
                raise ValueError(f"Total is {train+val+test}%. Set the total to 100%.")
            missing = next((s for s in self.data.missing if s.boxes), None)
            if missing:
                raise ValueError(f"Restore missing annotated image: {missing.path.name}")
            if not self.data.names:
                raise ValueError("Add a class in Annotation first.")
            total = len(self.data.selected(self.skip.isChecked()))
            sizes = split_counts(total, val/100, test/100)
            for label, group in zip(self.counts, ("train", "val", "test")):
                n = sizes.get(group, 0)
                label.setText(f"{n} image" if n == 1 else f"{n} images")
            if not self.path.text().strip() or Path(self.path.text()).exists():
                raise ValueError("Choose a new output directory.")
        except (ValueError, OSError) as exc:
            self.validation.setText(str(exc))
            return
        self.validation.setStyleSheet("color:#70dfc6")
        self.validation.setText(f"{total} images selected")
        self.run.setEnabled(self.job is None)

    def start(self):
        if self.job or not self.run.isEnabled():
            return
        options = dict(split=self.parts[1].value()/100, test=self.parts[2].value()/100,
                       skip_empty=self.skip.isChecked(), decode=self.decode.isChecked())
        self.job = ExportJob(self.project, Path(self.path.text()), self.fmt.currentData(),
                             self.seed.value(), options)
        self.form.setEnabled(False)
        self.run.setEnabled(False)
        self.cancel.show()
        self.cancel.setEnabled(True)
        self.busy.emit(True)
        self.progress.setValue(0)
        self.status.setText("Checking and exporting images...")
        self.job.progress.connect(self.progress.setValue)
        self.job.finished.connect(self.finish)
        self.job.start()

    def interrupt(self):
        if self.job:
            self.job.requestInterruption()
            self.cancel.setEnabled(False)
            self.status.setText("Cancelling...")

    def finish(self):
        job = self.job
        self.job = None
        self.form.setEnabled(True)
        self.cancel.hide()
        self.status.setText(job.message)
        if job.result:
            self.progress.setValue(100)
            if self.fmt.currentData() == "yolo":
                self.last_yaml = job.result
            self.suggest(job.target.parent)
        else:
            self.progress.setValue(0)
        self.update_counts()
        self.busy.emit(False)
