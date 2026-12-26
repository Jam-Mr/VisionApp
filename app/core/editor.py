"""Database operations for the annotation editor."""
from contextlib import contextmanager, closing
from app.core.annotations import next_color
from app.core.tracks import ensure_tables
from app.core.auto_annotate import ensure_review_tables
from app.core.project import image_path


class Editor:
    def __init__(self, project):
        self.project = project
        with self.connection() as db:
            ensure_tables(db)
            ensure_review_tables(db)
            # Only new automatic classes opt in. Never infer intent from a stored color.
            db.execute("""CREATE TABLE IF NOT EXISTS pending_class_colors(
                class_id INTEGER PRIMARY KEY REFERENCES classes(id) ON DELETE CASCADE)""")

    @contextmanager
    def connection(self):
        with closing(self.project.connect()) as db, db:
            yield db

    def images(self):
        with self.connection() as db:
            rows = db.execute("SELECT id,filename,width,height FROM images ORDER BY filename").fetchall()
        folder = self.project.image_dir
        present = [r for r in rows if image_path(folder, r[1]).is_file()]
        return present, len(rows) - len(present)

    def classes(self):
        with self.connection() as db:
            return db.execute("SELECT id,name,color FROM classes ORDER BY id").fetchall()

    def pending_colors(self):
        with self.connection() as db:
            return {row[0] for row in db.execute("SELECT class_id FROM pending_class_colors")}

    def set_class(self, key, name, color):
        if not name.strip():
            raise ValueError("Enter a class name.")
        with self.connection() as db:
            if key is None:
                key = db.execute("INSERT INTO classes(name,color) VALUES(?,?)",
                                 (name.strip(), color or next_color(db))).lastrowid
                if color is None:
                    db.execute("INSERT INTO pending_class_colors VALUES(?)", (key,))
                return key
            if color is not None:
                db.execute("DELETE FROM pending_class_colors WHERE class_id=?", (key,))
            if not db.execute("UPDATE classes SET name=?,color=COALESCE(?,color) WHERE id=?",
                              (name.strip(), color, key)).rowcount:
                raise ValueError("Class changed elsewhere. Reopen the project.")
            return key

    def class_count(self, key):
        with self.connection() as db:
            return db.execute("SELECT count(*) FROM annotations WHERE class_id=?", (key,)).fetchone()[0]

    def remove_class(self, key, replacement=None, *, delete_count=0):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if replacement is not None:
                if replacement == key:
                    raise ValueError("Choose a different class.")
                db.execute("UPDATE annotations SET class_id=? WHERE class_id=?", (replacement, key))
                db.execute("UPDATE tracks SET class_id=? WHERE class_id=?", (replacement, key))
            elif delete_count:
                deleted = db.execute("DELETE FROM annotations WHERE class_id=?", (key,))
                if deleted.rowcount != delete_count:
                    raise ValueError("Box count changed. Review the class again.")
            db.execute("DELETE FROM classes WHERE id=?", (key,))

    def boxes(self, image):
        with self.connection() as db:
            return db.execute("SELECT id,class_id,x_min,y_min,x_max,y_max FROM annotations "
                              "WHERE image_id=? ORDER BY id", (image,)).fetchall()

    def change(self, image, before, after):
        """Apply one reversible edit. Refuse stale edits from another session."""
        return self.change_with_origin(image, before, after)[0]

    def change_with_origin(self, image, before, after, prediction=None, *, first_color=None):
        """Keep the model confidence when undo restores a deleted prediction."""
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if before:
                if db.execute("SELECT 1 FROM track_points WHERE box=?", (before[0],)).fetchone():
                    raise ValueError("Use a track edit for this box.")
                row = db.execute("SELECT id,class_id,x_min,y_min,x_max,y_max FROM annotations "
                                 "WHERE image_id=? AND id=?", (image, before[0])).fetchone()
                if row != before:
                    raise ValueError("Box changed elsewhere. Reopen the project.")
            if after is None:
                prediction = db.execute("SELECT origin,score FROM accepted_predictions WHERE box=?",
                                        (before[0],)).fetchone()
                db.execute("DELETE FROM annotations WHERE id=?", (before[0],))
                return None, prediction
            key, cls, x, y, r, b = after
            size = db.execute("SELECT width,height FROM images WHERE id=?", (image,)).fetchone()
            if size is None:
                raise ValueError("Image changed elsewhere. Reopen the project.")
            w, h = size
            if not (0 <= x < r <= w and 0 <= y < b <= h):
                raise ValueError("Invalid box bounds")
            if before:
                db.execute("UPDATE annotations SET class_id=?,x_min=?,y_min=?,x_max=?,y_max=? "
                           "WHERE id=?", (cls, x, y, r, b, before[0]))
                key = before[0]
            else:
                key = db.execute("INSERT INTO annotations VALUES(?,?,?,?,?,?,?)",
                                 (key, image, cls, x, y, r, b)).lastrowid
                if after[0] is None and not prediction:
                    # Claim the sample atomically with the first successful manual insert.
                    claimed = db.execute("DELETE FROM pending_class_colors WHERE class_id=?", (cls,))
                    if claimed.rowcount and first_color:
                        db.execute("UPDATE classes SET color=? WHERE id=?", (first_color, cls))
                if prediction:
                    db.execute("INSERT INTO accepted_predictions(box,origin,score) VALUES(?,?,?)",
                               (key, *prediction))
            return (key, cls, x, y, r, b), None
