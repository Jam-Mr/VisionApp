# Session instructions

- Always communicate with the user in English. If the user makes an English mistake, briefly give the correction and explain why before answering. If their English is correct, proceed without comment. Keep the focus on development.
- At session start, read this file, PROJECT_CONTEXT.md, PROGRESS.md and ASSIGNMENT.md. Check the actual workspace before resuming.
- After every significant change, review all three handoff files and update affected sections. Keep AGENTS.md for standing instructions, PROJECT_CONTEXT.md for scope and architectural decisions with rationale, and PROGRESS.md for completed work, verification, open issues and next steps.
- Keep the handoff concise and self-contained. Distinguish proposals from confirmed decisions and tested results. Exclude secrets, personal paths, private stream URLs and sensitive data.

# Project: All-in-one desktop app for the full computer vision model lifecycle

## Goal
Build a cross-platform desktop application (Python + PySide6) that combines the entire
object-detection workflow in ONE program, with no need for third-party tools (CVAT,
separate training scripts, separate inference scripts):

  collect images -> annotate -> train -> real-time detection (local or ROS2)

This is a university diploma project, so code quality, structure, tests, and
documentation matter. Write all code, comments, docstrings, UI strings, and docs in English.

The original assignment is in `ASSIGNMENT.md`. Treat it as the source of truth
for requirements.

## Problem being solved
Today every stage uses a separate tool: frames are extracted manually from video/camera,
annotation is done in a separate program, training is a separate Python script,
detection is another script. Constant switching, format conversion, and manual script
tuning slow the work down and cause errors.

## Required functionality (4 sequential stages)

### Stage 1. Image collection
- Extract frames from a video file with configurable step (positive seconds, including fractions) or
  rate (N frames per second).
- Upload existing photos (files or whole folder).
- Skip byte-identical copies during import and extraction. Merge everything into a single image set inside the project for later annotation.
- Nice-to-have: capture from camera, skip blurry frames (variance of Laplacian),
  skip near-duplicate frames.

### Stage 2. Object annotation
- Show YOLO IDs in Classes only. Number Boxes per image and per class starting at #1. Show the label of the smallest box containing the cursor. Draw boxes with two left-clicks on opposite corners; move/resize/delete them.
- Create and edit the list of object classes (add, rename, recolor, delete with
  confirmed reassignment or deletion of existing boxes and distinct default colors for new classes that avoid existing custom colors).
- Export the dataset in several formats: YOLO (txt + data.yaml), COCO (json),
  and others (Pascal VOC). Configurable train/val/test split with fixed seed.
- Hotkeys (A/D navigation, digits for class, Del, Ctrl+Z/Ctrl+Y), zoom/pan, autosave.
- Nice-to-have: pre-annotation using an already trained model.

### Stage 3. Model training
- Train a model (e.g. YOLOv12 via Ultralytics) on the prepared dataset.
- UI parameters: epochs, device (CPU/GPU, auto-detect available), workers,
  batch size, image size, base model (yolo12n/s/m...), patience, advanced options.
- Show training progress live (log + loss/mAP charts from results.csv),
  support Start/Stop, save the resulting model (best.pt) into the project and show metrics.
- Model name must be configurable, so a fallback to YOLO11 is trivial if the
  installed Ultralytics version lacks yolo12 weights.

### Stage 4. Real-time detection (streaming)
Input: video file, camera index, or RTSP URL. Two modes:
1. Local mode: draw bounding boxes (class + confidence) and show the frame in a window.
2. ROS2 mode: everything from local mode, plus
   - publish detections (class, coordinates, confidence) to a ROS2 topic
     (vision_msgs/Detection2DArray; optionally also a JSON std_msgs/String),
   - publish the image (annotated and/or raw) to a ROS2 topic (sensor_msgs/Image
     via cv_bridge) for other nodes.
   Topic names, QoS, confidence and IoU thresholds are configurable.

## Architecture requirements
- The `core/` package must NOT import any GUI code. GUI only calls core.
- Core functions take plain parameters and optional callbacks (progress_cb, log_cb)
  so they work from CLI, tests, and GUI alike.
- Provide a thin CLI (typer or argparse) for every stage, so each stage can be run
  and tested without the GUI.
- Heavy work (video extraction, training, detection) never runs in the GUI thread:
  use QThread for extraction/detection, a separate subprocess (QProcess/subprocess)
  for training so it can be stopped and a CUDA crash does not kill the app.
- ROS2 runs as a SEPARATE PROCESS (a detector node launched by the app with the ROS
  environment sourced), not inside the Qt event loop. `rclpy` must only be imported
  inside that node/module, never at app startup.
- ROS2 is OPTIONAL: detect it via ROS_DISTRO env var or `ros2` in PATH
  (`ros2_available()`); if missing, the ROS2 mode button is disabled with the tooltip
  "ROS2 not found". The app must start and work fully on Windows without ROS2.
- Single code base for Windows and Ubuntu. Use `pathlib`, no hard-coded OS paths.
- Internal annotation model stores bboxes in one canonical format; exporters convert
  from it (Strategy pattern, common `Exporter` interface:
  `export(project, out_dir, split)`). Adding a new format = adding one class.
- Undo/redo via the Command pattern.

## Target layout (see PROGRESS.md for current implementation)
```
app/
├── core/
│   ├── project.py        # project model: paths, classes, images, annotations
│   ├── frames.py         # frame extraction
│   ├── annotations.py    # bbox model, classes, undo/redo
│   ├── exporters/        # base.py, yolo.py, coco.py, voc.py
│   ├── trainer.py        # launches training subprocess
│   ├── train_worker.py   # script executed in the subprocess
│   └── detector.py       # inference on a stream
├── ros/
│   └── ros_node.py       # ROS2 detector/publisher node (separate process)
├── gui/
│   ├── main_window.py    # navigation across the 4 stages
│   ├── stage1_collect.py
│   ├── stage2_annotate.py  # QGraphicsView-based editor
│   ├── stage3_train.py
│   └── stage4_detect.py
├── cli.py
└── main.py
tests/                    # pytest for core (no GUI)
docs/                     # assignment, architecture notes, UML sources (mermaid/plantuml)
```
Project folder on disk:
```
my_project/
├── project.json      # classes, settings, format version
├── images/
├── annotations.db    # SQLite, see docs/storage.md
├── datasets/         # exported datasets
└── runs/             # trained models and logs
```

## Tech stack
Python 3.10-3.12, PySide6, OpenCV, Ultralytics, PyTorch, pytest; ROS2 (rclpy,
cv_bridge, vision_msgs) only on systems where it is installed
(Ubuntu 22.04 + Humble or 24.04 + Jazzy). Pin dependency versions in
pyproject.toml / requirements.txt and document the ROS2 + venv setup
(`--system-site-packages` or separate process).

## Working method (IMPORTANT)
1. Before writing code, inspect the environment (OS, Python version, GPU/CUDA,
   whether ROS2 is installed, installed Ultralytics version) and report it.
2. Then propose a short plan and wait for my confirmation. Phases 1 through 5 were approved. The user skipped manual CLI annotation testing. Keep to the original roadmap.
3. Build a vertical slice FIRST: minimal working version of all 4 stages as
   CLI scripts on top of `core/`, to expose integration risks early
   (especially training and ROS2). Only then build the GUI, starting with the
   annotation editor (largest part).
4. Work in small steps; after each step run tests and show how to run the result.
5. Write pytest tests for core: frame extraction, annotation model, each exporter
   (check output format correctness), project save/load.
6. Keep the MVP scope tight: bounding boxes only (no polygons) at first.
7. Do not invent APIs; if unsure about the Ultralytics/ROS2 API or whether
   yolo12 weights are available, check the installed version/docs first.
8. Keep README up to date: install instructions (Windows, Ubuntu, optional ROS2),
   how to run each stage via CLI and GUI, how to verify ROS2 output
   (`ros2 topic list`, `ros2 topic echo /detections`, `rqt_image_view`).

## Definition of done
A user can go from a raw video or photos to live detection (including ROS2
publishing of detections and images) inside this one application, with
measurable reduction in manual steps compared with the CVAT + scripts workflow.
