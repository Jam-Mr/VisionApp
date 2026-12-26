"""Actual tooltip events, inherited disabled states and restored shortcuts."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QEvent
from PySide6.QtGui import QHelpEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolTip

from app.core.frames import import_images
from app.gui.auto_dialog import AutoDialog
from app.gui.disabled_help import reason_for
from app.gui.workspace import Workspace


@pytest.fixture
def window(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("app.gui.detection.ros2_available", lambda: False)
    w = Workspace()
    w.training.probed = True
    w.open_project(tmp_path / "demo", create=True)
    w.show()
    app.processEvents()
    try:
        yield w
    finally:
        QToolTip.hideText()
        w.close()


def help_event(widget, receiver=None):
    receiver = receiver or widget
    point = widget.rect().center()
    global_pos = widget.mapToGlobal(point)
    event = QHelpEvent(QEvent.ToolTip, receiver.mapFromGlobal(global_pos), global_pos)
    QApplication.sendEvent(receiver, event)
    assert QToolTip.isVisible()
    return QToolTip.text()


def test_window_hover_and_inherited_sidebar(window):
    assert "Import photos" in help_event(window.annotate)
    assert "gallery" in help_event(window.remove)
    window.set_busy(True)
    button = window.train_button
    assert not button.isEnabled()
    QTest.mouseMove(window.windowHandle(), button.mapTo(window, button.rect().center()))
    QTest.qWait(1100)
    assert QToolTip.text() == "Wait for the current task to finish."
    assert "current task" in help_event(window.sidebar_new, window.sidebar)
    assert "current task" in help_event(window.language)
    window.set_busy(False)
    assert not reason_for(button)
    assert help_event(window.language) == "Language"


def test_detection_conditions_and_languages(window, tmp_path):
    window.show_detection()
    d = window.detection
    for code, expected in (("kk", "Бейне"), ("ru", "видео"), ("en", "video")):
        window.language.setCurrentIndex(window.language.findData(code))
        text = help_event(d.start)
        assert ".pt" in text and expected.lower() in text.lower()
    assert "ROS2" in help_event(d.ros)
    assert "Start detection" in help_event(d.stop)
    model = tmp_path / "model.pt"
    model.touch()
    d.weights.setText(str(model))
    assert help_event(d.start) == "Choose an existing video file."
    d.kind.setCurrentIndex(2)
    assert "rtsp://" in help_event(d.start)
    d.kind.setCurrentIndex(1)
    assert d.start.isEnabled() and not reason_for(d.start)
    d.controls.setEnabled(False)
    assert "Stop detection" in help_event(d.iou)
    d.controls.setEnabled(True)
    assert "overlapping" in help_event(d.iou)


def test_editor_export_and_training(window, tmp_path):
    window.show_training()
    page = window.training
    assert help_event(page.stop) == "Start training first."
    page.form.setEnabled(False)
    assert "training to finish" in help_event(page.model)
    page.form.setEnabled(True)
    assert "YAML" in help_event(page.model)
    window.show_export()
    export = window.export_page
    assert "class" in help_event(export.run)
    export.parts[0].setValue(60)
    assert "100%" in help_event(export.run)
    export.form.setEnabled(False)
    assert "export to finish" in help_event(export.parts[0])
    export.form.setEnabled(True)
    path = tmp_path / "sample.png"
    cv2.imencode(".png", np.zeros((80, 100, 3), np.uint8))[1].tofile(path)
    import_images(window.store.project, [path])
    window.show_collection()
    window.show_editor()
    e = window.editor
    assert "first frame" in help_event(e.previous)
    assert "last frame" in help_event(e.forward)
    assert "No edits" in help_event(e.undo_button)
    assert "select a class" in help_event(e.class_actions[0])
    dialog = AutoDialog(e, window.store.project, e.image)
    dialog.show()
    dialog.restricted.click()
    assert "project class" in help_event(dialog.run)
    dialog.reject()
    e.tabs.setCurrentIndex(0)
    assert "Select a box" in help_event(e.change_class)
    assert "another class" in help_event(e.change_class)
    e.save_class(None, "demo", None)
    e.edit(None, (None, e.canvas.active, 10, 10, 50, 50))
    assert help_event(e.undo_button) == "Ctrl+Z"
    assert help_event(e.change_class) == "Add another class first."


def test_project_dialog_live_validation(window):
    window.sidebar_new.click()
    dialog = QApplication.activeModalWidget()
    assert help_event(dialog.create) == "Enter a project name."
    dialog.name.setText("demo")
    assert "already in use" in help_event(dialog.create)
    dialog.name.setText("available")
    assert dialog.create.isEnabled() and not reason_for(dialog.create)
    dialog.reject()
