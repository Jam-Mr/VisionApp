# Progress

## 2026-12-23 | Phase 1 complete

- User approved implementation of the original plan and declined extra features. Git initialized locally. No remote configured.
- Implemented project create/info/validate, JSON settings, SQLite schema, portable folders, tests and setup docs. See README.md.
- Windows Python 3.11.9 with system packages in .venv. RTX 4050 passed a CUDA calculation with torch 2.7.1+cu118. Ultralytics 8.3.205 available. Proxy blocked pip, so pytest 8.3.4 and missing dependencies came from a local Anaconda installation. All 10 tests passed under pytest and unittest.
- Fresh online installation, Ubuntu, training and ROS2 remain unverified. ROS2 was not detected.

## Phase 2 | Local CLI prototype implemented

- Added extract, import, annotate, export, train and detect. See README.md. All 18 pytest tests passed on Windows.
- Synthetic MP4 test extracted 4 of 31 frames at the former 10-frame interval. Added four boxes and exported YOLO. Sandbox denied the Windows pipe used by Ultralytics label caching. A test-only sequential loader populated caches. The unmodified CLI then trained YOLO12n for one epoch on CUDA and ran headless inference on 31 frames. Zero mAP on this tiny test. No loader patch shipped.
- No GUI or ROS2 yet. Local .smoke/ artifacts and MyProject/ are ignored by Git.

## Sampling update

--step now takes seconds. All 22 tests passed. Verified 15 frames at 1 s and 148 at 0.1 s on a 442-frame 30 FPS video using temporary projects.

## Duplicate handling

Photo import and video extraction skip exact copies. All 23 tests passed. Local test project has 30 duplicate pairs and 621 missing-file records. No existing records or files changed. Resolve before using this project for training.

## Phase 3 | Annotation editor

User skipped manual CLI checks. Desktop editor implemented with class management, autosaved boxes, undo/redo, navigation and zoom/pan. 24 tests passed including offscreen mouse and keyboard tests. Native preview opened 30 images and skipped 681 stale rows without changing the database. Earlier duplicate counts are historical.

Box creation now uses two clicks with a live preview. Dragging still moves or resizes existing boxes.

Canvas labels now appear on edge and corner hover only. All 24 tests passed including inside and outside hover checks.

Class removal and automatic class colors implemented. All 24 tests passed including reassignment, cancellation and deletion. Existing colors unchanged. Full-box hover replaces the edge margin. Smallest containing box takes priority. Resize controls unchanged.

Expanded the class palette to 24 presets. All 25 tests passed, including uniqueness across 64 classes with a custom color.

Classes retains YOLO IDs. Boxes now numbers instances per class and photo. Tested two same-class boxes and numbering reset on navigation. All 25 tests passed.

## Phase 4 | Collection GUI implemented

- Added project creation and opening, sidebar navigation, photo and folder import, drag and drop, video preview, interval estimates, cancellable extraction, thumbnail sizing, filters, confirmed deletion and direct annotation.
- All 27 tests passed on Windows. Tested cancellation and extraction with a real video in a temporary project. Cancellation left zero images, and a one-second run added 15. Opened the existing project read-only for preview. 30 available images were annotated, with 681 missing-file records skipped. Earlier counts are historical.
- Native drag and drop, file picker interactions and Ubuntu remain unverified.

## Phase 5 | Dataset export implemented

User confirmed collection works. Added Export page, per-class statistics, seeded train/validation/test splits, background validation, cancellation and CLI support for YOLO, COCO and Pascal VOC. All three GUI exports succeeded on project data in temporary folders. Project image counts vary as annotation continues. No existing dataset was overwritten. Automated tests check format contents, coordinates, shared splits, refresh, cancellation and error paths. External COCO/VOC importers and Ubuntu are untested.

## Next

Publication to Jam-Mr/VisionApp is pending. The workspace blocked Git index writes and GitHub connectivity. Credit Codex as a co-author on the initial commit. Verify the remote before reporting success.

Verify fresh label caching on unrestricted Windows, real data and the preview window. Camera and RTSP remain untested. Next phase is the Training GUI. Offer the most recent YOLO data.yaml and a manual file picker. Recheck the environment on a different machine.
