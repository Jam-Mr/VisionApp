# Project format v1

The CLI calls app.core.project.Project. The core depends only on the standard library.

- project.json holds version, display name and settings. Save writes UTF-8 to a sibling temporary file and replaces the original.
- annotations.db uses SQLite user_version 1. Images store filenames relative to images/ and pixel dimensions. Classes have unique names and colors stored as text. Annotations reference both IDs and store absolute pixel corners with positive area. Enable PRAGMA foreign_keys = ON on every writing connection.
- images/ holds source images, datasets/ holds exports and runs/ holds training outputs. Resolve paths from the current project directory.

Opening checks metadata, directories, database version, column names, SQLite quick_check and foreign key references. It does not inspect image contents. Creation refuses existing directories. Interrupted creation may leave a partial directory.
