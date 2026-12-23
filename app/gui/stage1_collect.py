"""Collection jobs, thumbnail loading and file preview."""
import math
from pathlib import Path

import cv2
from PySide6.QtCore import Qt, QThread, QTimer, Signal, QSize
from PySide6.QtGui import QImage, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QDoubleSpinBox,
)

from app.core.frames import extract, import_images


class ImportJob(QThread):
    progress = Signal(int)

    def __init__(self, project, sources, step=None, total=0):
        super().__init__()
        self.project, self.sources, self.step = project, sources, step
        self.total = total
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
                                position=self.position, **options)
            self.message = f"Added {added} images  ·  Skipped {self.processed-added} duplicates"
        except InterruptedError:
            self.message = "Cancelled. No images added."
        except Exception as exc:
            self.message = f"Collection failed: {exc}"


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


class Preview(QWidget):
    def __init__(self):
        super().__init__()
        self.capture = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        layout = QHBoxLayout(self)
        self.screen = QLabel()
        self.screen.setAlignment(Qt.AlignCenter)
        self.screen.setFixedSize(360, 202)
        self.screen.setStyleSheet("background:#090f18")
        layout.addWidget(self.screen)
        controls = QVBoxLayout()
        layout.addLayout(controls, 1)
        self.name = QLabel()
        controls.addWidget(self.name)
        self.play = QPushButton("Play")
        self.play.clicked.connect(self.toggle)
        controls.addWidget(self.play)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.sliderMoved.connect(self.seek)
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

    def load(self, path):
        self.reset()
        cap = cv2.VideoCapture(str(path))
        self.rate = cap.get(cv2.CAP_PROP_FPS)
        self.total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not cap.isOpened() or not 0 < self.rate < math.inf or self.total < 1:
            cap.release()
            raise ValueError("Video has no readable frame rate or duration.")
        self.capture, self.path = cap, path
        self.name.setText(Path(path).name)
        self.slider.setRange(0, self.total-1)
        self.estimate()
        if not self.advance():
            self.reset()
            raise ValueError("Could not decode the first frame.")
        self.show()

    def estimate(self):
        if self.capture is not None:
            count = 1 + math.floor((self.total-1) / max(1, self.rate*self.step.value()))
            self.summary.setText(f"Estimated {count} frames before duplicate checks")

    def pause(self):
        self.timer.stop()
        self.play.setText("Play")

    def toggle(self):
        if self.timer.isActive():
            self.pause()
        else:
            if self.slider.value() == self.total - 1:
                self.seek(0)
            self.timer.start(max(1, round(1000/self.rate)))
            self.play.setText("Pause")

    def seek(self, index):
        self.capture.set(cv2.CAP_PROP_POS_FRAMES, index)
        self.advance()

    def advance(self):
        ok, frame = self.capture.read()
        if not ok:
            self.pause()
            return False
        h, w = frame.shape[:2]
        image = QImage(frame.data, w, h, frame.strides[0], QImage.Format_BGR888)
        self.screen.setPixmap(QPixmap.fromImage(image.scaled(self.screen.size(), Qt.KeepAspectRatio)))
        self.slider.setValue(int(self.capture.get(cv2.CAP_PROP_POS_FRAMES))-1)
        return True
