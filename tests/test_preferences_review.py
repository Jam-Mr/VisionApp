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


def test_auto_dialog_iou(sample, monkeypatch, tmp_path):
    from app.gui.auto_dialog import AutoDialog

    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        window.setProperty("uiLanguage", "kk")
        dialog = AutoDialog(window, sample.project)
        assert dialog.iou.value() == 0.45
        assert "нысандарды" in dialog.iou.toolTip()
        weights = tmp_path / "model.pt"
        weights.touch()
        dialog.path.setText(str(weights))
        args = []
        monkeypatch.setattr(dialog.process, "start", lambda program, options: args.extend(options))
        dialog.iou.setValue(0.35)
        dialog.run.click()
        assert args[args.index("--iou") + 1] == "0.35"
        assert not dialog.iou.isEnabled()
        dialog.finish(0)
        assert dialog.iou.isEnabled()
    finally:
        window.close()


@pytest.mark.parametrize("options, expected", [([], 0.70), (["--iou", "0.45"], 0.45)])
def test_auto_cli_iou(sample, monkeypatch, options, expected):
    from app.cli import main

    seen = []

    def predict(frame, **kwargs):
        seen.append(kwargs["iou"])
        return [SimpleNamespace(boxes=SimpleNamespace(cls=np.array([]), conf=np.array([]),
                                                      xyxy=np.array([])))]

    monkeypatch.setattr("app.core.auto_annotate._model", lambda *args: SimpleNamespace(predict=predict))
    main(["auto-annotate", str(sample.project.root), "--weights", "test.pt", *options])
    assert seen == [expected, expected]
    with pytest.raises(ValueError, match="IoU"):
        generate(sample.project, "test.pt", iou=1.1)


def test_optional_yoloe_checkpoint(sample, monkeypatch, tmp_path):
    from app.gui import auto_dialog
    from app.core.detector import YOLOE_CHECKPOINT

    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        path = tmp_path / YOLOE_CHECKPOINT
        monkeypatch.setattr(auto_dialog, "OPTIONAL_MODEL", path)
        path.with_suffix(".pt.download").write_bytes(b"partial")
        assert auto_dialog.AutoDialog(window, sample.project).models.count() == 0
        path.write_bytes(b"fixture")
        dialog = auto_dialog.AutoDialog(window, sample.project)
        assert dialog.models.currentText() == path.name
        assert dialog.path.text() == str(path)
        assert not dialog.experimental.isHidden()
        dialog.path.setText(str(tmp_path / "best.pt"))
        assert dialog.experimental.isHidden()
        dialog.path.setText(str(path))
        assert not dialog.experimental.isHidden()
    finally:
        window.close()


def test_project_model_and_current_frame(sample, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog
    from app.gui.auto_dialog import AutoDialog
    from app.cli import main

    app = QApplication.instance() or QApplication([])
    window = Workspace()
    project = sample.project
    try:
        for name in ("train-a", "train-b"):
            weights = project.root / "runs" / name / "weights"
            weights.mkdir(parents=True)
            (weights / "best.pt").touch()
        dialog = AutoDialog(window, project, 2)
        assert {dialog.models.itemText(i) for i in range(2)} == {"train-a", "train-b"}
        dialog.models.setCurrentIndex(1)
        assert dialog.path.text() == dialog.models.currentData()
        local = tmp_path / "local.pt"
        local.touch()
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(local), ""))
        dialog.browse.click()
        assert dialog.path.text() == str(local) and dialog.models.currentIndex() == -1
        assert "(2)" in dialog.scope.currentText()
        dialog.scope.setCurrentIndex(1)
        args = []
        monkeypatch.setattr(dialog.process, "start", lambda program, options: args.extend(options))
        dialog.run.click()
        assert not dialog.scope.isEnabled() and not dialog.models.isEnabled()
        main(args[args.index("auto-annotate"):])
        assert pending_images(sample) == {2: 2}
        assert generate(project, local, image_id=1) == (0, 0)
        assert generate(project, local, image_id=2) == (0, 0)
        assert sample.boxes(1) and not sample.boxes(3)
        assert AutoDialog(window, project, 2).scope.count() == 1
        assert generate(project, local, image_id=3) == (1, 2)
        assert not AutoDialog(window, project, 3).run.isEnabled()
        assert [s.key for s in inspect_dataset(project).selected(False)] == [1]
    finally:
        window.close()


def test_recent_button_clearance(tmp_path):

    app = QApplication.instance() or QApplication([])
    window = Workspace()
    try:
        for name in ("First", "Second"):
            window.open_project(tmp_path / name, create=True)
        window.resize(500, 670)
        window.show()
        for language in range(3):
            window.language.setCurrentIndex(language)
            for theme in range(3):
                window.appearance.setCurrentIndex(theme)
                app.processEvents()
                button = window.switch_recent
                assert button.isVisible() and window.width() == 500
                assert button.menu() is window.recent_menu
                # Compare rendered pixels with and without the caption, including
                # a deliberately oversized label to exercise fallback font widths.
                label = button.text()
                for text in (label, label * 4):
                    button.setText(text)
                    rendered = button.grab().toImage()
                    button.setText("")
                    empty = button.grab().toImage()
                    width = rendered.width()
                    gutter = round(26 * rendered.devicePixelRatio())
                    assert rendered != empty
                    assert rendered.copy(width-gutter, 0, gutter, rendered.height()) == empty.copy(
                        width-gutter, 0, gutter, empty.height())
                button.setText(label)
                if language == 2:
                    assert button.text() == "Недавние"
    finally:
        window.close()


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


def test_partial_review_is_excluded_from_counts(sample):
    generate(sample.project, "test.pt")
    review(sample, 2, True, proposals(sample, 2)[0][0])
    data = inspect_dataset(sample.project)
    assert data.counts == {0: 1}
    assert [row.key for row in data.selected(False)] == [1]
    review(sample, 2, False)
    assert inspect_dataset(sample.project).counts == {0: 2}


def test_prediction_confidence_survives_box_and_track_undo(sample):
    from app.core.tracks import TrackCommand
    from app.gui.main_window import BoxCommand

    def metadata():
        with sample.connection() as db:
            return db.execute("SELECT box,origin,score FROM accepted_predictions").fetchall()

    generate(sample.project, "test.pt")
    review(sample, 2, True, proposals(sample, 2)[0][0])
    box = sample.boxes(2)[0]
    saved = [(box[0], "auto", 0.95)]
    delete = BoxCommand(box, None)
    for _ in range(2):
        delete.apply(sample, 2, False)
        assert not metadata()
        delete.apply(sample, 2, True)
        assert metadata() == saved
    with sample.connection() as db:
        db.execute("INSERT INTO video_frames VALUES (2,'clip',15)")
    link = TrackCommand(None, box, box)
    link.apply(sample, 2)
    link.apply(sample, 2, undo=True)
    assert metadata() == saved
    link.apply(sample, 2)
    assert metadata() == saved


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
