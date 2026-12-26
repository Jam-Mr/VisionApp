"""Portable project storage, independent of the desktop interface."""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile

VERSION = 1
FOLDERS = ("images", "datasets", "runs")
SCHEMA = """
CREATE TABLE images (
    id INTEGER PRIMARY KEY,
    filename TEXT UNIQUE NOT NULL,
    width INTEGER NOT NULL CHECK(width > 0),
    height INTEGER NOT NULL CHECK(height > 0)
);
CREATE TABLE classes (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    color TEXT NOT NULL
);
CREATE TABLE annotations (
    id INTEGER PRIMARY KEY,
    image_id INTEGER NOT NULL REFERENCES images(id) ON DELETE CASCADE,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
    x_min REAL NOT NULL CHECK(x_min >= 0),
    y_min REAL NOT NULL CHECK(y_min >= 0),
    x_max REAL NOT NULL CHECK(x_max > x_min),
    y_max REAL NOT NULL CHECK(y_max > y_min)
);
"""
COLUMNS = {
    "images": "id filename width height",
    "classes": "id name color",
    "annotations": "id image_id class_id x_min y_min x_max y_max",
}


class ProjectError(ValueError):
    """Project format or structure is invalid."""


def image_path(folder, filename):
    """Only project-owned files may appear in the gallery or an export."""
    if (not isinstance(filename, str) or filename in ("", ".", "..")
            or PureWindowsPath(filename).name != filename or ":" in filename):
        raise ProjectError(f"Invalid image path: {filename}")
    path = folder / filename
    if path.is_symlink():
        raise ProjectError(f"Invalid image path: {filename}")
    return path


@dataclass
class Project:
    root: Path
    name: str
    settings: dict = field(default_factory=dict)

    @property
    def database(self):
        return self.root / "annotations.db"

    @property
    def metadata(self):
        return self.root / "project.json"

    @property
    def image_dir(self):
        folder = self.root / "images"
        if folder.is_symlink() or folder.resolve() != folder:
            raise ProjectError("Unsafe images directory")
        return folder

    def connect(self, *, timeout=5.0):
        """Never silently recreate a missing database during an edit."""
        db = sqlite3.connect(self.database.as_uri() + "?mode=rw", uri=True, timeout=timeout)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @classmethod
    def create(cls, path):
        root = Path(path).resolve()
        root.mkdir(parents=True, exist_ok=False)
        project = cls(root, root.name)
        for folder in FOLDERS:
            (root / folder).mkdir()
        with closing(sqlite3.connect(project.database)) as db:
            db.executescript(SCHEMA)
            db.execute(f"PRAGMA user_version = {VERSION}")
        project.save()
        return project

    @classmethod
    def open(cls, path):
        root = Path(path).resolve()
        try:
            data = json.loads((root / "project.json").read_text(encoding="utf-8"))
        except ValueError as exc:
            raise ProjectError("Invalid project.json") from exc
        if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != VERSION:
            raise ProjectError("Unsupported or missing project version")
        project = cls(root, data.get("name"), data.get("settings"))
        project.validate()
        return project

    def validate(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ProjectError("Missing project name")
        if not isinstance(self.settings, dict):
            raise ProjectError("Settings must be a JSON object")
        for folder in FOLDERS:
            if not (self.root / folder).is_dir():
                raise ProjectError(f"Missing directory: {folder}")
        if not self.database.is_file():
            raise ProjectError("Missing annotations.db")
        uri = self.database.as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            if db.execute("PRAGMA user_version").fetchone()[0] != VERSION:
                raise ProjectError("Unsupported database version")
            for table, columns in COLUMNS.items():
                actual = [row[1] for row in db.execute(f"PRAGMA table_info({table})")]
                if actual != columns.split():
                    raise ProjectError(f"Invalid database table: {table}")
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ProjectError("Database integrity check failed")
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise ProjectError("Broken annotation reference")

    def save(self):
        self.validate()
        data = {"version": VERSION, "name": self.name, "settings": self.settings}
        content = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
        with NamedTemporaryFile(dir=self.root, delete=False) as tmp:
            temporary = Path(tmp.name)
        try:
            temporary.write_text(content + "\n", encoding="utf-8")
            temporary.replace(self.metadata)
        finally:
            temporary.unlink(missing_ok=True)
