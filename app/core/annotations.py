"""Manual annotations in original image pixels."""
import sqlite3
from contextlib import closing

PALETTE = (
    "#52d6bb", "#ffab47", "#87a7ff", "#ff708d", "#cf91ff", "#d2eb62",
    "#24c8ff", "#ff6242", "#58e66c", "#f458cf", "#ffdf36", "#aa85ff",
    "#00b59d", "#ffbcac", "#408cff", "#fca9df", "#98d743", "#f4f6ff",
    "#ffa000", "#9aeaff", "#ff405f", "#a3ffc0", "#df64ff", "#b4bdcf",
)


def next_color(db):
    used = {color.lower() for (color,) in db.execute("SELECT color FROM classes")}
    for color in PALETTE:
        if color not in used:
            return color
    # An odd stride visits every 24-bit RGB value once before repeating.
    for i in range(1, 2**24 + 1):
        value = (i * 0x9E3779) & 0xFFFFFF
        if max(value >> 16, (value >> 8) & 255, value & 255) < 180:
            continue
        color = f"#{value:06x}"
        if color not in used:
            return color
    raise ValueError("No unused bright class colors remain.")


def annotate(project, filename, label, box):
    label = label.strip()
    with closing(sqlite3.connect(project.database)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        row = db.execute("SELECT id,width,height FROM images WHERE filename=?", (filename,)).fetchone()
        if not row:
            raise ValueError(f"Unknown image: {filename}")
        image_id, width, height = row
        left, top, right, bottom = box
        if not label or not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError(f"Supply a class and a valid box within {width} x {height}")
        db.execute("INSERT OR IGNORE INTO classes(name,color) VALUES(?,?)", (label, next_color(db)))
        class_id = db.execute("SELECT id FROM classes WHERE name=?", (label,)).fetchone()[0]
        return db.execute(
            "INSERT INTO annotations(image_id,class_id,x_min,y_min,x_max,y_max) VALUES(?,?,?,?,?,?)",
            (image_id, class_id, *box)
        ).lastrowid
