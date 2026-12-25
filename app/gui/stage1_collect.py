"""Collection jobs, thumbnail loading and file preview."""
import math
import sqlite3
from pathlib import Path

import cv2
from app.gui import theme
from app.gui.i18n import tr
from PySide6.QtCore import Qt, QThread, QTimer, Signal, QSize, QSignalBlocker
from PySide6.QtGui import QImage, QImageReader, QPixmap, QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QDoubleSpinBox,
)

from app.core.frames import estimate_frames, extract, import_images, video_key, video_range


class ImportJob(QThread):
    progress = Signal(int)

    def __init__(self, project, sources, step=None, total=0, bounds=(0, None)):
        super().__init__()
        self.project, self.sources, self.step = project, sources, step
        self.total = total
        self.bounds = bounds
        self.processed = 0
        self.last = -1
        self.message = ""

    def checkpoint(self):
        if self.isInterruptionRequested():
            raise InterruptedError

    def position(self, n):
        if self.total:
            percent = min(99, int(100*n/self.total))
            if percent != self.last:
                self.last = percent
                self.progress.emit(percent)

    def sampled(self):
        self.processed += 1
        if self.step is None:
            self.position(self.processed)

    def run(self):
        try:
            options = dict(checkpoint=self.checkpoint, sampled=self.sampled)
            if self.step is None:
                added = import_images(self.project, self.sources, **options)
            else:
                added = extract(self.project, self.sources[0], self.step,
                                start=self.bounds[0], end=self.bounds[1],
                                position=self.position, **options)
            self.result_message = ("Added {0} images  ·  Skipped {1} duplicates", added, self.processed-added)
        except InterruptedError:
            self.result_message = ("Cancelled. No images added.",)
        except Exception as exc:
            self.result_message = ("Collection failed: {0}", str(exc))


class Thumbnails(QThread):
    ready = Signal(int, int, QImage)

    def __init__(self, generation, directory, images):
        super().__init__()
        self.generation, self.directory, self.images = generation, directory, images

    def run(self):
        for key, name, *_ in self.images:
            if self.isInterruptionRequested():
                return
            reader = QImageReader(str(self.directory / name))
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid():
                reader.setScaledSize(size.scaled(QSize(240, 160), Qt.KeepAspectRatio))
            image = reader.read()
            if image.isNull():
                import numpy as np
                try:
                    data = np.fromfile(self.directory / name, dtype=np.uint8)
                    frame = cv2.imdecode(data, cv2.IMREAD_COLOR)
                    if frame is not None:
                        h, w = frame.shape[:2]
                        image = QImage(frame.data, w, h, frame.strides[0], QImage.Format_BGR888)
                        image = image.scaled(240, 160, Qt.KeepAspectRatio).copy()
                except (OSError, cv2.error):
                    pass
            self.ready.emit(self.generation, key, image)


class Timeline(QSlider):
    bounds = (0, 0)

    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setPen(QPen(QColor(theme.ACCENT), 2))
            for index in self.bounds:
                x = 6 + round(index * (self.width() - 12) / max(1, self.maximum()))
                painter.drawLine(x, 1, x, self.height() - 2)


class Preview(QWidget):
    warning = Signal(str)

    def __init__(self):
        super().__init__()
        self.capture = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        layout = QHBoxLayout(self)
        self.screen = QLabel()
        self.screen.setAlignment(Qt.AlignCenter)
        self.screen.setFixedSize(360, 202)
        self.screen.setStyleSheet("background:" + theme.CANVAS)
        layout.addWidget(self.screen)
        controls = QVBoxLayout()
        layout.addLayout(controls, 1)
        self.name = QLabel()
        controls.addWidget(self.name)
        row = QHBoxLayout()
        controls.addLayout(row)
        self.play = QPushButton(tr(self, "Play range"))
        self.play.clicked.connect(self.toggle)
        row.addWidget(self.play)
        self.mark_in = QPushButton(tr(self, "Set In"))
        self.mark_out = QPushButton(tr(self, "Set Out"))
        self.full = QPushButton(tr(self, "Full video"))
        self.mark_in.clicked.connect(lambda: self.set_range(self.slider.value(), self.slider.bounds[1]))
        self.mark_out.clicked.connect(lambda: self.set_range(self.slider.bounds[0], self.slider.value()))
        self.full.clicked.connect(lambda: self.set_range(0, self.total - 1))
        for button in (self.mark_in, self.mark_out, self.full):
            row.addWidget(button)
        self.slider = Timeline(Qt.Horizontal)
        self.slider.valueChanged.connect(self.seek)
        self.slider.sliderPressed.connect(self.pause)
        controls.addWidget(self.slider)
        self.step = QDoubleSpinBox()
        self.step.setRange(0.001, 86400)
        self.step.setDecimals(3)
        self.step.setSingleStep(0.1)
        self.step.setValue(1)
        self.step.setSuffix(" seconds")
        self.step.valueChanged.connect(self.estimate)
        controls.addWidget(self.step)
        self.summary = QLabel()
        controls.addWidget(self.summary)
        self.extract = QPushButton("Extract frames")
        self.extract.setObjectName("primary")
        controls.addWidget(self.extract)
        self.hide()

    def reset(self):
        self.pause()
        if self.capture is not None:
            self.capture.release()
            self.capture = None
        self.hide()

    def load(self, path, project=None):
        self.reset()
        self.project = project
        self.key = video_key(path)
        saved = video_range(project, self.key) if project else None
        cap = cv2.VideoCapture(str(path))
        self.rate = cap.get(cv2.CAP_PROP_FPS)
        duration = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        self.total = int(duration) if math.isfinite(duration) else 0
        if not cap.isOpened() or not 0 < self.rate < math.inf or self.total < 1:
            cap.release()
            raise ValueError("Video has no readable frame rate or duration.")
        self.capture, self.path = cap, path
        self.name.setText(Path(path).name)
        self.slider.bounds = saved if saved and 0 <= saved[0] <= saved[1] < self.total else (0, self.total-1)
        with QSignalBlocker(self.slider):
            self.slider.setRange(0, self.total-1)
        first = self.slider.bounds[0]
        if first and not cap.set(cv2.CAP_PROP_POS_FRAMES, first):
            self.slider.bounds = (0, self.total - 1)
            self.warning.emit(tr(self, "Could not restore the saved position"))
            first = 0
        if not self.advance() or self.current != first:
            self.reset()
            raise ValueError(tr(self, "Could not decode frame {0}").format(first))
        self.show()

    def set_range(self, start, end):
        self.pause()
        if self.project:
            try:
                video_range(self.project, self.key, (start, end))
            except sqlite3.Error as exc:
                self.warning.emit(tr(self, "Cannot save video range: {0}").format(exc))
                return
        self.slider.bounds = (start, end)
        self.slider.update()
        self.estimate()

    def estimate(self):
        if self.capture is not None:
            start, end = self.slider.bounds
            current = self.slider.value()
            self.mark_in.setEnabled(current <= end)
            self.mark_out.setEnabled(current >= start)
            count = estimate_frames(self.rate, self.step.value(), start, end)
            estimate = tr(self, "1 frame") if count == 1 else tr(self, "{0} frames").format(count)
            self.summary.setText(tr(self, "Frame {0}   ·   In {1}   ·   Out {2}   ·   Estimated {3}")
                                 .format(current, start, end, estimate))

    def pause(self):
        self.timer.stop()
        self.play.setText(tr(self, "Play range"))

    def toggle(self):
        if self.timer.isActive():
            self.pause()
        else:
            start, end = self.slider.bounds
            if not start <= self.slider.value() < end:
                if not self.seek(start) or start == end:
                    return
            self.timer.start(max(1, round(1000/self.rate)))
            self.play.setText(tr(self, "Pause"))

    def seek(self, index):
        self.pause()
        if self.capture.set(cv2.CAP_PROP_POS_FRAMES, index) and self.advance():
            return True
        with QSignalBlocker(self.slider):
            self.slider.setValue(self.current)
        self.warning.emit(tr(self, "Cannot preview frame {0}").format(index))
        return False

    def advance(self):
        ok, frame = self.capture.read()
        if not ok:
            if self.timer.isActive():
                self.warning.emit(tr(self, "Playback stopped before the Out marker"))
            self.pause()
            return False
        h, w = frame.shape[:2]
        image = QImage(frame.data, w, h, frame.strides[0], QImage.Format_BGR888)
        self.screen.setPixmap(QPixmap.fromImage(image.scaled(self.screen.size(), Qt.KeepAspectRatio)))
        self.current = int(self.capture.get(cv2.CAP_PROP_POS_FRAMES))-1
        with QSignalBlocker(self.slider):
            self.slider.setValue(self.current)
        if self.current >= self.slider.bounds[1]:
            self.pause()
        self.estimate()
        return True
