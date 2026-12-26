"""Desktop training controls. Torch and Ultralytics stay in child processes."""
import codecs
from collections import deque
from time import monotonic
import json
from pathlib import Path
import re
import sqlite3
import sys

from app.gui import theme
from app.gui.disabled_help import explain
from app.gui.i18n import tr, say
from PySide6.QtCore import QPointF, QProcess, QProcessEnvironment, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from app.core.trainer import latest_dataset, metrics, run_file, saved_results, saved_runs, training_command
from app.core.revisions import is_stale


class Plot(QWidget):
    def __init__(self, caption, color, column):
        super().__init__()
        self.caption, self.color, self.column = caption, QColor(color), column
        self.samples = []
        self.empty_caption = "Waiting for first epoch"
        self.setMinimumSize(180, 126)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            panel, text, muted, grid, accent = theme.chart_colors(self)
            self.color = QColor(muted if self.column == 1 else accent)
            painter.fillRect(self.rect(), QColor(panel))
            painter.setPen(QColor(text))
            painter.drawText(12, 22, tr(self, self.caption))
            if not self.samples:
                painter.drawText(self.rect(), Qt.AlignCenter, tr(self, self.empty_caption))
                return
            values = [row[self.column] for row in self.samples]
            ceiling = max(max(values), 0.001) if self.column == 1 else 1
            painter.setPen(self.color)
            painter.drawText(self.rect().adjusted(0, 6, -12, 0),
                             Qt.AlignRight | Qt.AlignTop, f"{values[-1]:.4f}")
            width, height = self.width() - 62, self.height() - 66
            painter.setPen(QColor(muted))
            for fraction in (0, 0.5, 1):
                y = round(38 + height * (1 - fraction))
                painter.drawText(6, y + 4, f"{ceiling * fraction:.2g}")
                painter.setPen(QColor(grid))
                painter.drawLine(48, y, self.width() - 12, y)
                painter.setPen(QColor(muted))
            painter.drawText(48, self.height() - 8, tr(self, "Epoch 1"))
            last = self.samples[-1][0]
            if last > 1:
                painter.drawText(self.width() - 48, self.height() - 8, str(last))
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(self.color, 2))
            points = [QPointF(50 + width * (row[0] - 1) / max(1, last - 1),
                              38 + height * (1 - row[self.column] / ceiling))
                      for row in self.samples]
            if len(points) > 1:
                painter.drawPolyline(points)
            painter.setBrush(self.color)
            painter.drawEllipse(points[-1], 3, 3)


class TrainingPage(QWidget):
    busy = Signal(bool)

    def __init__(self):
        super().__init__()
        self.project = self.directory = self.last_export = None
        self.stop_file = None
        self.epoch_times = deque(maxlen=6)
        self.running = self.stopping = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        title = QLabel("Model training")
        title.setObjectName("title")
        header = QHBoxLayout()
        header.addWidget(title, 1)
        self.settings_toggle = QPushButton("Hide settings")
        self.settings_toggle.setCheckable(True)
        self.settings_toggle.toggled.connect(self.update_view)
        self.expand = QPushButton("Expand log")
        self.expand.setCheckable(True)
        self.expand.toggled.connect(self.update_view)
        self.history = QComboBox()
        self.history.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.history.setMinimumContentsLength(24)
        self.history.currentIndexChanged.connect(self.review_run)
        self.history.hide()
        header.addWidget(self.history)
        header.addWidget(self.settings_toggle)
        header.addWidget(self.expand)
        layout.addLayout(header)
        self.dataset_warning = QLabel()
        self.dataset_warning.setWordWrap(True)
        self.dataset_warning.setObjectName("warning")
        self.dataset_warning.hide()
        layout.addWidget(self.dataset_warning)
        body = QHBoxLayout()
        body.setSpacing(20)
        layout.addLayout(body, 1)
        self.form = QWidget()
        self.form.setObjectName("panel")
        form = QFormLayout(self.form)
        form.setContentsMargins(16, 16, 16, 16)
        form.setSpacing(12)
        body.addWidget(self.form, 2)
        self.dataset = QLineEdit()
        self.dataset.setPlaceholderText("Select data.yaml")
        self.dataset.textChanged.connect(self.dataset.setToolTip)
        self.dataset.editingFinished.connect(self.check_dataset)
        picker = QHBoxLayout()
        picker.addWidget(self.dataset, 1)
        browse = QPushButton("Browse")
        browse.clicked.connect(self.browse)
        picker.addWidget(browse)
        form.addRow("Dataset", picker)
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.addItems([f"yolo{version}{size}.yaml" for version in (11, 12)
                             for size in "nsmlx"])
        self.model.setToolTip("Use a model YAML to train from scratch or enter a trusted .pt path.")
        form.addRow("Base model", self.model)
        self.device = QComboBox()
        self.device.addItem("Auto", "auto")
        self.device.addItem("CPU", "cpu")
        form.addRow("Device", self.device)

        def number(label, default, low, high, step=1):
            control = QSpinBox()
            control.setRange(low, high)
            control.setValue(default)
            control.setSingleStep(step)
            form.addRow(label, control)
            return control

        self.epochs = number("Epochs", 50, 1, 10000)
        self.batch = number("Batch size", 2, 1, 4096)
        self.size = number("Image size", 640, 32, 8192, 32)
        self.workers = number("Workers", 0, 0, 64)
        self.patience = number("Patience", 20, 0, 10000)
        self.patience.setToolTip("Stop after this many epochs without improvement. Zero disables early stopping.")
        self.monitor = monitor = QVBoxLayout()
        body.addLayout(monitor, 3)
        plots = QHBoxLayout()
        self.plots = [Plot("Box loss", theme.MUTED, 1), Plot("mAP50-95", theme.ACCENT, 2)]
        for plot in self.plots:
            plots.addWidget(plot)
        monitor.addLayout(plots, 2)
        log_header = QHBoxLayout()
        self.log_title = QLabel("Training log")
        log_header.addWidget(self.log_title, 1)
        self.latest = QPushButton("Jump to latest")
        self.latest.clicked.connect(self.jump_to_latest)
        log_header.addWidget(self.latest)
        monitor.addLayout(log_header)
        self.log = QPlainTextEdit()
        self.follow_log = True
        self.updating_log = False
        bar = self.log.verticalScrollBar()
        bar.valueChanged.connect(self.scroll_changed)
        bar.rangeChanged.connect(self.follow_bottom)
        self.log.setReadOnly(True)
        self.log.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.log.setMaximumBlockCount(10000)
        monitor.addWidget(self.log, 3)
        self.progress = QProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        footer.addWidget(self.status, 1)
        self.folder = QPushButton("Open run folder")
        self.folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.directory))))
        self.folder.hide()
        self.use_model = QPushButton("Use in Detection")
        self.use_model.hide()
        self.stop = QPushButton("Stop")
        self.stop.clicked.connect(self.interrupt)
        explain(self.stop, "Start training first.")
        explain(self.form, "Wait for training to finish or stop it.")
        self.stop.setEnabled(False)
        self.start = QPushButton("Start training")
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.begin)
        for button in (self.folder, self.use_model, self.stop, self.start):
            footer.addWidget(button)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)
        self.pending = ""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_log)
        self.process.finished.connect(self.finish)
        self.process.errorOccurred.connect(self.error)
        self.probe = QProcess(self)
        self.probe.finished.connect(self.add_devices)
        self.probe.errorOccurred.connect(self.probe_error)
        self.probed = False
        self.devices_ready = False

    def update_view(self):
        expanded = self.expand.isChecked()
        hidden = self.settings_toggle.isChecked()
        self.monitor.setStretch(0, 0 if expanded else 2)
        self.settings_toggle.setVisible(not expanded)
        self.settings_toggle.setText(tr(self, "Show settings" if hidden else "Hide settings"))
        self.expand.setText(tr(self, "Restore layout" if expanded else "Expand log"))
        self.form.setVisible(not hidden and not expanded)
        for plot in self.plots:
            plot.setVisible(not expanded)

    def add_devices(self):
        try:
            names = json.loads(bytes(self.probe.readAllStandardOutput()))
            if not isinstance(names, list):
                raise ValueError
        except ValueError:
            self.probe_error()
            return
        for index, name in enumerate(names):
            self.device.addItem(f"GPU {index}  {name}", str(index))
        self.devices_ready = True
        self.translate_device()

    def probe_error(self, *_):
        self.device.setToolTip(tr(self, "GPU discovery failed. Check the PyTorch installation."))

    def translate_device(self):
        if self.progress.property("savedEpochs"):
            self.progress.setFormat(tr(self, "Last recorded epoch %v of %m"))
        label = "Auto (GPU 0)" if self.device.count() > 2 else "Auto (CPU)" if self.devices_ready else "Auto"
        self.device.setItemText(0, tr(self, label))
        for plot in self.plots:
            plot.update()

    def load(self, project, exported=None):
        if self.running:
            return
        changed = self.project != project
        if not self.probed:
            self.probed = True
            self.probe.start(sys.executable, ["-m", "app.core.train_worker", "--devices"])
        if changed:
            self.expand.setChecked(False)
            self.settings_toggle.setChecked(False)
            self.project = project
            self.last_export = self.directory = None
            self.dataset.clear()
            self.reset()
        if exported and exported != self.last_export and exported.is_file():
            self.last_export = exported
            self.dataset.setText(str(exported))
            self.status.clear()
        elif not self.dataset.text():
            try:
                self.dataset.setText(str(latest_dataset(project) or ""))
            except OSError as error:
                say(self.status, str(error))
        if not self.dataset.text() and self.directory is None:
            say(self.status, "Export a YOLO dataset or choose a data.yaml file.")
        self.check_dataset()
        if changed:
            self.populate_history()
            if self.history.count():
                self.review_run(0)

    def populate_history(self, current=None):
        self.history.blockSignals(True)
        self.history.clear()
        for directory in saved_runs(self.project):
            self.history.addItem(directory.name, directory)
        self.history.setCurrentIndex(self.history.findData(current) if current else 0)
        self.history.blockSignals(False)
        self.history.setVisible(self.history.count() > 0)

    def review_run(self, index):
        if self.running or index < 0:
            return
        self.reset()
        self.directory = self.history.itemData(index)
        target, samples = saved_results(self.directory)
        self.folder.show()
        self.use_model.setVisible(bool(run_file(self.directory, "weights/best.pt")))
        say(self.status, "Previous run {0} · Exit status unknown. Console output was not saved.",
            self.directory.name)
        self.progress.setVisible(bool(samples and target and target >= samples[-1][0]))
        for plot in self.plots:
            plot.empty_caption = "No saved metrics"
            plot.samples = [row[:3] for row in samples]
            plot.update()
        if not samples:
            say(self.log_title, "Previous run · No readable epoch metrics")
            return
        epoch = samples[-1][0]
        self.progress.setMaximum(max(epoch, target or epoch))
        self.progress.setValue(epoch)
        self.progress.setProperty("savedEpochs", True)
        self.progress.setFormat(tr(self, "Last recorded epoch %v of %m"))
        rows = []
        for epoch, *values in samples:
            fields = ["—" if value is None else f"{value:.5f}" for value in values]
            rows.append(f"{epoch}\t" + "\t".join(fields))
        self.append_log("\n".join(rows))
        self.log_title.setWordWrap(True)
        say(self.log_title, "Previous run · Epoch / Box loss / mAP50-95 / Precision / Recall / mAP50")

    def check_dataset(self):
        try:
            stale = self.project and is_stale(self.project, self.dataset.text().strip())
        except (ValueError, OSError, sqlite3.Error):
            say(self.dataset_warning, "Cannot verify the dataset version. Check the export folder.")
            self.dataset_warning.show()
            return
        self.dataset_warning.setVisible(bool(stale))
        if stale:
            say(self.dataset_warning, "Project data changed since export. Export again to train on the latest edits.")

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, tr(self, "Select dataset"), str(self.project.root),
                                              tr(self, "YOLO dataset (*.yaml *.yml)"))
        if path:
            self.dataset.setText(path)
            self.status.clear()
            self.check_dataset()

    def reset(self):
        self.follow_log = True
        self.log.clear()
        say(self.log_title, "Training log")
        self.progress.show()
        self.progress.setMaximum(100)
        self.folder.hide()
        self.use_model.hide()
        self.status.clear()
        self.epoch_times.clear()
        self.progress.setProperty("savedEpochs", False)
        self.progress.resetFormat()
        self.progress.setValue(0)
        for plot in self.plots:
            plot.empty_caption = "Waiting for first epoch"
            plot.samples = []
            plot.update()

    def begin(self):
        if self.running:
            return
        self.check_dataset()
        try:
            directory, args, env = training_command(
                self.project, Path(self.dataset.text().strip()), self.model.currentText(),
                self.epochs.value(), self.batch.value(), self.workers.value(),
                self.device.currentData(), self.size.value(), self.patience.value())
        except (ValueError, OSError) as error:
            say(self.status, str(error))
            return
        self.reset()
        self.history.hide()
        self.decoder.reset()
        self.pending = ""
        self.settings_toggle.setChecked(True)
        self.directory = directory
        self.stop_file = Path(env["VISION_STOP_FILE"]) if env.get("VISION_STOP_FILE") else None
        self.running, self.stopping = True, False
        self.busy.emit(True)
        self.form.setEnabled(False)
        explain(self.start, "Wait for training to finish or stop it.")
        self.start.setEnabled(False)
        self.stop.setEnabled(True)
        say(self.status, "Preparing model and dataset...")
        self.progress.setMaximum(self.epochs.value())
        self.progress.setFormat(tr(self, "Epoch %v of %m"))
        environment = QProcessEnvironment()
        for key, value in env.items():
            environment.insert(key, value)
        self.process.setProcessEnvironment(environment)
        self.timer.start()
        self.process.start(args[0], args[1:])

    def scroll_changed(self, value):
        if not self.updating_log:
            self.follow_log = value == self.log.verticalScrollBar().maximum()

    def follow_bottom(self):
        # Layout changes can move the bottom even without new output.
        if self.follow_log and not self.updating_log:
            bar = self.log.verticalScrollBar()
            bar.setValue(bar.maximum())

    def jump_to_latest(self):
        self.follow_log = True
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.log.horizontalScrollBar().setValue(0)

    def append_log(self, text):
        vertical = self.log.verticalScrollBar()
        horizontal = self.log.horizontalScrollBar()
        x, y = horizontal.value(), vertical.value()
        self.updating_log = True
        removed = max(0, self.log.blockCount() + text.count("\n") + 1
                      - self.log.maximumBlockCount())
        self.log.appendPlainText(text)
        vertical.setValue(vertical.maximum() if self.follow_log else max(0, y - removed))
        horizontal.setValue(x)
        self.updating_log = False

    def read_log(self, final=False):
        # Qt can split a line anywhere, including inside a UTF-8 character or color code.
        data = bytes(self.process.readAllStandardOutput())
        text = self.pending + self.decoder.decode(data, final=final)
        lines = re.split(r"[\r\n]+", text)
        self.pending = "" if final else lines.pop()
        clean = [re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line).rstrip() for line in lines]
        previous = self.log.document().lastBlock().text()
        kept = []
        for line in clean:
            if not line or (line == previous and re.search(r"100%\s*[|━]", line)):
                continue
            kept.append(line)
            previous = line
        output = "\n".join(kept)
        if output:
            self.append_log(output)

    def update_remaining(self, epoch):
        # Measure completed intervals only, excluding startup and repeated CSV polls.
        now = monotonic()
        if not self.epoch_times or epoch > self.epoch_times[-1][0]:
            self.epoch_times.append((epoch, now))
        first, start = self.epoch_times[0]
        last, end = self.epoch_times[-1]
        if last >= self.progress.maximum():
            say(self.status, "Finishing training...")
        elif last - first < 2:
            say(self.status, "Training  /  {0} · Estimating time remaining...", self.directory.name)
        else:
            seconds = (end - start) / (last - first) * (self.progress.maximum() - last)
            minutes, seconds = divmod(max(1, round(seconds - (now - end))), 60)
            say(self.status, "Training  /  {0} · About {1} min {2} s remaining",
                self.directory.name, minutes, seconds)

    def refresh(self):
        samples = metrics(self.directory)
        if samples:
            self.progress.setValue(samples[-1][0])
            if self.running and not self.stopping:
                self.update_remaining(samples[-1][0])
            for plot in self.plots:
                plot.samples = samples
                plot.update()

    def interrupt(self):
        if not self.running:
            return
        if not self.stopping and self.stop_file:
            self.stopping = True
            self.stop.setText(tr(self, "Force stop"))
            try:
                self.stop_file.touch()
            except OSError as exc:
                say(self.status, "Could not request a safe stop. {0}", str(exc))
                return
            say(self.status, "Stopping after this epoch. Force stop may discard progress.")
            return
        self.stopping = True
        explain(self.stop, "Stopping training...")
        self.stop.setEnabled(False)
        say(self.status, "Stopping training...")
        self.process.kill()

    def error(self, reason):
        if reason == QProcess.FailedToStart:
            self.append_log(self.process.errorString())
            self.finish(-1)

    def finish(self, code):
        self.timer.stop()
        self.read_log(final=True)
        self.running = False
        if self.stop_file:
            try:
                self.stop_file.unlink(missing_ok=True)
            except OSError as exc:
                self.append_log(str(exc))
            self.stop_file = None
        self.refresh()
        self.folder.setVisible(self.directory.is_dir())
        best = self.directory / "weights" / "best.pt"
        self.use_model.setVisible(best.is_file() and code == 0)
        if self.stopping:
            say(self.status, "Training stopped. Check the run folder for completed checkpoints.")
        elif code == 0 and best.is_file():
            say(self.status, "Best model saved to runs/{0}/weights/best.pt", self.directory.name)
        else:
            say(self.status, "Training failed. Check the training log.")
        explain(self.stop, "Start training first.")
        self.stop.setEnabled(False)
        self.stop.setText(tr(self, "Stop"))
        self.start.setEnabled(True)
        self.form.setEnabled(True)
        self.settings_toggle.setChecked(False)
        self.populate_history(self.directory)
        self.busy.emit(False)
