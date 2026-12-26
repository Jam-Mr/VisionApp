"""First-box palette sampling and project persistence."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QColorDialog, QInputDialog

from app.core.annotations import representative_color
from app.core.editor import Editor
from app.core.frames import import_images
from app.core.project import Project
from app.gui.main_window import Window
from app.gui.theme import contrasting_ink


def test_inner_dominant_bin_and_fallback():
    crop = np.full((100, 100, 3), (10, 230, 50), np.uint8)
    crop[20:80, 20:80] = (215, 35, 36)
    crop[20:38, 20:80] = (20, 40, 255)
    crop[40:50, 20:80] = (209, 40, 38)
    assert representative_color(crop) == "#d72324"
    crop[:] = 120
    crop[45:49] = (255, 0, 0)
    assert representative_color(crop) is None
    assert representative_color(crop[:3]) is None
    assert representative_color(None) is None
    assert representative_color(crop[:, :, 0]) is None
    assert contrasting_ink("#050721") == QColor(Qt.white)
    assert contrasting_ink("#ffffbd") == QColor(Qt.black)


@pytest.fixture
def editor(tmp_path):
    app = QApplication.instance() or QApplication([])
    project = Project.create(tmp_path / "color")
    pixels = np.full((200, 400, 3), (50, 30, 210), np.uint8)
    pixels[:, 200:] = (235, 45, 22)
    path = tmp_path / "sample.png"
    cv2.imencode(".png", pixels)[1].tofile(path)
    import_images(project, [path])
    with project.connect() as db:
        db.execute("INSERT INTO classes(name,color) VALUES('legacy', '#52d6bb')")
    db.close()
    window = Window()
    window.show()
    window.open_project(project.root)
    app.processEvents()
    try:
        yield window
    finally:
        window.close()


def test_first_draw_and_history(editor, monkeypatch):
    editor.save_class(None, "car", None)
    canvas = editor.canvas
    key = canvas.active
    assert not editor.color_hint.isHidden()
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("truck", True))
    editor.edit_class("name")
    editor.open_project(editor.store.project.root)
    assert editor.store.pending_colors() == {key}
    QApplication.processEvents()

    def click(x, y):
        point = canvas.mapFromScene(QPointF(x, y))
        QTest.mouseClick(canvas.viewport(), Qt.LeftButton, pos=point)

    click(30, 30)
    canvas.cancel()
    assert not canvas.boxes and editor.store.pending_colors() == {key}
    click(30, 30)
    click(170, 170)
    assert canvas.classes[key] == ("truck", "#d21e32")
    assert editor.color_hint.isHidden()
    for icon in (editor.labels.item(1).icon(), editor.objects.item(0).icon(),
                 editor.active_class.itemIcon(1)):
        assert icon.pixmap(16, 16).toImage().pixelColor(8, 8).name() == "#d21e32"
    editor.undo()
    assert not canvas.boxes and not editor.store.pending_colors()
    editor.redo()
    assert len(canvas.boxes) == 1
    editor.delete_box()
    assert not canvas.boxes
    editor.edit(None, (None, key, 230, 30, 370, 170))
    editor.open_project(editor.store.project.root)
    assert canvas.classes[key][1] == "#d21e32"


def test_manual_legacy_and_tiny(editor, monkeypatch):
    editor.edit(None, (None, 1, 10, 10, 60, 60))
    assert editor.canvas.classes[1][1] == "#52d6bb"
    editor.save_class(None, "manual", None)
    key = editor.canvas.active
    monkeypatch.setattr(QColorDialog, "getColor", lambda *args: QColor("#000012"))
    editor.edit_class("color")
    editor.edit(None, (None, key, 10, 10, 80, 80))
    assert editor.canvas.classes[key][1] == "#000012"
    editor.save_class(None, "tiny", None)
    key = editor.canvas.active
    fallback = editor.canvas.classes[key][1]
    editor.edit(None, (None, key, 0, 0, 2, 2))
    editor.edit(None, (None, key, 10, 10, 80, 80))
    assert not editor.store.pending_colors()
    assert editor.store.classes()[-1][2] == fallback


def test_failed_insert_and_concurrent_manual_override(editor):
    store = editor.store
    key = store.set_class(None, "other", None)
    with pytest.raises(ValueError):
        store.change_with_origin(editor.image, None, (None, key, 0, 0, 0, 1), first_color="#ee0000")
    assert key in store.pending_colors()
    Editor(store.project).set_class(key, "other", "#123456")
    store.change_with_origin(editor.image, None, (None, key, 0, 0, 30, 40), first_color="#ee0000")
    assert store.classes()[-1][2] == "#123456"


def test_suggestion_and_resize_do_not_claim_first_draw(editor):
    editor.save_class(None, "truck", None)
    key = editor.canvas.active
    fallback = editor.canvas.classes[key][1]
    with editor.store.connection() as db:
        db.execute("INSERT INTO suggestions VALUES(NULL,?, 'truck',0.9,10,10,70,70)", (editor.image,))
    editor.reload()
    editor.decide(True)
    box = editor.canvas.boxes[0]
    editor.edit(box, (*box[:2], 12, 12, 80, 80))
    assert editor.store.pending_colors() == {key}
    assert editor.store.classes()[-1][2] == fallback
    editor.edit(None, (None, key, 230, 10, 330, 80))
    assert editor.store.classes()[-1][2] == "#162deb"
    editor.edit(editor.canvas.boxes[-1], (*editor.canvas.boxes[-1][:2], 10, 10, 110, 80))
    assert editor.store.classes()[-1][2] == "#162deb"
