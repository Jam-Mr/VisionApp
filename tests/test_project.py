import io
import sqlite3
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from app.cli import main
from app.core.project import Project, ProjectError


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "Sample project"
        self.project = Project.create(self.path)

    def test_schema(self):
        with closing(sqlite3.connect(self.project.database)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("INSERT INTO images VALUES (1, 'a.jpg', 20, 20)")
            db.execute("INSERT INTO classes VALUES (1, 'car', '#ffffff')")
            db.execute("INSERT INTO annotations VALUES (1, 1, 1, 0, 0, 10, 10)")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM classes")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE annotations SET x_max = 0")

    def test_settings_survive_move(self):
        self.project.settings["step"] = 5
        self.project.save()
        moved = self.path.rename(self.path.with_name("Moved #1"))
        reopened = Project.open(moved)
        self.assertEqual(reopened.settings, {"step": 5})
        self.assertEqual(reopened.name, "Sample project")
        self.assertEqual(reopened.database.parent, moved.resolve())

    def test_duplicate_rejected(self):
        with self.assertRaises(FileExistsError):
            Project.create(self.path)
        self.assertEqual(Project.open(self.path), self.project)

    def test_failed_save_preserves_metadata(self):
        self.project.settings["bad"] = float("nan")
        with self.assertRaises(ValueError):
            self.project.save()
        self.assertEqual(Project.open(self.path).settings, {})

    def test_bad_metadata(self):
        for content in ("{", "[]", '{"version":2}', '{"version":1,"name":"x"}'):
            with self.subTest(content=content), self.assertRaises(ProjectError):
                self.project.metadata.write_text(content)
                Project.open(self.path)

    def test_missing_directory(self):
        (self.path / "images").rmdir()
        with self.assertRaises(ProjectError):
            Project.open(self.path)

    def test_missing_database_is_not_recreated(self):
        self.project.database.unlink()
        with self.assertRaises(ProjectError):
            Project.open(self.path)
        self.assertFalse(self.project.database.exists())
        with self.assertRaises(sqlite3.OperationalError):
            self.project.connect()
        self.assertFalse(self.project.database.exists())

    def test_broken_database(self):
        self.project.database.write_bytes(b"corrupt database contents")
        with self.assertRaises(sqlite3.DatabaseError):
            Project.open(self.path)

    def test_missing_table(self):
        with closing(sqlite3.connect(self.project.database)) as db:
            db.execute("DROP TABLE annotations")
        with self.assertRaises(ProjectError):
            Project.open(self.path)

    def test_cli(self):
        path = str(self.path.parent / "Example")
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            for action in ("create", "info", "validate"):
                self.assertEqual(main(["project", action, path]), 0)
            self.assertEqual(main(["project", "create", path]), 1)
        self.assertIn("Name: Example", output.getvalue())
        self.assertIn("Project error", errors.getvalue())
