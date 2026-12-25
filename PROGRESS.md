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

## Desktop redesign

Verified origin Jam-Mr/VisionApp and the initial Codex co-author credit at 29286ed. Added the project launcher, shared graphite theme, thumbnail selection marks and shorter editor guidance. Checked Windows renders of the launcher and all three pages with synthetic images. All 32 tests passed with temporary Python 3.11.9 and PySide6 Essentials 6.11.1. Ubuntu and interactive high-DPI use remain unverified.

## Control refinement

Added larger side-by-side spin buttons, dropdown arrows and explicit checked and unchecked indicators. Verified the Windows export preview and all 33 tests, including clicks on arrow edges and checkbox labels.

## Startup

The desktop app remembers the last successfully opened or created folder using per-user Qt settings. Explicit paths take priority. Missing or invalid saved projects return to the launcher. All 34 tests passed, including session restoration with isolated settings.

## Planned Collection update

Add FFmpeg video editing. Trimming and range selection are proposals. Scope and scheduling are open.

## Phase 6 | Training GUI implemented

Added dataset discovery, model and device selection, parameter controls, live log, loss and mAP50-95 charts, Stop and run folder access. The local Windows launcher uses portable Python 3.11.9 with PyTorch 2.7.1+cu118, torchvision 0.22.1+cu118 and Ultralytics 8.3.205. Dependency check clean. All 37 tests passed.

Verified fresh label caching and two YOLO12n epochs through the desktop on an RTX 3070 with 10 synthetic images, 96 px, batch 2 and zero workers. Both chart points and best.pt verified. Headless CLI inference processed one image with the saved model. Zero mAP on this synthetic check. A separate run stopped after epoch one. Real-world accuracy, multiple loader workers and Ubuntu remain unverified.

## Training log layout

Settings collapse during training. Expand log hides charts while keeping progress and Stop visible. Verified the Windows layout with long YOLO output and 37 passing tests.

## Phase 7 | Local detection and console scrolling

The training log keeps 10,000 lines and preserves scroll position during updates. Jump to latest resumes following. Verified mouse-wheel scrolling on Windows during simulated output.

Added Detection with checkpoint selection, local video, camera and RTSP inputs, thresholds, Start and Stop, expandable preview and per-frame statistics. All 40 tests passed. A real YOLO12n checkpoint processed 24 synthetic video frames with zero objects at default confidence. A separate run with confidence set to zero verified rendering and Stop at frame four. These checks do not measure accuracy. Camera and RTSP were tested with mocks only.

Detection now distinguishes video playback with zero predictions from failure to decode a source. Verified with a 24-frame test clip and all 41 tests. User video playback remains unverified.

## Video trimming

Collection and CLI support inclusive frame ranges with OpenCV. The preview remembers markers per project, estimates sampled frames and stops at Out. Verified with synthetic MP4 clips, including one-frame ranges, source preservation and rollback on early EOF.

## Tracks and workflow review

Added source-indexed video tracks, interpolation, outside markers and reversible edits. Export groups video frames by default. Desktop inference now runs in a spawned worker. All 60 tests passed. An untrained YOLO11 model processed one synthetic frame in the worker without loading torch in the parent. This checks isolation only.

## Appearance, localization and assisted annotation

Added persistent Graphite and Light themes, English and Kazakh controls, an annotation timeline, separate Boxes and Classes tabs and reviewable model suggestions. The CLI and desktop share the same prediction path. Pending review is stored in SQLite and excluded from training exports.

## Next

Phase 8 adds optional ROS2 publishing to Detection and the CLI. All 50 Windows tests passed including simulated publishers, pipe transport and error reporting. Verify real ROS2 topics with the observer and image viewer on Ubuntu. Verify camera, RTSP and real-data accuracy separately. FFmpeg editing remains on the Collection roadmap.
