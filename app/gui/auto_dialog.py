"""Choose trusted weights and run the CLI without importing the model in Qt."""
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import (
    QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QProgressBar, QPushButton,
)

from app.core.detector import latest_weights
from app.gui.i18n import tr


class AutoDialog(QDialog):
    def __init__(self, parent, project):
        super().__init__(parent)
        self.project = project
        self.setProperty("uiLanguage", parent.window().property("uiLanguage"))
        self.setWindowTitle(tr(self, "Auto-annotate"))
        self.setMinimumWidth(496)
        form = QFormLayout(self)
        form.setContentsMargins(24, 24, 24, 24)
        form.setSpacing(12)
        self.status = QLabel(tr(self, "Only unlabeled images are scanned. Review predictions before export."))
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        form.addRow(self.status)
        picker = QHBoxLayout()
        self.path = QLineEdit(str(latest_weights(project) or ""))
        self.path.setPlaceholderText(tr(self, "Select a trusted .pt checkpoint"))
        picker.addWidget(self.path, 1)
        self.browse = QPushButton(tr(self, "Browse"))
        self.browse.clicked.connect(self.choose)
        picker.addWidget(self.browse)
        form.addRow(tr(self, "Model"), picker)
        self.conf = QDoubleSpinBox()
        self.conf.setRange(0.01, 1.0)
        self.conf.setValue(0.5)
        self.conf.setSingleStep(0.05)
        form.addRow(tr(self, "Confidence"), self.conf)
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
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read_progress)
        self.process.finished.connect(self.finish)
        self.process.errorOccurred.connect(self.error)
        self.stopping = False
        self.count = 0

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, tr(self, "Choose trusted weights"),
                                              str(self.project.root), "YOLO (*.pt)")
        if path:
            self.path.setText(path)

    def start(self):
        path = Path(self.path.text().strip())
        if not path.is_file() or path.suffix.lower() != ".pt":
            self.status.setText(tr(self, "Choose an existing .pt model."))
            return
        self.count = 0
        self.status.setText(tr(self, "Loading model..."))
        self.progress.setRange(0, 0)
        self.progress.show()
        for widget in (self.run, self.path, self.browse, self.conf):
            widget.setDisabled(True)
        self.process.start(sys.executable, ["-u", "-X", "utf8", "-m", "app.cli", "auto-annotate",
                                           str(self.project.root), "--weights", str(path),
                                           "--conf", str(self.conf.value())])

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
            self.status.setText(tr(self, "Prediction failed: {0}", error[-500:] or self.process.errorString())
                                if code else tr(self, "No new suggestions. Check the model or lower confidence."))
            self.progress.hide()
            for widget in (self.run, self.path, self.browse, self.conf):
                widget.setEnabled(True)

    def reject(self):
        if self.process.state() != QProcess.NotRunning:
            self.stopping = True
            self.process.kill()
        else:
            super().reject()
