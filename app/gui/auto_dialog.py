"""Choose trusted weights and run the CLI without importing the model in Qt."""
import sqlite3
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import (
    QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QProgressBar, QPushButton,
)

from app.core import class_prompts
from app.core.auto_annotate import eligible_images
from app.core.detector import YOLOE_CHECKPOINT
from app.core.editor import Editor
from app.core.trainer import run_file, saved_runs
from app.gui.disabled_help import explain
from app.gui.i18n import tr


OPTIONAL_MODEL = Path(__file__).resolve().parents[2] / "AutoAnnotationModels" / YOLOE_CHECKPOINT


class AutoDialog(QDialog):
    def __init__(self, parent, project, current_image=None):
        super().__init__(parent)
        self.project = project
        self.setProperty("uiLanguage", parent.window().property("uiLanguage"))
        self.setWindowTitle(tr(self, "Auto-annotate"))
        self.setMinimumWidth(496)
        form = QFormLayout(self)
        form.setContentsMargins(24, 24, 24, 24)
        form.setSpacing(12)
        note = QLabel(tr(self, "Choose a trained .pt model. Only unlabeled images are scanned. Images awaiting review are excluded from export."))
        note.setWordWrap(True)
        self.note = note
        form.addRow(note)
        self.store = Editor(project)
        self.restricted = QCheckBox(tr(self, "Search only project classes"))
        form.addRow(self.restricted)
        self.tip = QLabel(tr(self, "YOLOE uses short English descriptions best. Prompts are saved for this project. Class names stay unchanged."))
        self.tip.setWordWrap(True)
        form.addRow(self.tip)
        self.rows = class_prompts.prompt_rows(self.store)
        self.table = QTableWidget(len(self.rows), 2)
        self.table.setHorizontalHeaderLabels([tr(self, "Class name"), tr(self, "English prompt")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setFixedHeight(148)
        for i, (_, name, prompt) in enumerate(self.rows):
            label = QTableWidgetItem(name)
            label.setFlags(label.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i, 0, label)
            self.table.setCellWidget(i, 1, QLineEdit(prompt))
        form.addRow(self.table)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        self.picker = QHBoxLayout()
        self.models = QComboBox()
        self.models.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.models.setMinimumContentsLength(18)
        self.path = QLineEdit()
        self.experimental = QLabel(tr(self, "Experimental YOLOE model. Even high-confidence labels can be wrong. Check each box and class before accepting."))
        self.experimental.setWordWrap(True)
        self.experimental.setObjectName("warning")
        self.experimental.hide()
        self.path.textChanged.connect(self.update_warning)
        self.path.textChanged.connect(self.path.setToolTip)
        self.path.textEdited.connect(lambda: self.models.setCurrentIndex(-1))
        for directory in saved_runs(project):
            weights = run_file(directory, "weights/best.pt")
            if weights:
                self.models.addItem(directory.name, str(weights))
        if OPTIONAL_MODEL.is_file() and OPTIONAL_MODEL.stat().st_size > 0:
            self.models.addItem(OPTIONAL_MODEL.name, str(OPTIONAL_MODEL))
        if self.models.count():
            form.addRow(tr(self, "Available models"), self.models)
        else:
            self.models.setParent(self)
            self.models.hide()
        self.models.currentIndexChanged.connect(self.select_model)
        self.select_model(self.models.currentIndex())
        self.path.setPlaceholderText(tr(self, "Select a trusted .pt checkpoint"))
        self.picker.addWidget(self.path, 1)
        self.browse = QPushButton(tr(self, "Browse"))
        self.browse.clicked.connect(self.choose)
        self.picker.addWidget(self.browse)
        form.addRow(tr(self, "Model"), self.picker)
        form.addRow(self.experimental)
        self.scope = QComboBox()
        eligible = eligible_images(self.store)
        self.scope.addItem(tr(self, "All unlabeled images ({0})", len(eligible)), None)
        if current_image is not None and any(row[0] == current_image for row in eligible):
            self.scope.addItem(tr(self, "Current image only"), current_image)
        elif current_image is not None:
            self.status.setText(tr(self, "Current image skipped: it has annotations, tracks or suggestions."))
        form.addRow(tr(self, "Scope"), self.scope)
        self.conf = QDoubleSpinBox()
        self.conf.setRange(0.01, 1.0)
        self.conf.setValue(0.5)
        self.conf.setSingleStep(0.05)
        form.addRow(tr(self, "Confidence"), self.conf)
        self.iou = QDoubleSpinBox()
        self.iou.setRange(0.0, 1.0)
        self.iou.setSingleStep(0.05)
        self.iou.setValue(0.45)
        self.iou.setToolTip(tr(self, "Lower IoU suppresses duplicate boxes more aggressively but may hide genuinely overlapping objects."))
        form.addRow(tr(self, "IoU"), self.iou)
        form.addRow(self.status)
        self.progress = QProgressBar()
        self.progress.hide()
        form.addRow(self.progress)
        actions = QHBoxLayout()
        actions.addStretch()
        self.cancel = QPushButton(tr(self, "Cancel"))
        self.cancel.clicked.connect(self.reject)
        actions.addWidget(self.cancel)
        self.run = QPushButton(tr(self, "Find objects"))
        self.run.setObjectName("primary")
        self.run.clicked.connect(self.start)
        actions.addWidget(self.run)
        form.addRow(actions)
        if not eligible:
            self.run.setEnabled(False)
            self.status.setText(tr(self, "No unlabeled images available."))
        self.eligible = bool(eligible)
        self.scope_message = self.status.text()
        self.controls = (self.run, self.path, self.models, self.scope, self.browse, self.conf,
                         self.iou, self.restricted, self.table)
        self.restricted.toggled.connect(self.change_mode)
        self.change_mode(False)
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read_progress)
        self.process.finished.connect(self.finish)
        self.process.errorOccurred.connect(self.error)
        self.stopping = False
        self.count = 0

    def change_mode(self, enabled):
        form = self.layout()
        if self.models.count():
            form.setRowVisible(self.models, not enabled)
        form.setRowVisible(self.picker, not enabled)
        self.experimental.setVisible(not enabled and Path(self.path.text().strip()).name.lower() == YOLOE_CHECKPOINT)
        self.note.setVisible(not enabled)
        self.tip.setVisible(enabled)
        self.table.setVisible(enabled and bool(self.rows))
        self.status.setText(self.scope_message)
        explain(self.run, self.status)
        self.run.setEnabled(self.eligible)
        if enabled:
            try:
                if not self.rows:
                    raise ValueError("Add a project class before searching.")
                class_prompts.check_assets()
            except (OSError, ValueError) as exc:
                parts = [tr(self, str(exc))]
                if not self.eligible:
                    parts.append(tr(self, "No unlabeled images available."))
                self.status.setText(" ".join(parts))
                self.run.setEnabled(False)
        self.adjustSize()

    def update_warning(self, path):
        self.experimental.setVisible(Path(path.strip()).name.lower() == YOLOE_CHECKPOINT)

    def select_model(self, index):
        if index >= 0:
            self.path.setText(self.models.itemData(index))

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, tr(self, "Choose trusted weights"),
                                              str(self.project.root), "YOLO (*.pt)")
        if path:
            self.models.setCurrentIndex(-1)
            self.path.setText(path)

    def start(self):
        path = Path(self.path.text().strip())
        if self.restricted.isChecked():
            rows = [(key, name, self.table.cellWidget(i, 1).text())
                    for i, (key, name, _) in enumerate(self.rows)]
            try:
                class_prompts.check_assets()
                class_prompts.save_prompts(self.store, rows)
            except (ValueError, sqlite3.Error, OSError) as exc:
                self.status.setText(tr(self, str(exc)))
                return
            mode = ["--project-classes"]
        elif path.name.lower() == class_prompts.CHECKPOINT.name:
            self.restricted.setChecked(True)
            return
        elif not path.is_file() or path.suffix.lower() != ".pt":
            self.status.setText(tr(self, "Choose an existing .pt model."))
            return
        else:
            mode = ["--weights", str(path)]
        self.count = 0
        self.status.setText(tr(self, "Loading model..."))
        self.progress.setRange(0, 0)
        self.progress.show()
        for widget in self.controls:
            explain(widget, "Wait for auto-annotation to finish or cancel it.")
            widget.setDisabled(True)
        args = ["-u", "-X", "utf8", "-m", "app.cli", "auto-annotate",
                str(self.project.root), *mode,
                "--conf", str(self.conf.value()), "--iou", str(self.iou.value())]
        if self.scope.currentData() is not None:
            args.extend(["--image-id", str(self.scope.currentData())])
        self.process.start(sys.executable, args)

    def read_progress(self):
        while self.process.canReadLine():
            parts = bytes(self.process.readLine()).split()
            if len(parts) == 4 and parts[0] == b"PROGRESS" and all(p.isdigit() for p in parts[1:]):
                done, total, self.count = map(int, parts[1:])
                self.progress.setRange(0, total)
                self.progress.setValue(done)
                self.status.setText(tr(self, "{0} of {1} images · {2} suggestions", done, total, self.count))

    def error(self, reason):
        if reason == QProcess.FailedToStart:
            self.finish(-1)

    def finish(self, code):
        self.read_progress()
        if self.stopping:
            super().reject()
        elif code == 0 and self.count:
            self.accept()
        else:
            error = bytes(self.process.readAllStandardError()).decode(errors="replace").strip()
            detail = tr(self, error.removeprefix("Project error: "))[-500:] or self.process.errorString()
            self.status.setText(tr(self, "Prediction failed: {0}", detail)
                                if code else tr(self, "No new suggestions. Check the model or lower confidence."))
            self.progress.hide()
            for widget in self.controls:
                widget.setEnabled(True)

    def reject(self):
        if self.process.state() != QProcess.NotRunning:
            self.stopping = True
            self.process.kill()
        else:
            super().reject()
