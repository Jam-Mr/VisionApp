# Project format v1

The editor adds two review tables to existing databases when needed. The suggestions table holds proposed labels, confidence and pixel corners separately from annotations. Negative IDs exist only in the canvas to distinguish suggestions from saved boxes. Accepting a proposal inserts an annotation and its score and origin into accepted_predictions in one transaction. Deleting the associated image or annotation removes dependent records. Exporters skip any image with unresolved proposals.

The CLI calls app.core.project.Project. Project metadata and database access use the standard library.

- project.json holds version, display name and settings. Save writes UTF-8 to a sibling temporary file and replaces the original.
- annotations.db uses SQLite user_version 1. Images store filenames relative to images/ and pixel dimensions. Classes have unique names and colors stored as text. Annotations reference both IDs and store absolute pixel corners with positive area. Enable PRAGMA foreign_keys = ON on every writing connection.
- images/ holds source images, datasets/ holds exports and runs/ holds training outputs. Resolve paths from the current project directory.

Opening checks metadata, directories, database version, column names, SQLite quick_check and foreign key references. It does not inspect image contents. Creation refuses existing directories. Interrupted creation may leave a partial directory.
- Video extraction adds video_frames keyed by image ID with a SHA-256 source digest and zero-based frame index. tracks stores the common source and class. track_points links one image per track to a keyframe or interpolated annotation. Outside markers have no annotation. These additive tables preserve the original version 1 columns. Re-extract older sources to establish frame identity.
