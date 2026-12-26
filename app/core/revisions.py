"""Track which project edits are newer than a published dataset."""

import json
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from app.core.auto_annotate import ensure_review_tables
from app.core.tracks import ensure_tables


MANIFEST = "vision-studio.json"


def ensure_revisions(project):
    """Start tracking on first export, including edits from older app versions."""
    with closing(project.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        ensure_tables(db)
        ensure_review_tables(db)
        db.execute("""CREATE TABLE IF NOT EXISTS dataset_revision(
            id INTEGER PRIMARY KEY CHECK(id=1), project_id TEXT NOT NULL, revision INTEGER NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO dataset_revision VALUES(1,?,0)", (uuid4().hex,))
        for table in ("images", "annotations", "classes", "suggestions", "video_frames"):
            for event in ("INSERT", "DELETE", "UPDATE"):
                # The class editor saves both fields even for a color-only edit.
                condition = "WHEN OLD.name IS NOT NEW.name" if (table, event) == ("classes", "UPDATE") else ""
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS revision_{table}_{event}
                    AFTER {event} ON {table} {condition} BEGIN
                    UPDATE dataset_revision SET revision=revision+1 WHERE id=1;
                    END""")


def revision(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dataset_revision'").fetchone():
        return db.execute("SELECT project_id,revision FROM dataset_revision WHERE id=1").fetchone()


def is_stale(project, config):
    """External YAML files and legacy exports have no comparable revision."""
    path = Path(config)
    if path.name != "data.yaml":
        return False
    try:
        info = json.loads(path.with_name(MANIFEST).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    if not isinstance(info, dict):
        return False
    with closing(project.connect()) as db:
        current = revision(db)
    return bool(current and current[0] == info.get("project_id") and current[1] != info.get("revision"))
