import sqlite3
from contextlib import closing

import cv2
import numpy as np
import pytest

from app.cli import main
from app.core.annotations import annotate
from app.core.editor import Editor
from app.core.frames import extract, import_images
from app.core.project import Project
from app.core.exporters.yolo import YoloExporter


@pytest.fixture
def project(tmp_path):
    return Project.create(tmp_path / "demo")


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "test.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (80, 40))
    assert writer.isOpened()
    for n in range(21):
        writer.write(np.full((40, 80, 3), n * 10, np.uint8))
    writer.release()
    return path


def rows(project):
    with closing(sqlite3.connect(project.database)) as db:
        return db.execute("SELECT filename,width,height FROM images ORDER BY id").fetchall()


def test_class_colors(project):
    editor = Editor(project)
    editor.set_class(None, "custom", "#52D6BB")
    for i in range(63):
        editor.set_class(None, str(i), None)
    assert len({color.lower() for _, _, color in editor.classes()}) == 64


def test_extract_cli(project, video):
    assert main(["extract", str(project.root), str(video), "--step", "1"]) == 0
    assert rows(project) == [(f"test_{i:06d}.jpg", 80, 40) for i in (0, 10, 20)]


def test_trim_cli(project, video):
    original = video.read_bytes()
    assert main(["extract", str(project.root), str(video), "--step", "0.25",
                 "--start-frame", "4", "--end-frame", "12"]) == 0
    assert rows(project) == [(f"test_{i:06d}.jpg", 80, 40) for i in (4, 7, 9, 12)]
    assert video.read_bytes() == original


def test_tracks(project, video):
    from app.core.tracks import context, TrackCommand
    from app.core.collection import delete_images

    extract(project, video, step=0.25)
    store = Editor(project)
    cls = store.set_class(None, "car", None)
    images, _ = store.images()
    a, b, c, d, e = [row[0] for row in images[:5]]

    def link(image, x, track=None):
        box = store.change(image, None, (None, cls, x, 0, x + 8, 10))
        op = TrackCommand(track, box, box)
        op.apply(store, image)
        return op

    start = link(a, 0)
    track = start.track
    end = link(e, 20, track)
    assert context(store, b)[0] == 3
    assert store.boxes(b)[0][2] == 6
    assert store.boxes(d)[0][2] == 16
    end.apply(store, e, True)
    assert not store.boxes(b) and store.boxes(e) == [end.old]
    end.apply(store, e)
    old, = store.boxes(c)
    edit = TrackCommand(track, old, (*old[:2], 15, 0, 23, 10), "edit")
    edit.apply(store, c)
    assert context(store, c)[1][0][-1] == "keyframe"
    assert store.boxes(b)[0][2] == 9
    edit.apply(store, c, True)
    assert store.boxes(c) == [old]
    outside = TrackCommand(track, None, None, "outside")
    outside.apply(store, c)
    assert store.boxes(b)[0][2] == 0
    assert not store.boxes(c) and not store.boxes(d) and store.boxes(e)
    outside.apply(store, c, True)
    assert store.boxes(b)[0][2] == 6
    extract(project, video, start=1, end=1)
    assert store.boxes(store.images()[0][1][0])[0][2] == 2
    delete_images(store, [e])
    assert not store.boxes(b)
    project.validate()


def test_grouped_split(project, video):
    from app.core.exporters.base import inspect_dataset, partition
    from dataclasses import replace

    extract(project, video, step=0.25)
    frames = inspect_dataset(project).samples
    assert len({s.source for s in frames}) == 1 and frames[0].source
    with pytest.raises(ValueError, match="independent"):
        partition(frames, 0.2, 0, 42)
    items = frames + [replace(s, key=s.key + 100, source="second") for s in frames[:3]]
    groups = partition(items, 0.2, 0, 42)
    assert groups == partition(items, 0.2, 0, 42)
    assert groups["train"] == frames and groups["val"] == items[-3:]


def test_link_video_gui(project, video, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.gui.main_window import Window
    app = QApplication.instance() or QApplication([])
    extract(project, video, step=1)
    window = Window()
    try:
        window.open_project(project.root)
        window.save_class(None, "car", None)
        for x in (0, 20):
            if x:
                window.navigate(2)
            window.edit(None, (None, window.canvas.active, x, 0, x + 8, 10))
            window.keyframe.click()
        window.navigate(-1)
        box, = window.canvas.boxes
        assert box[2] == 10 and box[0] in window.canvas.interpolated
        window.edit(box, (*box[:2], 12, 0, 20, 10))
        assert not window.canvas.interpolated
        window.undo()
        assert window.canvas.interpolated
        window.redo()
        assert window.canvas.boxes[0][2] == 12
    finally:
        window.close()


@pytest.mark.parametrize("start,end", [(-1, 2), (5, 4), (19, 23)])
def test_invalid_trim_rolls_back(project, video, start, end):
    with pytest.raises(ValueError):
        extract(project, video, start=start, end=end)
    assert not rows(project)
    assert not list((project.root / "images").iterdir())


def test_trim_preview(project, video, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.gui.stage1_collect import Preview, ImportJob

    app = QApplication.instance() or QApplication([])
    preview = Preview()
    try:
        preview.load(video, project)
        preview.step.setValue(0.2)
        preview.slider.setValue(4)
        preview.mark_in.click()
        preview.slider.setValue(8)
        preview.mark_out.click()
        assert "3 frames" in preview.summary.text()
        from app.gui.disabled_help import reason_for
        preview.slider.setValue(2)
        assert "In marker" in reason_for(preview.mark_out)
        preview.slider.setValue(9)
        assert "Out marker" in reason_for(preview.mark_in)
        preview.slider.setValue(8)
        assert not reason_for(preview.mark_in) and not reason_for(preview.mark_out)
        preview.toggle()
        assert preview.slider.value() == 4
        for _ in range(4):
            preview.advance()
        assert not preview.timer.isActive() and preview.slider.value() == 8
        preview.load(video, Project.open(project.root))
        assert preview.slider.bounds == (4, 8)
        assert preview.slider.value() == 4
        preview.mark_out.click()
        assert "1 frame" in preview.summary.text()
        job = ImportJob(project, [video], preview.step.value(), 1, preview.slider.bounds)
        job.start()
        assert job.wait(5000)
        assert rows(project) == [("test_000004.jpg", 80, 40)]
        preview.full.click()
        assert preview.slider.bounds == (0, 20)

        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest

        app.processEvents()
        preview.toggle()
        assert preview.timer.isActive()
        bar = preview.slider
        QTest.mouseClick(bar, Qt.LeftButton, pos=QPoint(bar.width() - 1, bar.height() // 2))
        assert not preview.timer.isActive()
        assert preview.current == bar.value() == 20
        QTest.mouseClick(bar, Qt.LeftButton, pos=QPoint(0, bar.height() // 2))
        assert preview.current == bar.value() == 0
        assert bar.bounds == (0, 20)
    finally:
        preview.reset()
        preview.close()


@pytest.mark.parametrize("seconds,indices", [
    ("0.1", range(21)), ("0.25", [0, 3, 5, 8, 10, 13, 15, 18, 20]),
    ("0.01", range(21)), ("10", [0]),
])
def test_seconds(project, video, seconds, indices):
    assert main(["extract", str(project.root), str(video), "--step", seconds]) == 0
    assert rows(project) == [(f"test_{i:06d}.jpg", 80, 40) for i in indices]


def test_rate(project, video):
    progress = []
    assert extract(project, video, fps=2, progress_cb=progress.append) == 5
    assert progress == [1, 2, 3, 4, 5]
    assert rows(project)[1][0] == "test_000005.jpg"


@pytest.mark.parametrize("options", [{"fps": 11}, {"step": 0}, {"fps": 0}, {"step": 1, "fps": 2}])
def test_bad_sampling(project, video, options):
    with pytest.raises(ValueError):
        extract(project, video, **options)
    assert not rows(project)


def test_import(project, tmp_path):
    source = tmp_path / "photos"
    source.mkdir()
    image = source / "a.png"
    assert cv2.imwrite(str(image), np.zeros((40, 80, 3), np.uint8))
    assert import_images(project, [source, image]) == 1
    assert import_images(project, [image]) == 0
    assert cv2.imwrite(str(image), np.ones((40, 80, 3), np.uint8))
    assert import_images(project, [image]) == 1
    assert rows(project) == [("a.png", 80, 40), ("a_2.png", 80, 40)]
    bad = source / "broken.jpg"
    bad.write_bytes(b"broken")
    assert cv2.imwrite(str(image), np.full((40, 80, 3), 50, np.uint8))
    with pytest.raises(ValueError):
        import_images(project, [image, bad])
    assert len(rows(project)) == len(list((project.root / "images").iterdir())) == 2


def test_repeat_extraction_and_renamed_copy(project, video, tmp_path):
    assert extract(project, video, step=1) == 3
    assert extract(project, video, step=1) == 0
    renamed = tmp_path / "copy.jpg"
    renamed.write_bytes((project.root / "images" / rows(project)[0][0]).read_bytes())
    assert import_images(project, [renamed]) == 0
    assert len(rows(project)) == 3


def test_video_export_caution(project, video):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.gui.export_page import ExportPage

    app = QApplication.instance() or QApplication([])
    extract(project, video, step=1)
    for name, _, _ in rows(project):
        annotate(project, name, "box", (0, 0, 40, 20))
    page = ExportPage()
    page.load(project)
    assert not page.run.isEnabled()
    page.by_video.setChecked(False)
    assert page.run.isEnabled()
    assert "same video" in page.warning.text()
    assert "unreliable" in page.warning.text()
    assert "without source links" not in page.warning.text()
    with project.connect() as db:
        db.execute("DELETE FROM video_frames")
    db.close()
    page.load(project)
    page.by_video.setChecked(True)
    assert page.run.isEnabled()
    assert "without source links" in page.warning.text()
    for i, sample in enumerate(page.data.samples):
        sample.path = project.root / f"photo_{i}.jpg"
    page.update_counts()
    assert "without source links" not in page.warning.text()
    assert extract(project, video, step=1) == 0
    page.load(project)
    page.by_video.setChecked(True)
    assert not page.run.isEnabled()
    page.close()


def test_export(project, video):
    extract(project, video, step=1)
    with pytest.raises(ValueError):
        annotate(project, rows(project)[0][0], "bad", (0, 0, 81, 40))
    for name, _, _ in rows(project)[:2]:
        annotate(project, name, "box", (0, 0, 40, 20))
    paths = []
    for directory in ("one", "two"):
        root = project.root / "datasets" / directory
        config = YoloExporter().export(project, root, by_video=False)
        assert 'names: ["box"]' in config.read_text()
        labels = sorted(root.glob("labels/*/*.txt"))
        assert len(labels) == 2
        assert all(p.read_text().strip() == "0 0.25 0.25 0.5 0.5" for p in labels)
        paths.append([p.relative_to(root) for p in labels])
    assert paths[0] == paths[1]
