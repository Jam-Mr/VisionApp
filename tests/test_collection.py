import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from app.core.collection import delete_images
from app.core.editor import Editor
from app.core.frames import import_images
from app.core.project import Project
from app.gui.workspace import Workspace


def test_header_drag():
    from PySide6.QtCore import QPoint

    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        window.show()
        app.processEvents()
        start = window.pos()
        point = window.header.rect().center()
        delta = QPoint(32, 16)
        QTest.mousePress(window.header, Qt.LeftButton, pos=point)
        QTest.mouseMove(window.header, point + delta)
        QTest.mouseRelease(window.header, Qt.LeftButton, pos=point)
        assert window.pos() == start + delta
    finally:
        window.close()


@pytest.mark.parametrize("expanded", [False, True])
def test_header_hands_drag_to_window_manager(monkeypatch, expanded):
    from PySide6.QtCore import QPoint

    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        window.show()
        app.processEvents()
        normal = window.size()
        if expanded:
            window.showMaximized()
            app.processEvents()
        moves = []

        def start_move():
            moves.append((window.size(), window._is_expanded()))
            return True

        handle = window.windowHandle()
        monkeypatch.setattr(handle, "startSystemMove", start_move)
        point = window.header.rect().center()
        QTest.mousePress(window.header, Qt.LeftButton, pos=point)
        if expanded:
            assert not moves
        QTest.mouseMove(window.header, point + QPoint(40, 30))
        assert moves == [(normal, False)]
        # A pending restore or a second move must not overwrite the OS placement.
        window.move(-4, -3)
        placed = window.geometry()
        QTest.mouseMove(window.header, point + QPoint(12, 1))
        app.processEvents()
        assert window.geometry() == placed
        assert len(moves) == 1
        QTest.mouseRelease(window.header, Qt.LeftButton, pos=point)
    finally:
        window.close()


def test_narrow_snap_column_keeps_window_controls_visible():
    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        window.show()
        window.resize(500, 640)
        app.processEvents()
        assert window.width() == 500
        controls = (window.header_mark, window.appearance, window.language,
                    window.minimize_button, window.maximize_button, window.close_button)
        for control in controls:
            assert control.isVisible() and window.header.rect().contains(control.geometry())
        for left, right in zip(controls, controls[1:]):
            assert left.geometry().right() < right.x()
    finally:
        window.close()


@pytest.mark.parametrize("full_screen", [False, True])
def test_maximized_drag_and_resize(full_screen):
    from PySide6.QtCore import QPoint

    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        window.show()
        app.processEvents()
        normal = window.size()
        # A frameless window can report full screen after maximize on Windows.
        expand = window.showFullScreen if full_screen else window.showMaximized
        expand()
        app.processEvents()
        point = window.header.rect().center()
        QTest.mouseClick(window.header, Qt.LeftButton, pos=point)
        assert window.isMaximized() or window.isFullScreen()
        assert window.maximize_button.toolTip() == "Restore"
        QTest.mousePress(window.header, Qt.LeftButton, pos=point)
        QTest.mouseMove(window.header, point + QPoint(30, 32))
        after_drag = window.geometry()
        app.processEvents()
        assert window.geometry() == after_drag
        assert window.screen().availableGeometry().contains(after_drag)
        QTest.mouseRelease(window.header, Qt.LeftButton, pos=point)
        assert not (window.isMaximized() or window.isFullScreen())
        assert window.size() == normal
        expand()
        app.processEvents()
        corner = window.rect().bottomRight() - QPoint(2, 2)
        size = window.size()
        QTest.mousePress(window, Qt.LeftButton, pos=corner)
        QTest.mouseMove(window, corner - QPoint(32, 24))
        QTest.mouseRelease(window, Qt.LeftButton, pos=corner)
        assert not (window.isMaximized() or window.isFullScreen())
        assert window.width() == max(window.minimumWidth(), size.width() - 32)
        assert window.height() == max(window.minimumHeight(), size.height() - 24)
    finally:
        window.close()


@pytest.mark.parametrize("release_target", ["header", "body", "lost"])
def test_resize_immediately_after_dragging_from_maximized(release_target):
    from PySide6.QtCore import QPoint, QSize

    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        window.show()
        app.processEvents()
        for _ in range(2):
            normal = window.size()
            window.maximize_button.click()
            app.processEvents()
            assert window.isMaximized() or window.isFullScreen()
            start = window.header.rect().center()
            QTest.mousePress(window.header, Qt.LeftButton, pos=start)
            QTest.mouseMove(window.header, start + QPoint(28, 120))
            app.processEvents()
            if release_target == "header":
                QTest.mouseRelease(window.header, Qt.LeftButton, pos=start)
            elif release_target == "body":
                QTest.mouseRelease(window.centralWidget(), Qt.LeftButton, pos=start + QPoint(0, 120))
            # A native restore can also swallow the release entirely.
            assert not (window.isMaximized() or window.isFullScreen())
            assert window.size() == normal
            assert window.maximize_button.toolTip() == "Maximize"

            corner = window.rect().bottomRight() - QPoint(2, 2)
            end = corner - QPoint(6, 24)
            QTest.mousePress(window, Qt.LeftButton, pos=corner)
            QTest.mouseMove(window, end)
            QTest.mouseRelease(window, Qt.LeftButton, pos=end)
            app.processEvents()
            assert window.size() == (normal - QSize(6, 24)).expandedTo(window.minimumSize())
    finally:
        window.close()


def test_restore_oversized_window_and_icon():
    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        window.show()
        app.processEvents()
        available = window.screen().availableGeometry()
        window.setGeometry(available.adjusted(-200, -100, 300, 200))
        window.maximize_button.click()
        app.processEvents()
        assert window.isMaximized() or window.isFullScreen()
        window.maximize_button.click()
        app.processEvents()
        assert not (window.isMaximized() or window.isFullScreen())
        assert available.contains(window.geometry())
        assert window.width() < available.width()
        for size in (16, 32, 128):
            assert not window.windowIcon().pixmap(size, size).isNull()
    finally:
        window.close()


def test_restore_on_monitor_left_of_primary():
    from PySide6.QtCore import QRect
    from app.gui.workspace import fit_to_screen
    screen = QRect(-1920, -150, 1920, 1040)
    assert fit_to_screen(QRect(100, 200, 1200, 800), screen) == QRect(-1200, 90, 1200, 800)
    assert fit_to_screen(QRect(-2000, -500, 2200, 1300), screen) == screen


def test_resume_project(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    app = QApplication.instance() or QApplication([])
    config = str(tmp_path / "session.ini")
    first, second = tmp_path / "first", tmp_path / "second"
    Project.create(second)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: pytest.fail("Unexpected dialog"))
    for path, expected in [(None, None), (None, first), (second, second), (None, second), (None, None)]:
        window = Workspace(settings=QSettings(config, QSettings.IniFormat))
        try:
            window.startup(path)
            if expected is None:
                assert window.stack.currentWidget() is window.start_page
                if not first.exists():
                    window.open_project(first, create=True)
            else:
                assert window.store.project.root == expected
        finally:
            window.close()
        if path is None and expected == second:
            second.rename(tmp_path / "moved")


def test_collection(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = Workspace()

    def finish():
        assert window.job.wait(5000)
        app.processEvents()
        assert window.job is None
        window.thumbs.wait()
        app.processEvents()

    try:
        window.show()
        assert window.stack.currentWidget() is window.start_page
        assert window.sidebar.isHidden()
        assert window.header.isVisible()
        window.open_project(tmp_path / "project", create=True)
        assert not window.annotate.isEnabled()
        photo = tmp_path / "photo.png"
        assert cv2.imwrite(str(photo), np.zeros((64, 96, 3), np.uint8))
        window.start([photo, photo])
        finish()
        assert window.stack.currentWidget() is window.page
        assert window.sidebar.isVisible()
        assert window.header.isVisible()
        window.set_busy(True)
        assert window.header.isEnabled() and not window.sidebar.isEnabled()
        window.set_busy(False)
        assert window.header.isEnabled() and window.sidebar.isEnabled()
        assert "Skipped 1" in window.message.text()
        assert not window.grid.item(0).icon().isNull()
        path = tmp_path / "clip.mp4"
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (96, 64))
        for i in range(21):
            writer.write(np.full((64, 96, 3), i*10, np.uint8))
        writer.release()
        window.load_video(path)
        preview = window.preview
        assert "3 frames" in preview.summary.text()
        preview.toggle()
        assert preview.timer.isActive()
        preview.pause()
        preview.seek(5)
        assert preview.slider.value() == 5
        window.extract()
        finish()
        assert window.grid.count() == 4
        assert window.empty.isHidden()
        item = window.grid.item(2)
        window.grid.itemDoubleClicked.emit(item)
        app.processEvents()
        assert window.editor.image == item.data(Qt.UserRole)
        editor = window.editor
        editor.save_class(None, "cube", None)
        editor.edit(None, (None, editor.canvas.active, 1, 1, 10, 10))
        QTest.keyClick(editor.canvas, Qt.Key_D)
        assert editor.index == 3
        window.collect.click()
        window.filter.setCurrentIndex(1)
        selected = [i for i in window.items.values() if not i.isHidden()]
        assert len(selected) == 1
        selected[0].setSelected(True)
        monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
        window.remove.click()
        assert len(window.items) == 4
        monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
        window.remove.click()
        assert len(window.items) == 3
        assert window.store.class_count(editor.canvas.active) == 0
        assert photo.exists() and path.exists()
    finally:
        if window.job:
            window.job.wait()
            app.processEvents()
        window.close()


def test_cancel_and_delete_rollback(tmp_path):
    project = Project.create(tmp_path / "demo")
    store = Editor(project)
    paths = [tmp_path / f"{n}.png" for n in (1, 2)]
    for i, path in enumerate(paths):
        assert cv2.imwrite(str(path), np.full((20, 30, 3), i, np.uint8))

    def stop():
        if any((project.root / "images").iterdir()):
            raise InterruptedError

    with pytest.raises(InterruptedError):
        import_images(project, paths, checkpoint=stop)
    assert not store.images()[0]
    assert not list((project.root / "images").iterdir())
    import_images(project, paths)
    with pytest.raises(ValueError):
        delete_images(store, [1, 999])
    assert len(store.images()[0]) == 2
