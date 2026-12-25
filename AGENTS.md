# Project: All-in-one desktop app for the full computer vision model lifecycle

## Goal
Build a cross-platform desktop application (Python + PySide6) that covers the whole
object-detection workflow in ONE program, with no third-party tools (CVAT, separate
training scripts, separate inference scripts):

  import video/photos -> annotate -> train -> real-time detection (local or ROS2)

This is a university diploma project, so code quality, structure, tests and
documentation matter. Write ALL code, comments, docstrings, UI strings and docs in English.
The original assignment is in `docs/ASSIGNMENT.md` and is the source of truth for
requirements. Everything below refines it.

## Language / scope decisions
- Python only for now (3.10-3.12). No Rust yet. Keep module boundaries clean so hot
  spots or a detector runtime can be rewritten in Rust later (see "Detector backends").
- UI is English only, but ALL user-visible strings go through a `tr("...")` helper and
  ALL colors live in one palette module/QSS file. Dark theme and translations are
  postponed, this just keeps them cheap later.
- MVP scope: bounding boxes only (no polygons/segmentation).

## Problem being solved
Today every stage uses a separate tool: frames are extracted manually, annotation is done
in another program, training is a separate script, detection is another script. Constant
switching, format conversion and manual script tuning slow the work and cause errors.

## Application flow
1. On start, open the LAST project automatically. If there is none (or the folder is
   missing), show a start screen: Open / New / Recent.
2. User can switch between projects (File -> Recent, "Projects" button; check for running
   tasks first) and rename a project (title in project.json; folder rename optional).
3. Four tabs over the same project data: Import, Annotate, Train, Detect. Tabs are not
   strictly sequential: user can go back, add frames, re-annotate, retrain.
4. Left navigation shows state badges, e.g. `Import (312)`, `Annotate (140/312)`,
   `Train (2 models)`. Train is disabled until there are labeled images and classes.
   Detect needs a model (or "Browse .pt/.onnx").

## Project data
Folder on disk:
```
my_project/
├── project.json      # name, format_version, settings
├── project.db        # SQLite
├── images/           # single image set
├── datasets/         # exported dataset versions (one folder per export)
├── runs/             # training logs, results.csv, weights
├── models/           # registered models (.pt / .onnx)
└── logs/
```
- ALL paths stored in the DB are RELATIVE to the project folder (project can be renamed,
  moved to another disk/PC).
- SQLite tables: `videos` (path, fps, frame_count, trim_start, trim_end, extraction params),
  `images` (file, width, height, video_id, frame_index, sha1, status), `classes`
  (id, name, color, position), `tracks` (id, class_id, video_id), `boxes` (id, image_id,
  class_id, track_id, x, y, w, h, is_keyframe, outside, origin, score), `datasets`
  (name, format, path, split config, annotations_rev), `models` (name, path, base model,
  dataset_id, metrics JSON), `meta` (annotations_rev counter, etc.).
- Boxes are stored in PIXELS (x, y, w, h from top-left). Normalization/format conversion
  happens only in exporters.
- Image status: `new` / `labeled` / `empty` (checked, no objects: a valid YOLO background image).
- `annotations_rev` increases on every annotation change; a dataset whose rev is older than
  the current one is "stale".
- Every edit is written to SQLite immediately (this is the autosave).
- `format_version` + migrations so old projects open after updates.

## Tab 1: Import (video and frames)
Layout: left video queue, center preview player, right extraction settings, bottom gallery.
- Add videos one by one or in batch; each video has its own trim and settings.
- Preview player with frame-accurate seeking (custom OpenCV-based player; QMediaPlayer
  seeks imprecisely), arrow keys for single frame, In/Out markers on the timeline.
- Trim is NON-DESTRUCTIVE: store trim_start/trim_end in DB, extract only inside the range.
  No re-encoding, no ffmpeg dependency.
- Extraction modes: every N-th frame, N frames per second, exactly K frames evenly spread.
  Show the estimated frame count before running. Optional filters: blur (variance of
  Laplacian, live threshold preview) and near-duplicates (downscaled diff or pHash).
- Photos: "Add photos / folder" goes into the same gallery. Dedupe by sha1, apply EXIF
  rotation, skip unreadable files with a report.
- Optional: capture from camera (button or every N seconds).
- Gallery at the bottom: thumbnails with state marks (annotated / not annotated / empty),
  filters [All | Annotated | Not annotated | Empty | by video], counters "labeled X of Y",
  double-click opens the frame in Annotate, delete with confirmation (also removes boxes).
- File names: `<videoname>_<frame_index:06d>.jpg`, `photo_<sha8>.jpg` (no collisions).
- All work in background threads with progress and Cancel.

## Tab 2: Annotate (CVAT-style UX)
Follow the UX ideas of CVAT (principles only, do not copy its code or assets; verify its
hotkeys against CVAT docs and make them configurable). Layout:
- Left: tool palette (cursor, draw box, copy, zoom, hide).
- Center: canvas on QGraphicsView: wheel zoom, pan (middle mouse/space), crosshair while
  drawing, boxes with 8 handles, class label on box, configurable fill opacity.
- Right: tabs "Objects" (list of boxes on the current frame: class, id, hide, lock, delete;
  selection synced with canvas) and "Labels" (classes: add, rename, recolor, delete).
- Bottom: frame slider with colored marks for labeled / unlabeled / empty frames, prev/next.
- Class delete dialog: delete its boxes / reassign to another class / cancel. Class order is
  stable (it defines YOLO indices).
- Boxes are clamped to the image; tiny boxes are rejected.
- TRACKS with INTERPOLATION (key CVAT feature, big time saver for video frames): a box can be
  a single shape or part of a track. User draws keyframes (e.g. frame 1 and 20); boxes in
  between are linearly interpolated by the source `frame_index` (so it stays correct when
  extraction step > 1), marked `origin=interp`. Editing an interpolated box makes it a
  keyframe. Support "outside" (object left the frame) and re-appear.
- Shortcuts: copy boxes to next frame, mark frame as empty, A/D navigation, digits select
  class, Del, Ctrl+Z/Ctrl+Y (Command pattern), `F1` opens a hotkey cheat sheet.
- Auto-annotate: run a trained model on unlabeled frames; results get `origin=auto`
  (dashed outline) until the user accepts or edits them in bulk. This closes the loop
  train -> auto-annotate -> fix -> retrain.
- Export dialog: format (YOLO txt + data.yaml, COCO json; Pascal VOC later), which images
  (labeled, optionally + empty), train/val/test ratios, fixed seed, split mode:
  BY VIDEO (all frames of one video go to the same subset; default, avoids leakage and
  inflated metrics) or random.
- Dataset validation before export/training with warnings: class with too few examples,
  class missing in val, empty val, suspiciously small boxes, stale dataset.
- Each export is a versioned dataset (`datasets/<name>_<timestamp>/`) registered in the DB;
  models remember which dataset version they were trained on.
- Exporters: Strategy pattern, common `Exporter` interface
  `export(project, out_dir, split)`; adding a format = adding one class.
- Manual-effort counter (local only): count drawn boxes, clicks/keystrokes, active time.
  Used later as data for the diploma experiment (manual steps vs CVAT + scripts).

## Tab 3: Train
- Dataset: "auto" (rebuild a YOLO dataset from current annotations when stale, one button)
  or pick an existing exported version.
- Parameters: base model (yolo12n/s/m...; configurable, easy fallback to YOLO11 if the
  installed Ultralytics lacks yolo12 weights), epochs, device (only really detected
  CPU/GPU), workers, batch, imgsz, patience, "Advanced" section. Defaults adapt to device.
- Pre-flight checks: GPU availability, weights available (or pick a local .pt if offline),
  validation warnings from the dataset check.
- Training runs in a SEPARATE SUBPROCESS (`train_worker.py`) receiving a JSON config and
  printing JSON event lines (start, epoch, metrics, end, error) that the GUI reads.
- Progress: log view, epoch bar, ETA, loss/mAP charts read from `results.csv`.
- Stop = cross-platform STOP-FLAG FILE checked by an Ultralytics callback at epoch end
  (graceful), hard terminate only as fallback. Resume from `last.pt`.
- On finish: register `best.pt` in `models` with metrics (mAP50, mAP50-95, precision,
  recall); buttons "Open folder", "Use in Detect".
- Model list per project (name, date, dataset, mAP): rename, delete, compare two models.
- Export to ONNX (button, format selector) so detection runs without torch. Document the
  measured speed/memory difference.

## Tab 4: Detect
Source selector:
1. Video file (seek; "real-time pace" or "as fast as possible").
2. Camera (list of found cameras, resolution).
3. Network stream URL (e.g. MJPEG/RTSP from a VMX camera), "Test connection", auto-reconnect
   with a limited number of retries.
(Later/optional: a ROS2 `CompressedImage` topic as a source.)

Outputs:
- Always: window with boxes, class, confidence, FPS.
- ROS2 mode (optional, only if ROS2 is found): everything from local mode, plus publishing
  detections (class, coordinates, confidence) and images to topics.
Common settings: model, confidence, IoU, class filter, max detections, input size.

Pipeline: `Capture thread -> [latest frame only, queue size 1] -> Inference thread ->
Detections -> Sinks`. Old frames are dropped when inference is slower than the source so
latency never grows. Sinks: `DisplaySink`, `RosSink`. Local mode = pipeline with just
`DisplaySink`; ROS2 mode adds `RosSink`, no duplicated logic.

### Detector backends (must be swappable)
```
Detector (interface: load(model), predict(frame) -> list[Detection])
 ├── TorchBackend       (Ultralytics; for development and cross-checking)
 ├── OnnxPythonBackend  (onnxruntime + OpenCV; DEFAULT for the Detect tab)
 └── RustProcessBackend (future, via pipe; do NOT implement now)
```
Keep pre/post-processing (letterbox, NMS) in clean, pure functions so a later Rust port
is easy.

### Memory rules (measured motivation: Python version used ~600 MB idle, ~900 MB detecting;
a Rust version ~60 MB idle, ~300 MB detecting; most of the Python gap is likely torch imports)
- The GUI process must NEVER import `torch` or `ultralytics`. Use lazy imports inside
  functions/subprocesses only. Add a test asserting `"torch" not in sys.modules` after GUI
  startup.
- Training runs in its own subprocess (torch lives only there).
- Detection uses ONNX Runtime, not torch.
- Measure and record: idle memory, memory during detection, FPS, startup time for
  torch vs ONNX (this goes into the thesis experiments).

### ROS2 design
- ROS2 is OPTIONAL: detect via `ROS_DISTRO` env var or `ros2` in PATH (`ros2_available()`);
  if missing, the ROS2 option is disabled with tooltip "ROS2 not found". The app must start
  and work fully on Windows without ROS2. Never import `rclpy` at app startup.
- ROS runs as a SEPARATE PROCESS (`ros_bridge`), not inside the Qt event loop. Launch it
  with the system Python and ROS environment sourced (it needs only rclpy, numpy,
  cv_bridge, no torch), so no `--system-site-packages` problems in the app venv. The module
  must be self-contained (no imports of the rest of the app). Transport from the GUI process:
  stdin pipe, JSON header (timestamp, frame size, detections, block lengths) + raw frame bytes.
  GUI waits for a `READY` line and shows the bridge stderr if it crashes.
- Topics (names, QoS, ROS_DOMAIN_ID configurable in UI):
  - `/vision/detections` `vision_msgs/Detection2DArray` (empty array = no target). Check the
    installed `vision_msgs` version for exact field layout.
  - `/vision/detections_json` `std_msgs/String` (optional): `[{"class":"cup","conf":0.91,"bbox":[x1,y1,x2,y2]}]`
  - `/vision/image_raw`, `/vision/image_annotated` `sensor_msgs/Image` via cv_bridge
    (optionally `CompressedImage`). Images: best-effort, depth 1. Detections: reliable.
  - `/vision/status` `std_msgs/String` (JSON, ~10 Hz): heartbeat, session_id,
    protocol_version, fps, latency_ms, state.
- UI shows ready-to-copy check commands: `ros2 topic list`, `ros2 topic echo /vision/detections`,
  `rqt_image_view`.
- Provide a small `fake_robot` ROS2 node in the repo for testing without hardware.

### Robot handshake (DESIGN NOW, IMPLEMENT LATER)
Do NOT implement this until the user has access to the real robot. For now only:
(a) write the protocol into `docs/HANDSHAKE.md`, (b) keep the `/vision/status` topic and the
`fake_robot` node so the protocol can be tested, (c) leave a clean hook for it in the
pipeline. Protocol:
- `/vision/status.heartbeat` (laptop) grows every ~100 ms; `/robot/heartbeat`
  (`std_msgs/UInt64`) grows every robot loop.
- A side considers the partner alive if its counter CHANGED within the last ~500 ms by the
  side's OWN clock (never compare timestamps across machines). Require 3 consecutive changes
  to enter CONNECTED (hysteresis). States: WAITING -> CONNECTED -> STALE -> WAITING.
- While WAITING/STALE: keep capturing and detecting (so reconnect is instant) but publish an
  empty detection array and show "Waiting for robot..." in the UI. The robot side must
  likewise ignore detections when the laptop heartbeat is frozen.
- `session_id` (random per detection start) lets the robot see restarts;
  `protocol_version` allows refusing incompatible versions; latency is published as
  `latency_ms` computed on the vision side (clocks are not synchronized).
- ROS2 liveliness/deadline QoS may be shown as an extra indicator, but the counter is the
  source of truth (it also detects a hung program, not only a lost link).
- Note: ROS2 discovery over Wi-Fi/WSL2 can be flaky; document ROS_DOMAIN_ID and network setup.

### Future (do NOT implement now, but do not block)
- Mode B "onboard": a GUI-less detector runtime that runs directly on the camera computer
  (VMX), publishes to ROS2 itself, exported by an "Export for VMX" button as a package
  (`model.onnx`, `config.json`, runtime). Possibly a Rust runtime. Requires checking that
  ROS2 can be installed on that board.
- Rust hot spots via PyO3 only after profiling shows a bottleneck (thumbnails, blur/duplicate
  filters, interpolation, dataset checks).
- Dark theme, translations, polygons/segmentation, Pascal VOC if time is short.

## Architecture requirements
- `core/` must NOT import any GUI code. GUI only calls core.
- Core functions take plain parameters and optional callbacks (`progress_cb`, `log_cb`) so
  they work from CLI, tests and GUI alike. Provide a thin CLI (typer or argparse) for every
  stage so each can be run and tested without GUI.
- Heavy work never runs in the GUI thread: one `TaskRunner` abstraction (thread or process,
  signals progress/log/finished/error, cancel token); status bar shows running tasks.
- `Project` emits signals (`imagesChanged`, `annotationsChanged`, `classesChanged`) so
  badges and lists update themselves.
- Single code base for Windows and Ubuntu: `pathlib` everywhere, no hard-coded OS paths.
  On Windows read images via `np.fromfile` + `cv2.imdecode` (Cyrillic paths break `imread`).
- Errors: user-friendly messages ("disk full", "CUDA out of memory, reduce batch") plus
  technical details in `logs/app.log` (rotating). Never fail silently.
- Settings: global in `QSettings` (recent projects, default device), per project in project.json.
- Handle edge cases: variable-FPS/broken video frames, images of different sizes, zero-area or
  out-of-frame boxes, duplicate boxes, single class, empty val, camera busy, stream drop,
  closing the app during training (ask: stop or keep running).

## Suggested layout
```
app/
├── core/
│   ├── project.py        # project model, SQLite access, migrations
│   ├── frames.py         # frame extraction, trim, filters
│   ├── annotations.py    # boxes, tracks, interpolation, undo/redo commands
│   ├── validation.py     # dataset checks
│   ├── exporters/        # base.py, yolo.py, coco.py, (voc.py)
│   ├── trainer.py        # launches training subprocess
│   ├── train_worker.py   # runs inside the subprocess (the only place that imports torch/ultralytics)
│   ├── onnx_export.py
│   ├── detector/         # base.py (interface), onnx_backend.py, torch_backend.py, pipeline.py, sinks.py
│   └── metrics.py        # manual-effort counter
├── ros/
│   ├── ros_bridge.py     # self-contained ROS2 process
│   └── fake_robot.py     # test node
├── gui/
│   ├── main_window.py, start_screen.py, tasks.py, theme.py, i18n.py
│   ├── tab_import.py, tab_annotate.py, tab_train.py, tab_detect.py
│   └── widgets/          # player, gallery, canvas, charts
├── cli.py
└── main.py
tests/                    # pytest for core (+ minimal pytest-qt for GUI)
docs/                     # ASSIGNMENT.md, DESIGN.md, HANDSHAKE.md, UML sources (mermaid/plantuml)
```

## Tech stack
Python 3.10-3.12, PySide6, OpenCV, numpy, onnxruntime, SQLite, pytest, pytest-qt;
Ultralytics + PyTorch ONLY for training (subprocess) and optional dev cross-checks;
ROS2 (rclpy, cv_bridge, vision_msgs) only on systems where it is installed
(Ubuntu 22.04 + Humble or 24.04 + Jazzy). Pin versions in pyproject.toml and document
Windows / Ubuntu / optional ROS2 setup in the README.

## Working method (IMPORTANT)
1. Before writing code, inspect the environment (OS, Python, GPU/CUDA, ROS2 installed?,
   Ultralytics version, whether yolo12 weights are available) and report it.
2. Propose a short plan and wait for my confirmation.
3. Build a VERTICAL SLICE first: minimal CLI versions of all stages on top of `core/`
   (extract frames with trim -> YOLO export -> train subprocess -> ONNX export -> detect
   locally -> ROS2 publish), to expose integration risks early. Measure memory/FPS here.
4. Then the GUI in this order: project start screen + main window, Import, Annotate
   (boxes + classes first, then frame slider, then tracks/interpolation), Train, Detect
   (file -> camera -> network stream -> ROS2).
5. Work in small steps; after each step run tests and show how to run the result.
6. pytest for core: frame extraction and trim, annotation model, interpolation, each exporter
   (check output format correctness), split-by-video, dataset validation, project
   save/load/migration, relative paths, the no-torch-in-GUI check.
7. Do not invent APIs. If unsure about Ultralytics, ONNX Runtime, ROS2 or vision_msgs APIs,
   or about yolo12 availability, check the installed version/docs first.
8. Keep README up to date: install (Windows, Ubuntu, optional ROS2), how to run every stage
   via CLI and GUI, how to verify ROS2 output.

## Definition of done
A user can go from raw videos or photos to live detection (including ROS2 publishing of
detections and images) inside this one application, with a measurable reduction of manual
steps compared with the CVAT + scripts workflow. The thesis experiments are reproducible:
time/steps vs CVAT workflow, model metrics, FPS and memory for Torch vs ONNX.