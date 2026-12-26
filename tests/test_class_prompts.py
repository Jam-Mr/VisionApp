"""Restricted vocabulary, worker arguments and suggestion identity."""
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QWidget

from app.cli import main
from app.core import class_prompts
from app.core.auto_annotate import generate, proposals, review
from app.core.editor import Editor
from app.core.exporters.base import inspect_dataset
from app.core.frames import import_images
from app.core.project import Project
from app.gui.auto_dialog import AutoDialog


@pytest.fixture
def store(tmp_path, monkeypatch):
    project = Project.create(tmp_path / "test")
    for i in range(2):
        path = tmp_path / f"frame{i}.png"
        cv2.imencode(".png", np.full((40, 80, 3), i, np.uint8))[1].tofile(path)
        import_images(project, [path])
    monkeypatch.setattr(class_prompts, "CHECKPOINT", tmp_path / "yoloe-26m-seg.pt")
    monkeypatch.setattr(class_prompts, "ENCODER", tmp_path / "mobileclip2_b.ts")
    return Editor(project)


def test_restricted_dialog(store, monkeypatch):
    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.setProperty("uiLanguage", "ru")
    dialog = AutoDialog(parent, store.project, 2)
    dialog.restricted.click()
    assert not dialog.run.isEnabled() and "класс" in dialog.status.text()
    key = store.set_class(None, "Автобус", None)
    dialog = AutoDialog(parent, store.project, 2)
    dialog.restricted.click()
    assert not dialog.run.isEnabled() and "mobileclip2_b.ts" in dialog.status.text()
    for file in (class_prompts.CHECKPOINT, class_prompts.ENCODER):
        file.write_bytes(b"fixture")
    dialog.restricted.click()
    dialog.restricted.click()
    assert dialog.path.isHidden() and not dialog.table.isHidden()
    field = dialog.table.cellWidget(0, 1)
    assert field.text() == "Автобус"
    dialog.scope.setCurrentIndex(1)
    args = []
    monkeypatch.setattr(dialog.process, "start", lambda program, options: args.extend(options))
    field.setText(" ")
    dialog.run.click()
    assert not args and dialog.status.text()
    field.setText("city bus")
    dialog.run.click()
    assert "--project-classes" in args and "--weights" not in args
    assert args[args.index("--image-id") + 1] == "2"
    assert class_prompts.prompt_rows(store) == [(key, "Автобус", "city bus")]
    reopened = AutoDialog(parent, store.project, 2)
    assert reopened.table.cellWidget(0, 1).text() == "city bus"
    parent.close()


def test_validation_before_loading(store, monkeypatch):
    monkeypatch.setattr(class_prompts, "prompted_model", lambda *a: pytest.fail("unexpected load"))
    args = ["auto-annotate", str(store.project.root)]
    assert main(args + ["--project-classes"]) == 1
    store.set_class(None, "one", None)
    store.set_class(None, "two", None)
    for bad in ("1=", "1= TWO ", "5=foo", "bad", "-1=bad"):
        assert main(args + ["--project-classes", "--prompt=" + bad]) == 1
    assert main(args + ["--project-classes", "--prompt", "1=x", "--prompt", "1=y"]) == 1
    assert main(args + ["--weights", "best.pt", "--prompt", "1=x"]) == 1
    assert main(args + ["--weights", "yoloe-26m-seg.pt"]) == 1


def test_exact_class_mapping_and_review(store, monkeypatch):
    person = store.set_class(None, "Адам", None)
    gap = store.set_class(None, "unused", None)
    bus = store.set_class(None, "Автобус", None)
    store.remove_class(gap)
    boxes = SimpleNamespace(cls=np.array([1, 0, -1, 2, .5]), conf=np.full(5, .9),
                            xyxy=np.array([[1, 1, 10+i, 10] for i in range(5)]))
    result = SimpleNamespace(names={0: "junk", 1: "unknown"}, boxes=boxes)

    def load(project, mapping):
        assert mapping == [(person, "Адам", "person"), (bus, "Автобус", "bus")]
        return SimpleNamespace(predict=lambda *a, **kw: [result])

    monkeypatch.setattr(class_prompts, "prompted_model", load)
    assert main(["auto-annotate", str(store.project.root), "--project-classes",
                 "--prompt", f"{person}=person", "--prompt", f"{bus}=bus", "--image-id", "2"]) == 0
    rows = proposals(store, 2)
    assert [r[1] for r in rows] == ["Автобус", "Адам"]
    assert not proposals(store, 1) and not store.boxes(2)
    assert [item.key for item in inspect_dataset(store.project).selected(False)] == [1]
    assert generate(store.project, None, image_id=2, project_classes=True) == (0, 0)
    review(store, 2, True, rows[0][0])
    assert store.boxes(2)[0][1] == bus
    store.remove_class(person)
    with pytest.raises(ValueError, match="Class changed"):
        review(store, 2, True)
    review(store, 2, False)
    assert [c[0] for c in store.classes()] == [bus]
