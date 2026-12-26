"""Shared snapshot, split allocation and staged dataset publication."""
import math
import json
import random
import shutil
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core.project import image_path
from app.core.revisions import MANIFEST, ensure_revisions, revision


@dataclass
class Sample:
    key: int
    path: Path
    width: int
    height: int
    boxes: list
    source: str | None = None
    pending: bool = False

    @property
    def filename(self):
        return f"{self.key}{self.path.suffix.lower()}"


@dataclass
class Dataset:
    names: list
    samples: list
    missing: list
    revision: tuple | None = None

    @property
    def counts(self):
        return Counter(box[0] for item in self.samples if not item.pending for box in item.boxes)

    def selected(self, skip_empty):
        return [s for s in self.samples if not s.pending and (s.boxes or not skip_empty)]


def inspect_dataset(project):
    samples, missing = [], []
    boxes = defaultdict(list)
    folder = project.image_dir
    with closing(project.connect()) as db:
        db.execute("BEGIN")
        version = revision(db)
        sources = {}
        pending = set()
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='suggestions'").fetchone():
            pending = {row[0] for row in db.execute("SELECT DISTINCT image FROM suggestions")}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='video_frames'").fetchone():
            sources = dict(db.execute("SELECT image,source FROM video_frames"))
        names = dict(db.execute("SELECT id,name FROM classes ORDER BY id"))
        indices = {key: i for i, key in enumerate(names)}
        for image, cls, *coords in db.execute(
            "SELECT image_id,class_id,x_min,y_min,x_max,y_max FROM annotations ORDER BY id"
        ):
            if cls not in indices:
                raise ValueError(f"Unknown class for image {image}")
            boxes[image].append((indices[cls], *coords))
        for key, name, w, h in db.execute("SELECT id,filename,width,height FROM images ORDER BY id"):
            path = image_path(folder, name)
            annotations = boxes.pop(key, [])
            item = Sample(key, path, w, h, annotations, sources.get(key), key in pending)
            (samples if path.is_file() else missing).append(item)
    if boxes:
        raise ValueError("Annotations refer to unknown images")
    return Dataset(list(names.values()), samples, missing, version)


def missing_classes(groups, names):
    """List classes that a split cannot train or evaluate."""
    missing = {}
    for group in ("train", "val"):
        present = {box[0] for item in groups[group] for box in item.boxes}
        absent = [name for index, name in enumerate(names) if index not in present]
        if absent:
            missing[group] = absent
    return missing


def split_counts(total, val, test=0):
    if not (0 < val < 1 and 0 <= test < 1 and val + test < 1):
        raise ValueError("Training and validation must both be positive. Percentages must total 100%.")
    weights = {"train": 1-val-test, "val": val}
    if test:
        weights["test"] = test
    if total < len(weights):
        raise ValueError(f"Select at least {len(weights)} images for this split.")
    targets = {k: total*v for k, v in weights.items()}
    sizes = {k: max(1, math.floor(v)) for k, v in targets.items()}
    while sum(sizes.values()) < total:
        sizes[max(sizes, key=lambda k: targets[k]-sizes[k])] += 1
    while sum(sizes.values()) > total:
        sizes[max((k for k in sizes if sizes[k] > 1), key=lambda k: sizes[k]-targets[k])] -= 1
    return sizes


def partition(items, val, test, seed, by_video=True):
    targets = split_counts(len(items), val, test)
    groups = {name: [] for name in targets}
    units = defaultdict(list)
    for item in items:
        units[item.source if by_video and item.source else item.key].append(item)
    if len(units) < len(groups):
        raise ValueError("Add independent videos or photos, or disable grouping to allow overlapping sources.")
    batches = list(units.values())
    random.Random(seed).shuffle(batches)
    if len(batches) == len(items):
        ordered = [batch[0] for batch in batches]
        offset = 0
        for name, size in targets.items():
            groups[name] = ordered[offset:offset + size]
            offset += size
        return groups
    batches.sort(key=len, reverse=True)
    for i, batch in enumerate(batches):
        empty = [name for name, group in groups.items() if not group]
        choices = empty if len(batches) - i == len(empty) else groups
        name = max(choices, key=lambda k: targets[k] - len(groups[k]))
        groups[name].extend(batch)
    return groups


def validate(item, decode):
    w, h = item.width, item.height
    for _, left, top, right, bottom in item.boxes:
        if not (0 <= left < right <= w and 0 <= top < bottom <= h):
            raise ValueError(f"Invalid box in {item.path.name}")
    if decode:
        import cv2
        import numpy as np
        data = np.fromfile(item.path, dtype=np.uint8)
        frame = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
        if frame is None or frame.shape[:2] != (h, w):
            raise ValueError(f"Unreadable or changed image: {item.path.name}")


class Exporter:
    def __init__(self, seed=42):
        self.seed = seed

    def export(self, project, out_dir, split=0.2, *, test=0, skip_empty=True,
               decode=True, progress=None, checkpoint=None, by_video=True):
        ensure_revisions(project)
        data = inspect_dataset(project)
        for item in data.missing:
            if item.boxes:
                raise ValueError(f"Missing annotated image: {item.path.name}")
        if not data.names or any(not name.strip() for name in data.names):
            raise ValueError("Create valid classes before exporting.")
        items = data.selected(skip_empty)
        groups = partition(items, split, test, self.seed, by_video)
        target = Path(out_dir).absolute()
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Choose a new output folder. Already exists: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as tmp:
            root = Path(tmp) / "dataset"
            root.mkdir()
            done = 0
            for group, samples in groups.items():
                for item in samples:
                    if checkpoint:
                        checkpoint()
                    validate(item, decode)
                    self.write_sample(root, group, item, data.names)
                    done += 1
                    if progress:
                        progress(done, len(items))
            result = self.finish(root, groups, data.names)
            project_id, number = data.revision
            manifest = dict(project_id=project_id, revision=number, seed=self.seed,
                            by_video=by_video, skip_empty=skip_empty, val=split, test=test,
                            counts={name: len(group) for name, group in groups.items()},
                            missing_classes=missing_classes(groups, data.names))
            (root / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
            if checkpoint:
                checkpoint()
            root.rename(target)
        return target / result

    def write_sample(self, root, group, item, names):
        directory = root / "images" / group
        directory.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(item.path, directory / item.filename)

    def finish(self, root, groups, names):
        raise NotImplementedError
