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
        window.open_project(tmp_path / "project", create=True)
        assert not window.annotate.isEnabled()
        photo = tmp_path / "photo.png"
        assert cv2.imwrite(str(photo), np.zeros((64, 96, 3), np.uint8))
        window.start([photo, photo])
        finish()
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
