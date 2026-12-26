"""Pointer, keyboard and rendering checks for all horizontal controls."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.gui.slider import HorizontalSlider
from app.gui.stage1_collect import Timeline
from app.gui.theme import slider_colors
from app.gui.workspace import Workspace


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("tracking", [True, False])
def test_jump_drag_clamp_and_keyboard(app, tracking):
    slider = HorizontalSlider()
    slider.resize(328, 34)
    slider.setRange(90, 240)
    slider.setTracking(tracking)
    slider.show()
    app.processEvents()
    changes, events = [], []
    slider.valueChanged.connect(changes.append)
    slider.sliderPressed.connect(lambda: events.append("press"))
    slider.sliderReleased.connect(lambda: events.append("release"))
    QTest.mouseClick(slider, Qt.LeftButton, pos=QPoint(164, 17))
    assert changes == [165] and events == ["press", "release"]
    QTest.mousePress(slider, Qt.LeftButton, pos=QPoint(169, 17))
    QTest.mouseMove(slider, QPoint(327, 17))
    assert slider.sliderPosition() == 240
    assert slider.value() == (240 if tracking else 165)
    QTest.mouseMove(slider, QPoint(-10, 17))
    assert slider.sliderPosition() == 90
    QTest.mouseRelease(slider, Qt.LeftButton, pos=QPoint(0, 17))
    assert slider.value() == 90
    assert changes == ([165, 240, 90] if tracking else [165, 90])
    for key, value in [(Qt.Key_End, 240), (Qt.Key_Left, 239), (Qt.Key_Home, 90), (Qt.Key_Right, 91)]:
        QTest.keyClick(slider, key)
        assert slider.value() == value
    slider.close()


def test_trim_mark_geometry_and_single_frame(app):
    slider = Timeline()
    slider.resize(804, 34)
    slider.setRange(0, 388)
    slider.show()
    app.processEvents()
    for bounds in [(0, 388), (31, 177), (211, 211)]:
        slider.bounds = bounds
        image = slider.grab().toImage()
        for frame in bounds:
            x = 14 + 2 * frame
            assert slider.position(frame) == x
            assert slider.value_at(x) == frame
            assert image.pixelColor(x, 5) == QColor(slider_colors(slider)[1])
    slider.setRange(0, 0)
    slider.bounds = (0, 0)
    assert slider.position(0) == 402
    assert slider.grab().toImage().pixelColor(402, 5) == QColor(slider_colors(slider)[1])
    QTest.mouseClick(slider, Qt.LeftButton, pos=QPoint(803, 17))
    assert slider.value() == 0 and not slider.isSliderDown()
    slider.close()


def test_gallery_wheel_and_timelines(app, tmp_path):
    window = Workspace()
    try:
        window.open_project(tmp_path / "Demo", create=True)
        window.resize(1180, 760)
        window.show()
        window.language.setCurrentIndex(window.language.findData("ru"))
        app.processEvents()
        assert window.page.findChildren(HorizontalSlider) == [window.preview.slider]
        assert not window.editor.timeline.hasTracking()
        assert window.grid.iconSize().width() == 156

        def wheel(delta, modifiers=Qt.ControlModifier):
            view = window.grid.viewport()
            point = view.rect().center()
            event = QWheelEvent(point, view.mapToGlobal(point), QPoint(), QPoint(0, delta),
                                Qt.NoButton, modifiers, Qt.NoScrollPhase, False)
            app.sendEvent(view, event)
            return window.grid.iconSize().width()

        assert wheel(120, Qt.NoModifier) == 156
        assert wheel(120) == 168
        assert wheel(-120) == 156
        for _ in range(15):
            wheel(120)
        assert wheel(120) == 240
        for _ in range(15):
            wheel(-120)
        assert wheel(-120) == 90
    finally:
        window.close()


def test_rendered_endpoints(app):
    slider = HorizontalSlider()
    slider.resize(156, 34)
    slider.setRange(0, 100)
    slider.show()
    try:
        for theme in ("ubuntu", "light", "graphite"):
            slider.setProperty("theme", theme)
            slider.setProperty("light", theme == "light")
            app.processEvents()
            y = slider.height() // 2
            for x, value in [(0, 0), (slider.width() - 1, 100)]:
                QTest.mouseClick(slider, Qt.LeftButton, pos=QPoint(x, y))
                assert slider.value() == value
                image = slider.grab().toImage()
                center = int(slider.position(value))
                assert image.pixelColor(center, y) == QColor(slider_colors(slider)[1])
                assert image.pixelColor(x, y) == image.pixelColor(x, 0)
    finally:
        slider.close()
