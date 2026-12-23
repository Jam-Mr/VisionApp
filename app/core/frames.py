"""Transactional photo import and video sampling."""
import hashlib
import math
import sqlite3
from contextlib import closing
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff", ".tif"}


def _store(project, frames, progress_cb, checkpoint, sampled):
    directory = project.root / "images"
    created = []
    received = False
    try:
        with closing(sqlite3.connect(project.database)) as db, db:
            seen = set()
            for (filename,) in db.execute("SELECT filename FROM images"):
                checkpoint()
                path = directory / filename
                if Path(filename).name == filename and path.is_file() and not path.is_symlink():
                    seen.add(hashlib.sha256(path.read_bytes()).digest())
            for name, content, (height, width) in frames:
                checkpoint()
                sampled()
                received = True
                digest = hashlib.sha256(content).digest()
                if digest in seen:
                    continue
                seen.add(digest)
                target = directory / name
                index = 1
                while target.exists() or db.execute(
                    "SELECT 1 FROM images WHERE filename=?", (target.name,)
                ).fetchone():
                    index += 1
                    target = directory / f"{Path(name).stem}_{index}{Path(name).suffix}"
                with target.open("xb") as stream:
                    created.append(target)
                    stream.write(content)
                db.execute("INSERT INTO images(filename,width,height) VALUES(?,?,?)",
                           (target.name, width, height))
                if progress_cb:
                    progress_cb(len(created))
            checkpoint()
            if not received:
                raise ValueError("No readable frames or supported photos found")
    except BaseException:
        for target in created:
            target.unlink(missing_ok=True)
        raise
    return len(created)


def import_images(project, sources, progress_cb=None, *, checkpoint=lambda: None, sampled=lambda: None):
    def photos():
        for source in map(Path, sources):
            paths = sorted(source.iterdir()) if source.is_dir() else [source]
            for path in paths:
                if path.is_dir() or path.suffix.lower() not in EXTENSIONS:
                    if path == source:
                        raise ValueError(f"Unsupported image: {path}")
                    continue
                content = path.read_bytes()
                if not content:
                    raise ValueError(f"Empty image: {path}")
                image = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
                if image is None:
                    raise ValueError(f"Invalid image: {path}")
                yield path.name, content, image.shape[:2]
    return _store(project, photos(), progress_cb, checkpoint, sampled)


def extract(project, video, step=None, fps=None, progress_cb=None, *,
            checkpoint=lambda: None, sampled=lambda: None, position=None):
    if step is not None and fps is not None:
        raise ValueError("Choose either step or fps")
    if step is not None and (not math.isfinite(step) or step <= 0):
        raise ValueError("Step must be a positive, finite number of seconds")
    video = Path(video)
    if not video.is_file():
        raise ValueError(f"Video file not found: {video}")
    capture = cv2.VideoCapture(str(video))

    def frames():
        if not capture.isOpened():
            raise ValueError(f"Cannot open video: {video}")
        rate = capture.get(cv2.CAP_PROP_FPS)
        if fps is not None and not (math.isfinite(rate) and 0 < fps <= rate):
            raise ValueError(f"FPS must be positive and at most the source rate ({rate})")
        interval = Fraction(1)
        if step is not None:
            if not math.isfinite(rate) or rate <= 0:
                raise ValueError("Time sampling requires a valid video frame rate")
            interval = Fraction(str(rate)) * Fraction(str(step))
        elif fps is not None:
            interval = Fraction(str(rate)) / Fraction(str(fps))
        index = count = 0
        while True:
            checkpoint()
            ok, frame = capture.read()
            if not ok:
                break
            if position:
                position(index + 1)
            # First frame at or after each target time, without cumulative rounding.
            if index * interval.denominator >= count * interval.numerator:
                ok, data = cv2.imencode(".jpg", frame)
                if not ok:
                    raise ValueError(f"Cannot encode frame {index}")
                yield f"{video.stem}_{index:06d}.jpg", data, frame.shape[:2]
                count += 1
            index += 1

    try:
        return _store(project, frames(), progress_cb, checkpoint, sampled)
    finally:
        capture.release()
