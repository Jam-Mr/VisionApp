"""Project gallery queries and reversible file staging during deletion."""
from tempfile import mkdtemp
from pathlib import Path
from app.core.tracks import rebuild


def gallery(store):
    images, missing = store.images()
    with store.connection() as db:
        annotated = {row[0] for row in db.execute("SELECT DISTINCT image_id FROM annotations")}
    return images, missing, annotated


def delete_images(store, ids):
    """Remove selected project copies and cascade their annotation rows."""
    folder = store.project.root / "images"
    if folder.is_symlink() or folder.resolve().parent != store.project.root:
        raise ValueError("Unsafe images directory")
    moved = []
    temp = Path(mkdtemp(prefix=".deleting-", dir=store.project.root))
    try:
        with store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            affected = set()
            for key in set(ids):
                affected.update(t for t, in db.execute("SELECT track FROM track_points WHERE image=?", (key,)))
                row = db.execute("SELECT filename FROM images WHERE id=?", (key,)).fetchone()
                if not row or Path(row[0]).name != row[0]:
                    raise ValueError("Image record changed or invalid")
                source = folder / row[0]
                if source.is_symlink() or not source.is_file():
                    raise ValueError("Invalid or missing project image")
                staged = temp / str(key)
                source.rename(staged)
                moved.append((staged, source))
                db.execute("DELETE FROM images WHERE id=?", (key,))
            for track in affected:
                rebuild(db, track)
    except BaseException:
        for staged, source in moved:
            staged.rename(source)
        temp.rmdir()
        raise
    for staged, _ in moved:
        staged.unlink()
    temp.rmdir()
