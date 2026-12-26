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


def test_remaining_time(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = Workspace()
    page = window.training
    try:
        page.directory = tmp_path
        page.progress.setMaximum(50)
        ticks = iter([100, 101, 102, 106, 200, 220])
        monkeypatch.setattr("app.gui.training.monotonic", lambda: next(ticks))
        for epoch in (1, 1, 2):
            page.update_remaining(epoch)
            assert "Estimating" in page.status.text()
        page.update_remaining(3)
        assert "2 min 21 s" in page.status.text()
        page.update_remaining(50)
        assert "Finishing" in page.status.text()
        page.reset()
        page.update_remaining(1)
        assert "Estimating" in page.status.text()
    finally:
        window.close()


def test_reopen_saved_runs_and_switch_projects(tmp_path):
    app = QApplication.instance() or QApplication([])
    project = Project.create(tmp_path / "saved")
    runs = project.root / "runs"
    old = runs / "train-older"
    old.mkdir()
    (old / "results.csv").write_text(HEADER + "1,3,0.1\n2,4,\n")
    (old / "args.yaml").write_text("epochs: 50\n")
    os.utime(old / "results.csv", (1, 1))
    recent = runs / "train-newer"
    (recent / "weights").mkdir(parents=True)
    best = recent / "weights/best.pt"
    best.write_bytes(b"placeholder")
    (recent / "args.yaml").write_text("epochs: 2\n")
    csv = recent / "results.csv"
    csv.write_text("epoch,train/box_loss,metrics/precision(B),metrics/recall(B),"
                   "metrics/mAP50(B),metrics/mAP50-95(B)\n1,2,.6,.4,.3,.2\n2,1,.8,.5,.4,.25\n")
    before = {p: p.stat().st_mtime_ns for p in runs.rglob("*")}
    window = Workspace()
    page = window.training
    page.probed = True
    try:
        window.open_project(project.root)
        window.show_training()
        assert page.history.count() == 2 and page.directory == recent
        assert page.start.isEnabled() and not page.running and not page.timer.isActive()
        assert "Previous run" in page.status.text() and "unknown" in page.status.text()
        assert page.progress.value() == page.progress.maximum() == 2
        assert page.plots[0].samples == [(1, 2, .2), (2, 1, .25)]
        assert "0.80000" in page.log.toPlainText()
        page.use_model.click()
        assert window.detection.weights.text() == str(best)
        window.show_training()
        page.history.setCurrentIndex(1)
        assert page.directory == old and page.use_model.isHidden()
        assert page.progress.value() == 1 and page.progress.maximum() == 50
        assert "unknown" in page.status.text() and "0.80000" not in page.log.toPlainText()
        window.open_project(tmp_path / "empty", create=True)
        window.show_training()
        assert page.history.count() == 0 and page.directory is None
        assert not page.plots[0].samples and not page.log.toPlainText()
        assert page.folder.isHidden() and page.use_model.isHidden()
        window.open_project(project.root)
        window.show_training()
        assert page.directory == recent
        assert before == {p: p.stat().st_mtime_ns for p in runs.rglob("*")}
    finally:
        window.close()


def test_checkpoint_without_valid_metrics(tmp_path):
    app = QApplication.instance() or QApplication([])
    project = Project.create(tmp_path / "partial")
    run = project.root / "runs/train-partial"
    (run / "weights").mkdir(parents=True)
    (run / "weights/best.pt").touch()
    (run / "results.csv").write_text(HEADER + "1,nan,.2\n2,1,")
    window = Workspace()
    try:
        page = window.training
        page.probed = True
        page.load(project)
        assert page.progress.isHidden() and not page.use_model.isHidden()
        assert not page.plots[0].samples and "No readable" in page.log_title.text()
        assert "unknown" in page.status.text()
    finally:
        window.close()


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
        page.use_model.click()
        assert window.stack.currentWidget() == window.detection
        assert Path(window.detection.weights.text()) == out / "weights/best.pt"
        window.show_training()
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


def test_safe_stop_saves_checkpoint_and_removes_flag(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        window.training.probed = True
        window.open_project(tmp_path / "training", create=True)
        window.show_training()
        page = window.training
        out = window.store.project.root / "runs/train-test"
        flag = out.with_suffix(".stop")
        code = """
from pathlib import Path
import sys, time
flag = Path(sys.argv[1])
for attempt in range(400):
    if flag.exists():
        break
    time.sleep(0.01)
else:
    sys.exit(2)
weights = flag.with_suffix('') / 'weights'
weights.mkdir(parents=True)
(weights / 'best.pt').touch()
"""
        args = [sys.executable, "-c", code, str(flag)]
        env = dict(os.environ, VISION_STOP_FILE=str(flag))
        monkeypatch.setattr("app.gui.training.training_command", lambda *args_: (out, args, env))
        page.begin()
        assert page.process.waitForStarted(5000)
        page.interrupt()
        assert page.stop.text() == "Force stop"
        assert page.process.waitForFinished(10000)
        app.processEvents()
        assert (out / "weights/best.pt").exists()
        assert not flag.exists() and not page.running and window.sidebar.isEnabled()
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
        assert page.model.currentText() == "yolo11n.yaml"
        assert page.model.findText("yolo12n.yaml") >= 0
        for expanded in (True, False):
            page.settings_toggle.setChecked(expanded)
            window.resize(1322, 841 if expanded else 690)
            app.processEvents()
            page.append_log("metrics")
            app.processEvents()
            assert v.value() == v.maximum()
        v.setValue(10)
        v.setValue(v.maximum())
        page.append_log("more metrics")
        assert v.value() == v.maximum()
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
