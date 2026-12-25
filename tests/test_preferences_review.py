import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from app.core.auto_annotate import generate, pending_images, proposals, review
from app.core.editor import Editor
from app.core.exporters.base import inspect_dataset
from app.core.frames import import_images
from app.core.project import Project
from app.gui.workspace import Workspace


@pytest.fixture
def sample(tmp_path, monkeypatch):
    project = Project.create(tmp_path / "Training")
    for n in range(3):
        image = tmp_path / f"img{n}.png"
        cv2.imencode(".png", np.full((32, 48, 3), n, np.uint8))[1].tofile(image)
        import_images(project, [image])
    store = Editor(project)
    cls = store.set_class(None, "Collection", None)
    store.change(1, None, (None, cls, 1, 2, 10, 20))
    boxes = SimpleNamespace(cls=np.array([0, 0, 1, 1]), conf=np.array([.95, .95, .8, .4]),
                            xyxy=np.array([[-2, 3, 30, 50], [-2, 3, 30, 50], [2, 2, 6, 7], [1, 2, 8, 9]]))
    output = SimpleNamespace(boxes=boxes, names={0: "Collection", 1: "car"})
    model = SimpleNamespace(predict=lambda *args, **kwargs: [output])
    monkeypatch.setattr("app.core.auto_annotate._model", lambda *args: model)
    return store


def test_review_persistence_and_export(sample):
    project = sample.project
    assert generate(project, "test.pt") == (2, 4)
    assert generate(project, "test.pt") == (0, 0)
    store = Editor(Project.open(project.root))
    assert pending_images(store) == {2: 2, 3: 2}
    assert [item.key for item in inspect_dataset(project).selected(False)] == [1]
    assert len(store.classes()) == 1
    first, second = proposals(store, 2)
    assert first[3:] == (0, 3, 30, 32)
    review(store, 2, False, first[0])
    assert not store.boxes(2)
    review(store, 2, True, second[0], (3, 3, 7, 8))
    assert store.boxes(2)[0][2:] == (3, 3, 7, 8)
    assert len(store.classes()) == 2
    assert review(store, 3, True) == 2
    assert not pending_images(store)
    assert len(inspect_dataset(project).selected(True)) == 3
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM accepted_predictions WHERE origin='auto'").fetchone() == (3,)


def test_cancel_between_images(sample):
    done = []
    generate(sample.project, "test.pt", progress=lambda *args: done.append(args), cancelled=lambda: bool(done))
    assert done == [(1, 2, 2)] and pending_images(sample) == {2: 2}
    assert review(sample, 2, False) == 2
    assert not sample.boxes(2) and len(sample.classes()) == 1


def test_preferences_and_review(sample, tmp_path):
    app = QApplication.instance() or QApplication([])
    config = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    generate(sample.project, "test.pt")
    w = Workspace(config)
    try:
        w.show()
        w.open_project(sample.project.root)
        w.language.setCurrentIndex(1)
        w.appearance.setCurrentIndex(1)
        app.processEvents()
        assert w.collect.text() == "Жинақ"
        assert w.project_name.text() == "Training"
        assert w.filter.itemText(3) == "Тексеру қажет"
        w.filter.setCurrentIndex(3)
        assert w.items[1].isHidden() and not w.items[2].isHidden()
        w.show_editor(w.items[2])
        e = w.editor
        assert e.image == 2 and e.tabs.tabText(0) == "Нысандар"
        assert e.active_class.currentText() == "Collection"
        assert e.review_panel.isVisible()
        e.objects.setCurrentRow(0)
        assert e.accept_box.text() == "Қабылдау"
        w.language.setCurrentIndex(0)
        assert e.title.text() == "img1.png" and e.objects.currentRow() == 0
        e.reject_box.click()
        assert len(proposals(sample, 2)) == 1
        e.accept_box.click()
        assert len(sample.boxes(2)) == 1
        e.next_review.click()
        assert e.image == 3
        e.reject_box.click()
        assert not pending_images(sample)
        w.language.setCurrentIndex(1)
    finally:
        w.close()
    restored = Workspace(config)
    try:
        assert restored.language.currentData() == "kk"
        assert restored.appearance.currentData() == "light"
        assert restored.training.start.text() == "Оқытуды бастау"
        restored.appearance.setCurrentIndex(0)
        restored.language.setCurrentIndex(0)
        assert restored.training.start.text() == "Start training"
    finally:
        restored.close()
