import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from app.core.project import Project
from app.core.trainer import latest_dataset, metrics, training_command
from app.gui.workspace import Workspace


HEADER = "epoch,train/box_loss,metrics/mAP50-95(B)\n"


def test_results_during_write(tmp_path):
    assert metrics(tmp_path) == []
    (tmp_path / "results.csv").write_text(
        HEADER + "1,1.1,0.2\n2,0.8,0.4\n3,nan,0.6\n4,0.")
    assert metrics(tmp_path) == [(1, 1.1, 0.2), (2, 0.8, 0.4)]


def test_training_config(tmp_path):
    project = Project.create(tmp_path / "with spaces")
    assert latest_dataset(project) is None
    data = project.root / "datasets/data.yaml"
    options = (project, data, "yolo12n.yaml", 10, 4, 0, "auto", 640)
    with pytest.raises(ValueError):
        training_command(*options)
    data.touch()
    second = data.parent / "new/data.yaml"
    second.parent.mkdir()
    second.touch()
    os.utime(data, (1, 1))
    assert latest_dataset(project) == second
    output, args, env = training_command(*options, patience=5)
    assert output.parent == project.root / "runs"
    assert str(data) in args and args[-1] == "5"
    assert env["PYTHONIOENCODING"] == "utf-8"
    with pytest.raises(ValueError):
        training_command(*options, patience=-1)


def test_training_page(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = Workspace()
    page = window.training
    page.probed = True
    try:
        project = Project.create(tmp_path / "demo")
        window.open_project(project.root)
        window.train_button.click()
        assert window.stack.currentWidget() == page
        page.start.click()
        assert "Missing dataset" in page.status.text()
        window.export_button.click()
        data = tmp_path / "external.yaml"
        data.touch()
        window.export_page.last_yaml = data
        window.train_button.click()
        assert Path(page.dataset.text()) == data
        out = tmp_path / "run"
        (out / "weights").mkdir(parents=True)
        (out / "weights/best.pt").touch()
        (out / "results.csv").write_text(HEADER + "1,1,0.2\n")
        command = [sys.executable, "-c", "print('\\x1b[Kworker started')"]
        monkeypatch.setattr("app.gui.training.training_command",
                            lambda *args: (out, command, os.environ.copy()))
        page.start.click()
        assert not window.sidebar.isEnabled()
        assert page.form.isHidden()
        page.expand.click()
        assert all(plot.isHidden() for plot in page.plots)
        assert not page.stop.isHidden()
        page.expand.click()
        assert not page.plots[0].isHidden()
        assert page.process.waitForFinished(10000)
        app.processEvents()
        assert page.log.toPlainText().strip() == "worker started"
        assert not page.form.isHidden()
        assert page.progress.value() == 1
        assert page.plots[1].samples == [(1, 1, 0.2)]
        assert "best.pt" in page.status.text()
        command[-1] = "import time; time.sleep(30)"
        page.start.click()
        assert page.process.waitForStarted(5000)
        page.stop.click()
        page.process.waitForFinished(10000)
        app.processEvents()
        assert "stopped" in page.status.text()
        assert window.sidebar.isEnabled()
        window.open_project(tmp_path / "other", create=True)
        window.train_button.click()
        assert not page.dataset.text()
        assert not page.plots[0].samples
    finally:
        window.close()


def test_live_log_scrolling():
    app = QApplication.instance() or QApplication([])
    window = Workspace()
    page = window.training
    try:
        window.stack.setCurrentWidget(page)
        window.show()
        page.append_log(("long line " * 60 + "\n") * 200)
        app.processEvents()
        v, h = page.log.verticalScrollBar(), page.log.horizontalScrollBar()
        assert v.maximum() > 30 and h.maximum() > 30
        v.setValue(12)
        h.setValue(25)
        page.append_log("another epoch")
        app.processEvents()
        assert (v.value(), h.value()) == (12, 25)
        page.latest.click()
        page.append_log("last epoch")
        assert v.value() == v.maximum() and h.value() == 0
    finally:
        window.close()
