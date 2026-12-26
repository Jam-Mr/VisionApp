"""Generate reviewable proposals in an isolated process, one transaction per image."""
import math
from pathlib import Path

from app.core import class_prompts

from app.core.annotations import next_color
from app.core.detector import _model
from app.core.project import image_path


def ensure_review_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS suggestions(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        image INTEGER NOT NULL REFERENCES images ON DELETE CASCADE,
        label TEXT NOT NULL, score REAL NOT NULL CHECK(score BETWEEN 0 AND 1),
        x1 REAL NOT NULL, y1 REAL NOT NULL, x2 REAL NOT NULL, y2 REAL NOT NULL,
        UNIQUE(image,label,x1,y1,x2,y2))""")
    db.execute("""CREATE TABLE IF NOT EXISTS class_prompts(
        class_id INTEGER PRIMARY KEY REFERENCES classes(id) ON DELETE CASCADE, prompt TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS prompted_suggestions(
        suggestion INTEGER PRIMARY KEY REFERENCES suggestions(id) ON DELETE CASCADE,
        class_id INTEGER REFERENCES classes(id) ON DELETE SET NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS accepted_predictions(
        box INTEGER PRIMARY KEY REFERENCES annotations ON DELETE CASCADE,
        origin TEXT NOT NULL DEFAULT 'auto', score REAL NOT NULL)""")


def proposals(store, image):
    with store.connection() as db:
        return db.execute("SELECT id,label,score,x1,y1,x2,y2 FROM suggestions WHERE image=? ORDER BY id",
                          (image,)).fetchall()


def pending_images(store):
    with store.connection() as db:
        return dict(db.execute("SELECT image,count(*) FROM suggestions GROUP BY image"))


def review(store, image, accept, suggestion=None, coords=None):
    """Apply a single decision or a whole frame atomically."""
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("""SELECT s.id,s.label,s.score,i.width,i.height,s.x1,s.y1,s.x2,s.y2
            FROM suggestions s JOIN images i ON i.id=s.image
            WHERE s.image=? AND (? IS NULL OR s.id=?) ORDER BY s.id""",
            (image, suggestion, suggestion)).fetchall()
        if not rows or (coords is not None and suggestion is None):
            raise ValueError("Review selection changed. Reload the frame.")
        for key, label, score, width, height, *original in rows:
            if accept:
                x, y, r, b = coords if coords is not None else original
                if not (0 <= x < r <= width and 0 <= y < b <= height):
                    raise ValueError("Invalid box bounds")
                mapped = db.execute("SELECT class_id FROM prompted_suggestions WHERE suggestion=?",
                                    (key,)).fetchone()
                if mapped:
                    cls = mapped[0]
                    if not db.execute("SELECT 1 FROM classes WHERE id=? AND name=?", (cls, label)).fetchone():
                        raise ValueError("Class changed. Reject this suggestion and search again.")
                else:
                    db.execute("INSERT OR IGNORE INTO classes(name,color) VALUES(?,?)",
                               (label, next_color(db)))
                    cls = db.execute("SELECT id FROM classes WHERE name=?", (label,)).fetchone()[0]
                values = (image, cls, x, y, r, b)
                if not db.execute("""SELECT 1 FROM annotations WHERE image_id=? AND class_id=?
                        AND x_min=? AND y_min=? AND x_max=? AND y_max=?""", values).fetchone():
                    box = db.execute("INSERT INTO annotations VALUES(NULL,?,?,?,?,?,?)", values).lastrowid
                    db.execute("INSERT INTO accepted_predictions(box,score) VALUES(?,?)", (box, score))
            db.execute("DELETE FROM suggestions WHERE id=?", (key,))
        return len(rows)


def eligible_images(store, image_id=None):
    """Share the same eligibility rules between the dialog and inference worker."""
    with store.connection() as db:
        return db.execute("""SELECT id,filename,width,height FROM images
            WHERE (? IS NULL OR id=?)
            AND id NOT IN (SELECT image_id FROM annotations)
            AND id NOT IN (SELECT image FROM suggestions)
            AND id NOT IN (SELECT image FROM track_points) ORDER BY id""", (image_id, image_id)).fetchall()


def generate(project, weights, confidence=0.5, progress=None, cancelled=lambda: False, *,
             iou=0.7, image_id=None, project_classes=False, prompts=()):
    """Skip images that already contain manual boxes, tracks or pending suggestions."""
    import cv2
    import numpy as np
    from app.core.editor import Editor

    if not 0 <= confidence <= 1:
        raise ValueError("Confidence must be between zero and one")
    if not 0 <= iou <= 1:
        raise ValueError("IoU must be between zero and one")
    store = Editor(project)
    if project_classes:
        if weights is not None:
            raise ValueError("Project class search uses its own checkpoint.")
        mapping = class_prompts.resolve_prompts(store, prompts)
    elif prompts or not weights or Path(weights).name.lower() == class_prompts.CHECKPOINT.name:
        raise ValueError("Use --project-classes for text prompts or --weights for a trained model.")
    images = eligible_images(store, image_id)
    if not images:
        return 0, 0
    model = (class_prompts.prompted_model(project, mapping) if project_classes
             else _model(project, weights, confidence, iou))
    folder = project.image_dir
    added = 0
    for number, (image, filename, width, height) in enumerate(images, 1):
        if cancelled():
            break
        path = image_path(folder, filename)
        data = np.fromfile(path, dtype=np.uint8)
        frame = cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
        if frame is None or frame.shape[:2] != (height, width):
            raise ValueError(f"Unreadable or changed image: {filename}")
        result = model.predict(frame, conf=confidence, iou=iou, verbose=False)[0]
        boxes = result.boxes
        if cancelled():
            break
        with store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            eligible = db.execute("""SELECT 1 FROM images WHERE id=? AND filename=?
                AND NOT EXISTS(SELECT 1 FROM annotations WHERE image_id=?)
                AND NOT EXISTS(SELECT 1 FROM suggestions WHERE image=?)
                AND NOT EXISTS(SELECT 1 FROM track_points WHERE image=?)""",
                (image, filename, image, image, image)).fetchone()
            if eligible:
                if project_classes:
                    class_prompts.check_classes(db, mapping)
                for cls, score, xy in zip(boxes.cls.tolist(), boxes.conf.tolist(), boxes.xyxy.tolist()):
                    if project_classes:
                        if not 0 <= cls < len(mapping) or cls != int(cls):
                            continue
                        class_id, name, _ = mapping[int(cls)]
                    else:
                        name = str(result.names[int(cls)]).strip()
                    if not name or not confidence <= score <= 1 or not all(map(math.isfinite, xy)):
                        continue
                    x, y, r, b = max(0, xy[0]), max(0, xy[1]), min(width, xy[2]), min(height, xy[3])
                    if r - x >= 1 and b - y >= 1:
                        inserted = db.execute("""INSERT OR IGNORE INTO suggestions
                            (image,label,score,x1,y1,x2,y2) VALUES(?,?,?,?,?,?,?)""",
                            (image, name, score, x, y, r, b))
                        added += inserted.rowcount
                        if project_classes and inserted.rowcount:
                            db.execute("INSERT INTO prompted_suggestions VALUES(?,?)",
                                       (inserted.lastrowid, class_id))
        if progress:
            progress(number, len(images), added)
    return len(images), added
