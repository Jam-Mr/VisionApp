import json
import os
import sqlite3
import xml.etree.ElementTree as ET
from contextlib import closing

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from app.core.annotations import annotate
from app.core.exporters import EXPORTERS
from app.core.exporters.base import inspect_dataset, split_counts
from app.core.frames import import_images
from app.core.project import Project
from app.gui.workspace import Workspace


@pytest.fixture
def project(tmp_path):
    project = Project.create(tmp_path / "Example")
    for i in range(6):
        image = tmp_path / f"{i}.png"
        assert cv2.imwrite(str(image), np.full((40, 80, 3), i*10, np.uint8))
        import_images(project, [image])
        if i < 5:
            annotate(project, image.name, "object & test", (10, 5, 50, 25))
    return project


def test_formats(project, tmp_path):
    for fmt, cls in EXPORTERS.items():
        cls(seed=7).export(project, tmp_path / fmt, split=.2, test=.2)
    yolo = tmp_path / "yolo"
    assert "test: images/test" in (yolo / "data.yaml").read_text()
    voc = tmp_path / "voc"
    all_ids = set()
    for group, size in (("train", 3), ("val", 1), ("test", 1)):
        ids = {int(p.stem) for p in (yolo / "images" / group).iterdir()}
        assert len(ids) == size and not ids & all_ids
        all_ids.update(ids)
        coco = tmp_path / "coco"
        data = json.loads((coco / "annotations" / f"instances_{group}.json").read_text())
        assert {i["id"] for i in data["images"]} == ids
        assert data["categories"] == [{"id": 1, "name": "object & test"}]
        assert len(data["annotations"]) == size
        for box in data["annotations"]:
            assert box["bbox"] == [10, 5, 40, 20] and box["area"] == 800
            assert box["category_id"] == 1 and box["image_id"] in ids
        assert ids == set(map(int, (voc / "ImageSets/Main" / f"{group}.txt").read_text().split()))
        for key in ids:
            xml = ET.parse(voc / "Annotations" / f"{key}.xml")
            assert xml.findtext("object/name") == "object & test"
            assert [int(node.text) for node in xml.find("object/bndbox")] == [11, 6, 50, 25]
            assert (voc / "JPEGImages" / xml.findtext("filename")).is_file()
            label = yolo / "labels" / group / f"{key}.txt"
            assert label.read_text().strip() == "0 0.375 0.375 0.5 0.5"
    assert len(all_ids) == 5


def test_missing_and_empty(project, tmp_path):
    target = tmp_path / "data"
    EXPORTERS["yolo"]().export(project, target, skip_empty=False)
    assert len(list(target.glob("labels/*/*.txt"))) == 6
    assert next(target.glob("labels/*/6.txt")).read_text() == ""
    with pytest.raises(FileExistsError):
        EXPORTERS["yolo"]().export(project, target)
    (project.root / "images/5.png").unlink()
    assert len(inspect_dataset(project).missing) == 1
    (project.root / "images/1.png").unlink()
    with pytest.raises(ValueError, match="Missing annotated"):
        EXPORTERS["coco"]().export(project, tmp_path / "bad")


def test_failure_and_cancellation(project, tmp_path):
    target = tmp_path / "data"
    def cancel():
        raise InterruptedError
    with pytest.raises(InterruptedError):
        EXPORTERS["voc"]().export(project, target, checkpoint=cancel)
    assert not target.exists()
    (project.root / "images/2.png").write_bytes(b"invalid")
    with pytest.raises(ValueError, match="Unreadable"):
        EXPORTERS["yolo"]().export(project, target)
    assert not target.exists()
    with closing(sqlite3.connect(project.database)) as db, db:
        db.execute("UPDATE annotations SET x_max=999")
    with pytest.raises(ValueError, match="Invalid box"):
        EXPORTERS["yolo"]().export(project, target, decode=False)
    assert not target.exists()


def test_sizes():
    assert split_counts(30, .2) == {"train": 24, "val": 6}
    assert split_counts(3, .01, .01) == {"train": 1, "val": 1, "test": 1}
    for args in [(2, .2, .2), (10, .9, .1), (4, 0, 0)]:
        with pytest.raises(ValueError):
            split_counts(*args)


def test_versioned_export_detects_edits_and_survives_move(project, tmp_path):
    from app.core.editor import Editor
    from app.core.revisions import MANIFEST, is_stale

    output = project.root / "datasets" / "snapshot"
    config = EXPORTERS["yolo"](seed=19).export(project, output)
    info = json.loads((output / MANIFEST).read_text())
    assert info["seed"] == 19 and info["counts"] == {"train": 4, "val": 1}
    assert not is_stale(project, config)
    store = Editor(project)
    key, name, _ = store.classes()[0]
    store.set_class(key, name, "#aabbcc")
    assert not is_stale(project, config)
    with pytest.raises(ValueError):
        store.change(1, None, (None, key, 0, 0, 99, 99))
    assert not is_stale(project, config)
    annotate(project, "1.png", name, (1, 1, 12, 12))
    moved = Project.open(project.root.rename(tmp_path / "renamed"))
    old = moved.root / "datasets/snapshot/data.yaml"
    assert is_stale(moved, old)
    fresh = EXPORTERS["yolo"]().export(moved, moved.root / "datasets/new")
    assert not is_stale(moved, fresh)
    assert not is_stale(moved, tmp_path / "external/data.yaml")


def test_training_warns_on_old_export_and_missing_classes(project):
    app = QApplication.instance() or QApplication([])
    window = Workspace()
    window.training.probed = True
    try:
        window.open_project(project.root)
        EXPORTERS["yolo"]().export(project, project.root / "datasets/old")
        window.store.set_class(None, "other", None)
        window.show_training()
        assert not window.training.dataset_warning.isHidden()
        window.show_export()
        assert "Missing from training: other" in window.export_page.warning.text()
        assert "Missing from validation: other" in window.export_page.warning.text()
        window.export_page.last_yaml = EXPORTERS["yolo"]().export(project, project.root / "datasets/new")
        window.show_training()
        assert window.training.dataset_warning.isHidden()
    finally:
        window.close()


def test_gui_export(project):
    app = QApplication.instance() or QApplication([])
    workspace = Workspace()
    try:
        workspace.open_project(project.root)
        workspace.export_button.click()
        page = workspace.export_page
        assert workspace.stack.currentWidget() is page
        assert "5 annotated" in page.summary.text()
        workspace.collect.click()
        annotate(project, "0.png", "object & test", (1, 1, 5, 5))
        workspace.export_button.click()
        assert "6 boxes" in page.summary.text()
        page.parts[0].setValue(60)
        assert not page.run.isEnabled()
        page.parts[2].setValue(20)
        assert page.counts[0].text() == "3 images"
        for i, fmt in enumerate(EXPORTERS):
            page.fmt.setCurrentIndex(i)
            page.run.click()
            assert page.job.wait(5000)
            app.processEvents()
            assert page.job is None and page.progress.value() == 100
            assert (project.root / "datasets" / fmt).is_dir()
        assert page.last_yaml.is_file()
    finally:
        workspace.close()


def test_control_click_areas(project):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    app = QApplication.instance() or QApplication([])
    workspace = Workspace()
    try:
        workspace.show()
        workspace.open_project(project.root)
        workspace.show_export()
        app.processEvents()
        page = workspace.export_page
        for field in (page.seed, page.parts[0], workspace.training.epochs,
                      workspace.detection.confidence, workspace.detection.iou, workspace.preview.step):
            if field is workspace.training.epochs:
                workspace.stack.setCurrentWidget(workspace.training)
                app.processEvents()
            if field is workspace.detection.confidence:
                workspace.stack.setCurrentWidget(workspace.detection)
                app.processEvents()
            if field is workspace.preview.step:
                workspace.show_collection()
                workspace.preview.show()
                app.processEvents()
            initial = field.value()
            right = field.rect().right()
            middle = field.height() // 2
            QTest.mouseClick(field, Qt.LeftButton, pos=QPoint(right - 62, middle))
            QTest.mouseClick(field, Qt.LeftButton, pos=QPoint(right - 16, 2))
            assert field.value() == pytest.approx(initial)
            QTest.mouseClick(field, Qt.LeftButton, pos=QPoint(right - 16, middle))
            assert field.value() == pytest.approx(initial + field.singleStep())
            QTest.mouseClick(field, Qt.LeftButton, pos=QPoint(right - 40, middle))
            assert field.value() == pytest.approx(initial)
        for box in (page.skip, page.decode):
            label = box.text()
            assert label and box.isChecked()
            QTest.mouseClick(box, Qt.LeftButton, pos=QPoint(10, box.height() // 2))
            assert not box.isChecked() and box.text() == label
            QTest.mouseClick(box, Qt.LeftButton, pos=QPoint(48, box.height() // 2))
            assert box.isChecked() and box.text() == label
    finally:
        workspace.close()
