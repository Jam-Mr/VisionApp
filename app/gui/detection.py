"""Local inference with a bounded, latest-frame preview."""
from pathlib import Path
from time import monotonic

from app.gui import theme
from app.gui.disabled_help import explain
from app.gui.i18n import tr, say
from PySide6.QtCore import QRect, QUrl, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget, QCheckBox, QDialog,
    QDialogButtonBox, QPlainTextEdit,
)

from app.core.detector import latest_weights
from app.core.inference_process import preview_frames
from app.core.ros import BridgeError, defaults, ros2_available


class Detector(QThread):
    def __init__(self, project, source, weights, confidence, iou, ros=None):
        super().__init__()
        self.ros = ros
        self.args = project, source, weights, confidence, iou
        self.latest = None
        self.message = "Video finished"

    def run(self):
        found = False
        previous = None
        fps = 0
        try:
            options = {"ros": self.ros} if self.ros else {}
            frames = preview_frames(*self.args, self.isInterruptionRequested, **options)
            for index, (frame, counts) in enumerate(frames, 1):
                if self.isInterruptionRequested():
                    frames.close()
                    break
                now = monotonic()
                if previous is not None:
                    instant = 1 / max(0.0001, now - previous)
                    fps = 0.8 * fps + 0.2 * instant if fps else instant
                previous = now
                height, width = frame.shape[:2]
                image = QImage(frame.data, width, height, frame.strides[0], QImage.Format_BGR888)
                # Replace one snapshot so a slow display never queues stale frames.
                found = found or bool(counts)
                self.latest = index, image.copy(), fps, counts, found
            if self.latest and not found:
                self.message = (f"Video finished. No detections at {self.args[3]:.0%} confidence. "
                                "Check the model and validation scores.")
        except BridgeError as error:
            self.message = self.tr("ROS2 bridge failed: {0}").format(error)
        except Exception as error:
            # Never echo stream credentials from backend exceptions.
            if isinstance(self.args[1], str) and self.args[1].lower().startswith("rtsp://"):
                self.message = "Stream failed. Check the address, connection and model."
            else:
                self.message = f"Detection failed: {error}"
        if self.isInterruptionRequested():
            self.message = "Detection stopped"


class Preview(QWidget):
    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.setMinimumSize(280, 180)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), QColor(theme.CANVAS))
            if self.image.isNull():
                painter.setPen(QColor(theme.MUTED))
                painter.drawText(self.rect(), Qt.AlignCenter, tr(self, "Start detection to preview frames"))
                return
            target = QRect(self.image.rect())
            target.setSize(self.image.size().scaled(self.size(), Qt.KeepAspectRatio))
            target.moveCenter(self.rect().center())
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(target, self.image)


class DetectionPage(QWidget):
    busy = Signal(bool)

    def __init__(self):
        super().__init__()
        self.project = self.job = None
        self.suggested = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        header = QHBoxLayout()
        title = QLabel("Live detection")
        title.setObjectName("title")
        header.addWidget(title, 1)
        self.expand = QPushButton("Expand preview")
        self.expand.setCheckable(True)
        self.expand.toggled.connect(self.toggle)
        header.addWidget(self.expand)
        layout.addLayout(header)
        self.controls = QWidget()
        explain(self.controls, "Stop detection before changing settings.")
        self.controls.setObjectName("panel")
        form = QFormLayout(self.controls)
        form.setContentsMargins(16, 16, 16, 16)
        form.setSpacing(12)
        layout.addWidget(self.controls)
        model = QHBoxLayout()
        self.weights = QLineEdit()
        self.weights.setPlaceholderText("Select a trusted .pt checkpoint")
        self.weights.textChanged.connect(self.weights.setToolTip)
        model.addWidget(self.weights, 1)
        browse = QPushButton("Browse model")
        browse.clicked.connect(self.pick_model)
        model.addWidget(browse)
        form.addRow("Model", model)
        source = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.addItems(["Video file", "Camera", "RTSP stream"])
        source.addWidget(self.kind)
        self.video = QLineEdit()
        self.video.setPlaceholderText("Select a video file")
        self.camera = QSpinBox()
        self.camera.setRange(0, 99)
        self.camera.setPrefix("Camera index  ")
        self.address = QLineEdit()
        self.address.setPlaceholderText("rtsp://host/path")
        self.address.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        for field in (self.video, self.camera, self.address):
            source.addWidget(field, 1)
        self.browse = QPushButton("Browse video")
        self.browse.clicked.connect(self.pick_video)
        source.addWidget(self.browse)
        self.kind.currentIndexChanged.connect(self.change_source)
        self.change_source(0)
        form.addRow("Source", source)
        options = QHBoxLayout()
        self.confidence, self.iou = QDoubleSpinBox(), QDoubleSpinBox()
        for control, label, value in ((self.confidence, "Confidence", 0.25), (self.iou, "IoU", 0.45)):
            control.setRange(0, 1)
            control.setSingleStep(0.05)
            control.setValue(value)
            options.addWidget(QLabel(label))
            options.addWidget(control)
            options.addSpacing(12)
        self.iou.setToolTip(tr(self, "Lower IoU suppresses duplicate boxes more aggressively but may hide genuinely overlapping objects."))
        options.addStretch()
        self.ros_config = defaults()
        self.ros = QCheckBox(tr(self, "Publish to ROS2"))
        explain(self.ros, "ROS2 not found. Set up ROS2 and restart Vision Studio.")
        self.ros.setEnabled(ros2_available())
        if not self.ros.isEnabled():
            self.ros.setToolTip(tr(self, "ROS2 not found"))
        output = QHBoxLayout()
        output.addWidget(self.ros)
        if not self.ros.isEnabled():
            output.addWidget(QLabel(tr(self, "ROS2 not found")))
        settings = QPushButton(tr(self, "ROS2 settings"))
        settings.clicked.connect(self.configure_ros)
        output.addWidget(settings)
        output.addStretch()
        form.addRow("Thresholds", options)
        form.addRow("Output", output)
        self.problem = QLabel()
        self.problem.setObjectName("warning")
        self.problem.setWordWrap(True)
        form.addRow(self.problem)
        self.preview = Preview()
        layout.addWidget(self.preview, 1)
        self.stats = QLabel()
        self.stats.setTextFormat(Qt.PlainText)
        self.stats.setWordWrap(True)
        layout.addWidget(self.stats)
        footer = QHBoxLayout()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        footer.addWidget(self.status, 1)
        self.stop = QPushButton("Stop")
        explain(self.stop, "Start detection first.")
        self.stop.setEnabled(False)
        self.stop.clicked.connect(self.interrupt)
        self.start = QPushButton("Start detection")
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.begin)
        footer.addWidget(self.stop)
        footer.addWidget(self.start)
        layout.addLayout(footer)
        self.timer = QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.display)
        for field in (self.weights, self.video, self.address):
            field.textChanged.connect(self.reset_results)
        for field in (self.camera, self.confidence, self.iou):
            field.valueChanged.connect(self.reset_results)
        self.kind.currentIndexChanged.connect(self.reset_results)
        self.preflight()

    def configure_ros(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(tr(self, "ROS2 settings"))
        form = QFormLayout(dialog)
        domain = QSpinBox()
        domain.setRange(0, 232)
        value = self.ros_config["domain"]
        domain.setValue(int(value) if value.isdecimal() else 0)
        form.addRow(tr(self, "Domain ID"), domain)
        fields = {}
        for key, label in zip(self.ros_config["topics"], (
                tr(self, "Detections"), tr(self, "JSON detections"), tr(self, "Raw image"),
                tr(self, "Annotated image"), tr(self, "Status"))):
            fields[key] = QLineEdit(self.ros_config["topics"][key])
            form.addRow(label, fields[key])
        checks = {}
        for key, label in (("publish_json", tr(self, "Publish JSON detections")),
                           ("images_reliable", tr(self, "Reliable images")),
                           ("detections_reliable", tr(self, "Reliable detections"))):
            checks[key] = QCheckBox(label)
            checks[key].setChecked(self.ros_config[key])
            form.addRow(checks[key])
        commands = QPlainTextEdit()
        commands.setReadOnly(True)
        commands.setFixedHeight(100)
        form.addRow(tr(self, "Check output"), commands)

        def refresh():
            commands.setPlainText(f"export ROS_DOMAIN_ID={domain.value()}\nros2 topic list\n"
                                  f"ros2 topic echo {fields['detections'].text()}\nrqt_image_view")

        fields["detections"].textChanged.connect(refresh)
        domain.valueChanged.connect(refresh)
        refresh()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Cancel).setText(tr(self, "Cancel"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec():
            self.ros_config = dict(domain=str(domain.value()),
                                   topics={k: v.text().strip() for k, v in fields.items()},
                                   **{k: v.isChecked() for k, v in checks.items()})

    def load(self, project):
        if self.project != project:
            self.project = project
            self.ros.setChecked(False)
            self.video.clear()
            self.address.clear()
            self.weights.clear()
            self.kind.setCurrentIndex(0)
            self.expand.setChecked(False)
            self.clear_preview()
            self.status.clear()
            self.suggested = None
        try:
            newest = latest_weights(project)
        except OSError as error:
            say(self.status, str(error))
            return
        if not self.weights.text() or self.weights.text() == str(self.suggested):
            self.weights.setText(str(newest) if newest else "")
        self.suggested = newest
        self.preflight()

    def clear_preview(self):
        self.preview.image = QImage()
        self.preview.update()
        self.stats.clear()
        self.frame = 0

    def reset_results(self):
        if self.job is None:
            self.clear_preview()
            self.status.clear()
            self.preflight()

    def toggle(self, expanded):
        self.controls.setVisible(not expanded)
        self.expand.setText(tr(self, "Show settings" if expanded else "Expand preview"))
        self.preview.update()

    def change_source(self, index):
        for i, field in enumerate((self.video, self.camera, self.address)):
            field.setVisible(i == index)
        self.browse.setVisible(index == 0)

    def pick_model(self):
        path, _ = QFileDialog.getOpenFileName(self, tr(self, "Choose trusted weights"),
                                              str(self.project.root / "runs"), tr(self, "YOLO weights (*.pt)"))
        if path:
            self.weights.setText(path)
            self.status.clear()

    def pick_video(self):
        path, _ = QFileDialog.getOpenFileName(self, tr(self, "Open video"), self.window().video_folder(),
                                              tr(self, "Video (*.mp4 *.avi *.mov *.mkv *.webm *.m4v);;All files (*)"))
        if path:
            self.window().remember_video(path)
            self.video.setText(path)

    def preflight(self):
        weights = Path(self.weights.text().strip())
        index = self.kind.currentIndex()
        source = (self.video.text().strip(), self.camera.value(), self.address.text().strip())[index]
        issues = []
        if not weights.is_file() or weights.suffix.lower() != ".pt":
            issues.append("Choose an existing .pt model.")
        if index == 0 and not Path(source).is_file():
            issues.append("Choose an existing video file.")
        elif index == 2 and (not source.lower().startswith("rtsp://")
                             or not QUrl(source).isValid() or not QUrl(source).host()):
            issues.append("Enter an RTSP address starting with rtsp://")
        issue = issues[0] if issues else ""
        explain(self.start, *issues)
        say(self.problem, issue)
        self.problem.setVisible(bool(issue))
        self.start.setEnabled(not issue and self.job is None)
        return None if issue else (source, weights)

    def begin(self):
        if self.job:
            return
        inputs = self.preflight()
        if inputs:
            source, weights = inputs
            self.clear_preview()
            explain(self.start, "Detection is already running. Stop it before restarting.")
            self.controls.setEnabled(False)
            self.start.setEnabled(False)
            self.stop.setEnabled(True)
            self.busy.emit(True)
            say(self.status, "Loading model and opening source...")
            self.job = Detector(self.project, source, weights, self.confidence.value(), self.iou.value(),
                                self.ros_config if self.ros.isChecked() else None)
            self.job.finished.connect(self.finish)
            self.timer.start()
            self.job.start()
            return
        self.expand.setChecked(False)

    def display(self):
        snapshot = self.job.latest if self.job else None
        if snapshot is None or snapshot[0] == self.frame:
            return
        self.frame, self.preview.image, fps, counts, found = snapshot
        self.preview.update()
        summary = "    ".join(f"{name}  {n}" for name, n in sorted(counts.items()))
        say(self.stats, "{0:.1f} FPS    /    Frame {1}    /    Objects {2}    {3}",
            fps, self.frame, sum(counts.values()), summary)
        if self.stop.isEnabled():
            if found:
                say(self.status, "Detecting")
            else:
                say(self.status, "No detections at {0:.0%} confidence.", self.confidence.value())

    def interrupt(self):
        if self.job:
            explain(self.stop, "Stopping detection...")
            explain(self.start, "Stopping detection...")
            self.stop.setEnabled(False)
            say(self.status, "Stopping detection...")
            self.job.requestInterruption()

    def finish(self):
        self.timer.stop()
        self.display()
        message = self.job.message
        if message.startswith("Video finished. No detections"):
            say(self.status, "Video finished. No detections at {0:.0%} confidence. Check the model and validation scores.",
                self.confidence.value())
        elif message.startswith(("Detection failed: ", "ROS2 bridge failed: ")):
            prefix, _, detail = message.partition(": ")
            say(self.status, prefix + ": {0}", detail)
        else:
            say(self.status, message)
        self.job.deleteLater()
        self.job = None
        self.controls.setEnabled(True)
        explain(self.stop, "Start detection first.")
        self.stop.setEnabled(False)
        self.preflight()
        self.busy.emit(False)
