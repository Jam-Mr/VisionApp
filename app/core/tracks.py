"""Persist video membership and interpolate boxes between explicit keyframes."""
from dataclasses import dataclass


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS video_frames(
        image INTEGER PRIMARY KEY REFERENCES images ON DELETE CASCADE,
        source TEXT NOT NULL, frame_index INTEGER NOT NULL, UNIQUE(source, frame_index))""")
    db.execute("""CREATE TABLE IF NOT EXISTS tracks(
        id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL,
        class_id INTEGER NOT NULL REFERENCES classes ON DELETE CASCADE)""")
    db.execute("""CREATE TABLE IF NOT EXISTS track_points(
        track INTEGER REFERENCES tracks ON DELETE CASCADE,
        image INTEGER REFERENCES images ON DELETE CASCADE,
        box INTEGER UNIQUE REFERENCES annotations ON DELETE CASCADE,
        origin TEXT NOT NULL CHECK(origin IN ('keyframe','interp','outside')),
        PRIMARY KEY(track,image))""")
    db.execute("CREATE INDEX IF NOT EXISTS annotations_image ON annotations(image_id)")
    db.execute("CREATE INDEX IF NOT EXISTS annotations_class ON annotations(class_id)")
    db.execute("CREATE INDEX IF NOT EXISTS track_points_image ON track_points(image)")


def rebuild(db, track):
    """Replace generated boxes only. An outside marker breaks the segment."""
    source, cls = db.execute("SELECT source,class_id FROM tracks WHERE id=?", (track,)).fetchone()
    db.execute("""DELETE FROM annotations WHERE id IN
               (SELECT box FROM track_points WHERE track=? AND origin='interp')""", (track,))
    keys = db.execute("""SELECT f.frame_index,p.origin,a.x_min,a.y_min,a.x_max,a.y_max
        FROM track_points p JOIN video_frames f ON f.image=p.image
        LEFT JOIN annotations a ON a.id=p.box WHERE p.track=? ORDER BY f.frame_index""",
        (track,)).fetchall()
    if not any(row[1] == "keyframe" for row in keys):
        db.execute("DELETE FROM tracks WHERE id=?", (track,))
        return
    for left, right in zip(keys, keys[1:]):
        if left[1] == "outside":
            continue
        frames = db.execute("""SELECT image,frame_index FROM video_frames
            WHERE source=? AND frame_index>? AND frame_index<?""", (source, left[0], right[0]))
        for image, index in frames:
            ratio = (index - left[0]) / (right[0] - left[0])
            coords = left[2:] if right[1] == "outside" else [
                a + (b - a) * ratio for a, b in zip(left[2:], right[2:])]
            box = db.execute("INSERT INTO annotations VALUES(NULL,?,?,?,?,?,?)",
                             (image, cls, *coords)).lastrowid
            db.execute("INSERT INTO track_points VALUES(?,?,?,'interp')", (track, image, box))


def context(store, image):
    with store.connection() as db:
        frame = db.execute("SELECT source,frame_index FROM video_frames WHERE image=?", (image,)).fetchone()
        if not frame:
            return None, []
        rows = db.execute("""SELECT t.id,t.class_id,p.box,p.origin FROM tracks t
            LEFT JOIN track_points p ON p.track=t.id AND p.image=?
            WHERE t.source=? ORDER BY t.id""", (image, frame[0])).fetchall()
        return frame[1], rows


def snapshot(db, track, extra):
    return db.execute("""SELECT a.id,a.image_id,a.class_id,a.x_min,a.y_min,a.x_max,a.y_max,
        p.track,p.origin,p.image,m.origin,m.score FROM annotations a
        LEFT JOIN track_points p ON a.id=p.box LEFT JOIN accepted_predictions m ON m.box=a.id
        WHERE p.track=? OR a.id=? UNION ALL
        SELECT NULL,NULL,NULL,NULL,NULL,NULL,NULL,track,origin,image,NULL,NULL FROM track_points
        WHERE track=? AND box IS NULL ORDER BY 10,1""", (track, extra, track)).fetchall()


@dataclass
class TrackCommand:
    """Undo one multi-frame operation without overwriting unrelated annotations."""
    track: int | None
    old: tuple | None
    new: tuple | None
    action: str = "link"
    before: list | None = None
    after: list | None = None

    def apply(self, store, image, undo=False):
        with store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            frame = db.execute("SELECT source FROM video_frames WHERE image=?", (image,)).fetchone()
            if not frame:
                raise ValueError("Select an extracted video frame.")
            extra = self.old[0] if self.old else None
            current = snapshot(db, self.track, extra)
            if self.before is not None:
                expected, target = (self.after, self.before) if undo else (self.before, self.after)
                if current != expected:
                    raise ValueError("Track changed elsewhere. Reopen the project.")
                db.execute("DELETE FROM track_points WHERE track=?", (self.track,))
                db.executemany("DELETE FROM annotations WHERE id=?", [(r[0],) for r in current if r[0]])
                db.execute("DELETE FROM tracks WHERE id=?", (self.track,))
                if any(r[7] for r in target):
                    cls = next(r[2] for r in target if r[7] and r[0])
                    db.execute("INSERT INTO tracks VALUES(?,?,?)", (self.track, frame[0], cls))
                for row in target:
                    if row[0]:
                        db.execute("INSERT INTO annotations VALUES(?,?,?,?,?,?,?)", row[:7])
                        if row[10] is not None:
                            db.execute("INSERT INTO accepted_predictions(box,origin,score) VALUES(?,?,?)",
                                       (row[0], row[10], row[11]))
                    if row[7]:
                        db.execute("INSERT INTO track_points VALUES(?,?,?,?)",
                                   (self.track, row[9], row[0], row[8]))
                return
            if self.old and not any(r[1] == image and (r[0], *r[2:7]) == self.old for r in current):
                raise ValueError("The selected box changed.")
            if extra and any(r[0] == extra and r[7] not in (None, self.track) for r in current):
                raise ValueError("This box already belongs to another track.")
            if self.track is None:
                if not self.old or self.action != "link":
                    raise ValueError("Select a box to start a track.")
                self.track = db.execute("INSERT INTO tracks(source,class_id) VALUES(?,?)",
                                        (frame[0], self.old[1])).lastrowid
            track = db.execute("SELECT source,class_id FROM tracks WHERE id=?", (self.track,)).fetchone()
            if not track or track[0] != frame[0] or (self.old and self.old[1] != track[1]):
                raise ValueError("Choose a track from the same video and class.")
            point = db.execute("SELECT box,origin FROM track_points WHERE track=? AND image=?",
                               (self.track, image)).fetchone()
            if self.action == "clear_outside":
                if not point or point[1] != "outside":
                    raise ValueError("This frame has no outside marker.")
                db.execute("DELETE FROM track_points WHERE track=? AND image=?", (self.track, image))
            elif self.action == "outside":
                if point and point[1] == "keyframe":
                    raise ValueError("Remove the keyframe before marking this frame outside.")
                if point and point[0]:
                    db.execute("DELETE FROM annotations WHERE id=?", (point[0],))
                db.execute("INSERT OR REPLACE INTO track_points VALUES(?,?,NULL,'outside')",
                           (self.track, image))
            elif self.action == "edit":
                if not point or point[0] != extra:
                    raise ValueError("Track membership changed.")
                if self.new is None:
                    db.execute("DELETE FROM annotations WHERE id=?", (extra,))
                else:
                    _, cls, x, y, r, b = self.new
                    w, h = db.execute("SELECT width,height FROM images WHERE id=?", (image,)).fetchone()
                    if cls != track[1] or not (0 <= x < r <= w and 0 <= y < b <= h):
                        raise ValueError("Invalid tracked box.")
                    db.execute("UPDATE annotations SET x_min=?,y_min=?,x_max=?,y_max=? WHERE id=?",
                               (x, y, r, b, extra))
                    db.execute("UPDATE track_points SET origin='keyframe' WHERE box=?", (extra,))
            elif self.action == "link" and extra:
                if point and point[0] != extra and point[1] == "keyframe":
                    raise ValueError("This frame already has a keyframe.")
                if point and point[0] and point[0] != extra:
                    db.execute("DELETE FROM annotations WHERE id=?", (point[0],))
                db.execute("DELETE FROM track_points WHERE track=? AND image=?", (self.track, image))
                db.execute("INSERT INTO track_points VALUES(?,?,?,'keyframe')", (self.track, image, extra))
            else:
                raise ValueError("Select a box to link.")
            rebuild(db, self.track)
            self.after = snapshot(db, self.track, extra)
            self.before = current
