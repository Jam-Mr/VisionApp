import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from app.core.detector import latest_weights, preview_frames
from app.core.project import Project
from app.gui.workspace import Workspace


def test_inference_worker_error(tmp_path):
    from app.core.inference_process import preview_frames as run_worker
    with pytest.raises(RuntimeError, match="Missing weights"):
        list(run_worker(None, 0, tmp_path / "absent.pt", 0.25, 0.7, lambda: False))


def test_lightweight_gui_startup():
    import subprocess
    import sys
    subprocess.run([sys.executable, "-c", """
import sys
from PySide6.QtWidgets import QApplication
from app.gui.workspace import Workspace
app = QApplication([])
window = Workspace()
window.show()
app.processEvents()
assert not {"torch", "ultralytics", "rclpy"}.intersection(sys.modules)
window.close()
"""], env=dict(os.environ, QT_QPA_PLATFORM="offscreen"), check=True, timeout=30)


def test_preview_releases_capture(tmp_path, monkeypatch):
    import cv2

    class Source:
        released = False

        def isOpened(self):
            return True

        def get(self, prop):
            return 30

        def read(self):
            return False, None

        def release(self):
            self.released = True

    cap = Source()
    monkeypatch.setattr(cv2, "VideoCapture", lambda *args: cap)
    monkeypatch.setattr("app.core.detector._model", lambda *args: object())
    with pytest.raises(ValueError, match="No frame"):
        list(preview_frames(None, 0, tmp_path / "x.pt", 0.3, 0.7, lambda: False))
    assert cap.released


def test_detection_page(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    project = Project.create(tmp_path / "demo")
    assert latest_weights(project) is None
    old = project.root / "runs/train/weights/best.pt"
    new = project.root / "runs/train2/weights/best.pt"
    for path in (old, new):
        path.parent.mkdir(parents=True)
        path.touch()
    os.utime(old, (1, 1))
    assert latest_weights(project) == new
    window = Workspace()
    page = window.detection
    observed = []

    def frames(project, source, weights, confidence, iou, cancelled):
        observed.append((source, weights, confidence, iou))
        if isinstance(source, str):
            raise RuntimeError(source)
        for _ in range(3):
            yield np.zeros((30, 60, 3), np.uint8), {"box": 2}

    monkeypatch.setattr("app.gui.detection.preview_frames", frames)
    try:
        window.open_project(project.root)
        window.detect_button.click()
        assert page.weights.text() == str(new)
        page.start.click()
        assert page.job is None
        page.kind.setCurrentIndex(1)
        page.camera.setValue(2)
        page.confidence.setValue(0.4)
        page.start.click()
        assert not window.sidebar.isEnabled()
        assert page.job.wait(3000)
        app.processEvents()
        assert observed == [(2, new, 0.4, 0.7)]
        assert page.frame == 3 and page.preview.image.width() == 60
        assert "Objects 2" in page.stats.text()
        assert window.sidebar.isEnabled()
        page.kind.setCurrentIndex(2)
        page.address.setText("rtsp://test:example@localhost/demo")
        page.start.click()
        assert page.job.wait(3000)
        app.processEvents()
        assert "failed" in page.status.text()
        assert "example" not in page.status.text()

        def blocking(*args):
            while not args[-1]():
                time.sleep(0.01)
            yield from ()

        monkeypatch.setattr("app.gui.detection.preview_frames", blocking)
        page.start.click()
        page.expand.click()
        assert page.controls.isHidden()
        page.stop.click()
        assert page.job.wait(3000)
        app.processEvents()
        assert page.job is None and "stopped" in page.status.text()
        window.open_project(tmp_path / "other", create=True)
        window.detect_button.click()
        assert not page.address.text() and not page.weights.text()
    finally:
        window.close()


def test_video_without_predictions(monkeypatch):
    from app.gui.detection import Detector

    def frames(*args):
        yield np.zeros((30, 60, 3), np.uint8), {}

    monkeypatch.setattr("app.gui.detection.preview_frames", frames)
    worker = Detector(None, "clip.mp4", None, 0.25, 0.7)
    worker.run()
    assert "No detections at 25%" in worker.message
    assert worker.latest[0] == 1
