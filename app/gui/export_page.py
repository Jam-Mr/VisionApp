"""Desktop dataset statistics and background export."""
import re
import sqlite3
from pathlib import Path

from app.gui.disabled_help import explain
from app.gui.i18n import tr, say, quantity
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from app.core.exporters import EXPORTERS
from app.core.exporters.base import inspect_dataset, missing_classes, partition


def possible_unlinked_frames(items):
    """Recognize repeated extraction-style names without assigning provenance."""
    stems = set()
    for item in items:
        if item.source:
            continue
        match = re.fullmatch(r"(.+)_([0-9]{6,})[.]jpg", item.path.name, re.IGNORECASE)
        if match:
            stem = match[1].casefold()
            if stem in stems:
                return True
            stems.add(stem)
    return False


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
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(8)
        title = QLabel("Dataset export")
        title.setObjectName("title")
        layout.addWidget(title)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.warning = QLabel()
        self.warning.setObjectName("warning")
        self.warning.setWordWrap(True)
        self.warning.setTextFormat(Qt.PlainText)
        layout.addWidget(self.warning)
        self.form = QWidget()
        explain(self.form, "Wait for export to finish or cancel it.")
        self.form.setObjectName("panel")
        layout.addWidget(self.form, 1)
        grid = QGridLayout(self.form)
        grid.setContentsMargins(16, 16, 16, 16)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setRowStretch(8, 1)
        grid.addWidget(QLabel("Boxes by class"), 0, 0)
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
        self.by_video = QCheckBox(tr(self, "Keep frames from each video together"))
        self.by_video.setChecked(True)
        self.by_video.toggled.connect(self.update_counts)
        self.seed.valueChanged.connect(self.update_counts)
        grid.addWidget(self.by_video, 7, 1, 1, 3)
        self.validation = QLabel()
        self.validation.setTextFormat(Qt.PlainText)
        self.validation.setWordWrap(True)
        self.validation.setAlignment(Qt.AlignTop)
        self.validation.setObjectName("hint")
        grid.addWidget(self.validation, 8, 1, 1, 3)
        grid.addWidget(QLabel("New output folder"), 8, 0, Qt.AlignBottom)
        self.path = QLineEdit()
        self.path.setObjectName("path")
        self.selection_summary = ""
        self.path.textChanged.connect(self.check_path)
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
            self.data = None
            self.by_video.setChecked(True)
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
        self.describe()

    def describe(self):
        if not self.data:
            return
        self.classes.clear()
        counts = self.data.counts
        for idx, name in enumerate(self.data.names):
            boxes = quantity(self, counts[idx], "{0} box", "{0} boxes")
            self.classes.addItem(f"[{idx}]   {name}   |   {boxes}")
        total = len(self.data.samples)
        labeled = sum(bool(s.boxes) and not s.pending for s in self.data.samples)
        pending = sum(s.pending for s in self.data.samples)
        summary = [
            quantity(self, total, "{0} image", "{0} images"),
            tr(self, "{0} annotated", labeled), tr(self, "{0} unannotated", total-labeled-pending),
            quantity(self, sum(counts.values()), "{0} box", "{0} boxes"),
            quantity(self, len(self.data.names), "{0} class", "{0} classes")]
        self.summary.setText("   ·   ".join(summary))
        warnings = []
        if self.data.missing:
            warnings.append(tr(self, "{0} image files missing. Missing unlabeled files are excluded.", len(self.data.missing)))
        if pending:
            warnings.append(quantity(self, pending, "{0} image awaiting review is excluded.",
                                     "{0} images awaiting review are excluded."))
        self.file_warnings = warnings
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
        folder = QFileDialog.getExistingDirectory(self, tr(self, "Choose parent folder"), str(self.project.root))
        if folder:
            self.suggest(Path(folder))

    def update_counts(self):
        explain(self.run, self.validation if self.data else self.warning)
        self.run.setEnabled(False)
        self.selection_summary = ""
        for label in self.counts:
            label.clear()
        self.validation.clear()
        self.validation.setObjectName("warning")
        self.validation.style().polish(self.validation)
        if not self.data:
            return
        self.warning.setText(" ".join(self.file_warnings))
        train, val, test = [control.value() for control in self.parts]
        try:
            if train + val + test != 100:
                raise ValueError(tr(self, "Total is {0}%. Set the total to 100%.", train+val+test))
            missing = next((s for s in self.data.missing if s.boxes), None)
            if missing:
                raise ValueError(tr(self, "Restore missing annotated image: {0}", missing.path.name))
            if not self.data.names and any(s.pending for s in self.data.samples):
                raise ValueError("Review suggestions in Annotation before exporting.")
            if not self.data.names:
                raise ValueError("Add a class in Annotation first.")
            items = self.data.selected(self.skip.isChecked())
            total = len(items)
            groups = partition(items, val/100, test/100, self.seed.value(), self.by_video.isChecked())
            for label, group in zip(self.counts, ("train", "val", "test")):
                n = len(groups.get(group, ()))
                label.setText(tr(self, "{0} image" if n == 1 else "{0} images", n))
            warnings = self.file_warnings.copy()
            if (val or test) and possible_unlinked_frames(items):
                warnings.append(tr(self, "Some filenames look like video frames without source links. Grouping only protects linked sources. Re-extract the same video with matching settings to try to restore links, or use independent videos."))
            sources = [item.source for item in items if item.source]
            if (not self.by_video.isChecked() and (val or test)
                    and len(set(sources)) < len(sources)):
                warnings.append(tr(self, "Frames from the same video may cross splits and inflate scores."))
            if total < 10 or len(groups.get("val", ())) == 1:
                warnings.append(tr(self, "Very small datasets or a single validation image make metrics unreliable."))
            for group, absent in missing_classes(groups, self.data.names).items():
                caption = "Missing from training: {0}" if group == "train" else "Missing from validation: {0}"
                names = ", ".join(absent[:4]) + ("…" if len(absent) > 4 else "")
                warnings.append(tr(self, caption, names))
            self.warning.setText("   ·   ".join(warnings))
        except (ValueError, OSError) as exc:
            self.validation.setText(tr(self, str(exc)))
            return
        self.selection_summary = quantity(self, total, "{0} image selected", "{0} images selected")
        self.check_path()

    def check_path(self):
        if not self.selection_summary:
            return
        path = Path(self.path.text().strip())
        try:
            valid = not path.exists() and not path.is_symlink()
        except OSError:
            valid = False
        self.validation.setObjectName("hint" if valid else "warning")
        self.validation.style().polish(self.validation)
        self.validation.setText(self.selection_summary if valid else tr(self, "Choose a new output directory."))
        self.run.setEnabled(valid and self.job is None)

    def start(self):
        if self.job or not self.run.isEnabled():
            return
        options = dict(split=self.parts[1].value()/100, test=self.parts[2].value()/100,
                       skip_empty=self.skip.isChecked(), decode=self.decode.isChecked(),
                       by_video=self.by_video.isChecked())
        self.job = ExportJob(self.project, Path(self.path.text().strip()), self.fmt.currentData(),
                             self.seed.value(), options)
        explain(self.run, "Wait for export to finish or cancel it.")
        self.form.setEnabled(False)
        self.run.setEnabled(False)
        self.cancel.show()
        self.cancel.setEnabled(True)
        self.busy.emit(True)
        self.progress.setValue(0)
        say(self.status, "Checking and exporting images...")
        self.job.progress.connect(self.progress.setValue)
        self.job.finished.connect(self.finish)
        self.job.start()

    def interrupt(self):
        if self.job:
            self.job.requestInterruption()
            explain(self.cancel, "Cancelling...")
            self.cancel.setEnabled(False)
            say(self.status, "Cancelling...")

    def finish(self):
        job = self.job
        self.job = None
        self.form.setEnabled(True)
        self.cancel.hide()
        if job.result:
            say(self.status, "Exported to {0}", job.target)
        elif job.isInterruptionRequested() or job.message.startswith("Export cancelled"):
            say(self.status, "Export cancelled. No dataset was published.")
        else:
            say(self.status, "Export failed: {0}", job.message.removeprefix("Export failed: "))
        if job.result:
            self.progress.setValue(100)
            if self.fmt.currentData() == "yolo":
                self.last_yaml = job.result
            self.suggest(job.target.parent)
        else:
            self.progress.setValue(0)
        self.update_counts()
        self.busy.emit(False)
