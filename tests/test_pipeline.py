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


def test_export(project, video):
    extract(project, video, step=1)
    with pytest.raises(ValueError):
        annotate(project, rows(project)[0][0], "bad", (0, 0, 81, 40))
    for name, _, _ in rows(project)[:2]:
        annotate(project, name, "box", (0, 0, 40, 20))
    paths = []
    for directory in ("one", "two"):
        root = project.root / "datasets" / directory
        config = YoloExporter().export(project, root)
        assert 'names: ["box"]' in config.read_text()
        labels = sorted(root.glob("labels/*/*.txt"))
        assert len(labels) == 2
        assert all(p.read_text().strip() == "0 0.25 0.25 0.5 0.5" for p in labels)
        paths.append([p.relative_to(root) for p in labels])
    assert paths[0] == paths[1]
