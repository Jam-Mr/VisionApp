"""Transactional photo import and video sampling."""
import hashlib
import math
from contextlib import closing
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
from app.core.project import image_path
from app.core.tracks import ensure_tables, rebuild

EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff", ".tif"}


def _file_digest(path, checkpoint):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            checkpoint()
            digest.update(block)
    return digest.digest()


def _existing_images(db, directory, checkpoint):
    """Reuse hashes while file size and modification time are unchanged."""
    db.execute("""CREATE TABLE IF NOT EXISTS image_hashes(
        image INTEGER PRIMARY KEY REFERENCES images ON DELETE CASCADE,
        size INTEGER NOT NULL, modified INTEGER NOT NULL, digest BLOB NOT NULL)""")
    seen, updates = {}, []
    for key, name, size, modified, digest in db.execute("""
            SELECT i.id,i.filename,h.size,h.modified,h.digest
            FROM images i LEFT JOIN image_hashes h ON i.id=h.image"""):
        checkpoint()
        path = image_path(directory, name)
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        if (size, modified) != (info.st_size, info.st_mtime_ns):
            digest = _file_digest(path, checkpoint)
            updates.append((key, info.st_size, info.st_mtime_ns, digest))
        seen[digest] = (key, name)
    return seen, updates


def _store(project, frames, progress_cb, checkpoint, sampled, source=None):
    directory = project.image_dir
    created = []
    received = False
    try:
        with closing(project.connect()) as db, db:
            if source:
                ensure_tables(db)
            seen, updates = _existing_images(db, directory, checkpoint)
            linked = False
            for name, content, (height, width), *indices in frames:
                checkpoint()
                sampled()
                received = True
                digest = hashlib.sha256(content).digest()
                if digest in seen:
                    key, filename = seen[digest]
                    if source and filename == name:
                        linked |= bool(db.execute("INSERT OR IGNORE INTO video_frames VALUES(?,?,?)",
                                                  (key, source, indices[0])).rowcount)
                    continue
                target = image_path(directory, name)
                index = 1
                while target.exists() or db.execute(
                    "SELECT 1 FROM images WHERE filename=?", (target.name,)
                ).fetchone():
                    index += 1
                    target = directory / f"{Path(name).stem}_{index}{Path(name).suffix}"
                with target.open("xb") as stream:
                    created.append(target)
                    stream.write(content)
                key = db.execute("INSERT INTO images(filename,width,height) VALUES(?,?,?)",
                                 (target.name, width, height)).lastrowid
                seen[digest] = (key, target.name)
                info = target.stat()
                updates.append((key, info.st_size, info.st_mtime_ns, digest))
                if source:
                    db.execute("INSERT INTO video_frames VALUES(?,?,?)", (key, source, indices[0]))
                    linked = True
                if progress_cb:
                    progress_cb(len(created))
            db.executemany("INSERT OR REPLACE INTO image_hashes VALUES(?,?,?,?)", updates)
            if linked:
                for track, in db.execute("SELECT id FROM tracks WHERE source=?", (source,)).fetchall():
                    checkpoint()
                    rebuild(db, track)
            checkpoint()
            if not received:
                raise ValueError("No readable frames or supported photos found")
    except BaseException:
        for target in created:
            target.unlink(missing_ok=True)
        raise
    return len(created)


def import_images(project, sources, progress_cb=None, *, checkpoint=lambda: None, sampled=lambda: None,
                  on_unreadable=None):
    """Report and skip damaged inputs when requested. Storage errors always roll back."""
    def photos():
        for source in map(Path, sources):
            paths = sorted(source.iterdir()) if source.is_dir() else [source]
            for path in paths:
                checkpoint()
                if path.is_dir() or path.suffix.lower() not in EXTENSIONS:
                    if path == source:
                        raise ValueError(f"Unsupported image: {path}")
                    continue
                try:
                    content = path.read_bytes()
                    if not content:
                        raise ValueError(f"Empty image: {path}")
                    image = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
                    if image is None:
                        raise ValueError(f"Invalid image: {path}")
                except (OSError, ValueError, cv2.error) as exc:
                    if on_unreadable is None:
                        raise
                    on_unreadable(path, exc)
                    continue
                yield path.name, content, image.shape[:2]
    return _store(project, photos(), progress_cb, checkpoint, sampled)


def video_key(path):
    path = Path(path)
    stat = path.stat()
    return f"{path.name}:{stat.st_size}:{stat.st_mtime_ns}"


def video_range(project, key, bounds=None):
    """Read or save inclusive source indices without storing an external path."""
    with closing(project.connect(timeout=0.2)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS video_ranges (
            source TEXT PRIMARY KEY, trim_start INTEGER NOT NULL, trim_end INTEGER NOT NULL)""")
        if bounds is not None:
            db.execute("INSERT OR REPLACE INTO video_ranges VALUES (?, ?, ?)", (key, *bounds))
        return db.execute("SELECT trim_start, trim_end FROM video_ranges WHERE source=?", (key,)).fetchone()


def estimate_frames(rate, step, start, end):
    interval = max(1, Fraction(str(rate)) * Fraction(str(step)))
    return 1 + (end - start) // interval


def extract(project, video, step=None, fps=None, progress_cb=None, *, start=0, end=None,
            checkpoint=lambda: None, sampled=lambda: None, position=None):
    if start < 0 or (end is not None and end < start):
        raise ValueError("Expected 0 <= start frame <= end frame")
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
        count = 0
        index = start
        if start and (not capture.set(cv2.CAP_PROP_POS_FRAMES, start)
                      or capture.get(cv2.CAP_PROP_POS_FRAMES) != start):
            raise ValueError(f"Cannot seek to frame {start}")
        while end is None or index <= end:
            checkpoint()
            ok, frame = capture.read()
            if not ok:
                if end is not None:
                    raise ValueError(f"Video ended or failed to decode at frame {index}")
                break
            if position:
                position(index - start + 1)
            # First frame at or after each target time, without cumulative rounding.
            if (index - start) * interval.denominator >= count * interval.numerator:
                ok, data = cv2.imencode(".jpg", frame)
                if not ok:
                    raise ValueError(f"Cannot encode frame {index}")
                yield f"{video.stem}_{index:06d}.jpg", data, frame.shape[:2], index
                count += 1
            index += 1

    try:
        return _store(project, frames(), progress_cb, checkpoint, sampled, _file_digest(video, checkpoint).hex())
    finally:
        capture.release()
