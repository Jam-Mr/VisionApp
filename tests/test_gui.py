import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.core.frames import import_images
from app.core.project import Project
from app.gui.main_window import Window


def test_reclassify_resize_and_missing_frame(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    app = QApplication.instance() or QApplication([])
    project = Project.create(tmp_path / "sample")
    for i in range(2):
        path = tmp_path / f"{i}.png"
        assert cv2.imwrite(str(path), np.full((240, 320, 3), i, np.uint8))
        import_images(project, [path])
    window = Window()
    try:
        window.show()
        window.open_project(project.root)
        window.save_class(None, "cart", None)
        window.save_class(None, "crate", None)
        app.processEvents()
        canvas = window.canvas
        window.edit(None, (None, canvas.active, 20, 20, 120, 120))
        original = canvas.boxes[0]
        assert window.undo_button.isEnabled() and not window.redo_button.isEnabled()
        monkeypatch.setattr(QInputDialog, "getItem", lambda *args: ("cart", True))
        window.change_class.click()
        assert canvas.boxes[0][1] != original[1] and canvas.boxes[0][2:] == original[2:]
        window.undo_button.click()
        assert canvas.boxes == [original] and window.redo_button.isEnabled()
        assert len(canvas.handles(canvas.rect(original))) == 8
        start = canvas.mapFromScene(QPointF(70, 120))
        end = canvas.mapFromScene(QPointF(70, 160))
        QTest.mousePress(canvas.viewport(), Qt.LeftButton, pos=start)
        QTest.mouseMove(canvas.viewport(), end)
        QTest.mouseRelease(canvas.viewport(), Qt.LeftButton, pos=end)
        assert canvas.boxes[0][:5] == original[:5] and abs(canvas.boxes[0][5]-160) < 1
        assert not window.redo_button.isEnabled()
        (project.image_dir / "1.png").unlink()
        window.forward.click()
        assert not canvas.isEnabled() and not window.undo_button.isEnabled()
        assert canvas.scene().items()[0].pixmap().isNull()
        window.previous.click()
        assert canvas.isEnabled() and len(canvas.boxes) == 1
    finally:
        window.close()


def test_editor_and_thumbnail_apply_exif_rotation(tmp_path):
    from PIL import Image
    from app.gui.stage1_collect import read_photo

    app = QApplication.instance() or QApplication([])
    source = tmp_path / "rotated.jpg"
    image = Image.new("RGB", (60, 40), "red")
    image.paste("blue", (0, 20, 60, 40))
    exif = image.getexif()
    exif[274] = 3
    image.save(source, exif=exif)
    for small in (False, True):
        decoded = read_photo(source, small)
        assert decoded.pixelColor(4, 4).blue() > 220


def test_editor(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    project = Project.create(tmp_path / "sample")
    for i in range(3):
        cv2.imwrite(str(tmp_path / f"{i}.png"), np.full((300, 400, 3), i, np.uint8))
    import_images(project, [tmp_path])
    (project.root / "images/2.png").unlink()
    window = Window()
    window.show()
    window.open_project(project.root)
    window.save_class(None, "blue", "#00ffff")
    app.processEvents()
    assert window.missing == 1
    view = window.canvas

    def drag(x, y, r, b):
        start = view.mapFromScene(QPointF(x, y))
        end = view.mapFromScene(QPointF(r, b))
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
        QTest.mouseMove(view.viewport(), end)
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=end)
        app.processEvents()

    def click(x, y):
        QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=view.mapFromScene(QPointF(x, y)))

    click(20, 30)
    QTest.mouseMove(view.viewport(), view.mapFromScene(QPointF(100, 120)))
    assert view.rect(view.preview).width() > 70
    assert not window.store.boxes(window.image)
    QTest.keyClick(window, Qt.Key_Escape)
    assert view.drag is None
    click(100, 120)
    assert not view.boxes
    click(20, 30)
    assert len(window.store.boxes(window.image)) == 1
    original = view.boxes[0]
    for x, y, expected in [(50, 60, original), (20, 60, original), (100, 120, original),
                           (150, 150, None)]:
        QTest.mouseMove(view.viewport(), view.mapFromScene(QPointF(x, y)))
        assert view.hovered_box() == expected
    edge = view.mapFromScene(QPointF(20, 60))
    for offset in (-11, -9, 9, 11):
        QTest.mouseMove(view.viewport(), edge + QPointF(offset, 0).toPoint())
        assert view.hovered_box() == (original if offset > 0 else None)
    inner = (999, original[1], 40, 50, 80, 90)
    view.boxes.insert(0, inner)
    QTest.mouseMove(view.viewport(), view.mapFromScene(QPointF(60, 70)))
    assert view.hovered_box() == inner
    view.boxes.remove(inner)
    drag(50, 60, 70, 80)
    assert abs(view.boxes[0][2]-40) < 1
    drag(120, 140, 150, 170)
    assert abs(view.boxes[0][4]-150) < 1
    QTest.keyClick(window, Qt.Key_Delete)
    assert not view.boxes
    QTest.keyClick(window, Qt.Key_Z, Qt.ControlModifier)
    assert len(view.boxes) == 1
    QTest.keyClick(window, Qt.Key_Y, Qt.ControlModifier)
    assert not view.boxes
    for _ in range(3):
        window.undo()
    assert view.boxes == [original]
    QTest.keyClick(window, Qt.Key_D)
    assert not view.boxes
    QTest.keyClick(window, Qt.Key_A)
    assert view.boxes == [original]
    assert window.labels.item(0).text() == "[0] blue"
    assert window.objects.item(0).text() == "blue #1"
    window.navigate(1)
    click(20, 30)
    click(100, 120)
    assert view.boxes[0][0] != original[0]
    assert window.objects.item(0).text() == "blue #1"
    click(150, 30)
    click(200, 120)
    assert window.objects.item(1).text() == "blue #2"
    window.navigate(-1)
    assert window.objects.item(0).text() == "blue #1"
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    window.save_class(None, "second", None)
    assert window.labels.item(1).text() == "[1] second"
    assert len({color for _, color in view.classes.values()}) == 2
    window.pick(0)
    window.labels.setFocus()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *args: (args[3][0], True))
    QTest.keyClick(window.labels, Qt.Key_Delete)
    assert len(view.classes) == 1
    assert view.boxes[0][1] == view.active
    assert window.objects.item(0).text() == "second #1"
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.No)
    window.edit_class("remove")
    assert len(view.boxes) == 1
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    window.edit_class("remove")
    assert not view.classes and not view.boxes
    window.close()
