# Project context

Build a Python/PySide6 desktop application for Windows and Ubuntu covering image collection, bounding-box annotation, training and live detection in one workflow. ASSIGNMENT.md defines the requirements. AGENTS.md gives detailed development rules and the proposed layout.

## Required architecture

- Share GUI-independent Python core logic between the CLI, GUI and pytest tests. Prove all four stages through the CLI before building the GUI, starting GUI work with the annotation editor.
- Store boxes in one canonical representation. Use exporter strategies for YOLO 1.1, COCO and Pascal VOC, seeded dataset splits and commands for undo/redo.
- Keep Qt responsive with worker threads for extraction and local inference. Isolate training in a stoppable subprocess. Keep the model configurable.
- Run the ROS2 detector in a separate process with ROS imports confined to the node. Publish detections and images. Local mode must work without ROS2.

## Phase 1 decisions

Use JSON for portable project metadata and SQLite for related image, class and annotation records. Store absolute pixel corners to simplify editing and convert at export. See docs/storage.md. Keep vision dependencies optional so storage works offline. The user chose the original roadmap without extra features.

## Phase 2 decisions

Sampling uses seconds for --step and the reported source FPS to select the first frame at or after each target time. Collection checks SHA-256 of stored files and incoming bytes per batch to skip exact duplicates. Collection copies photos and saves sampled frames with zero-based indices. Manual boxes use stored filenames. The training subprocess uses configurable Ultralytics YOLO12n from scratch by default. Detection selects the newest best.pt unless explicitly overridden.

## Phase 3 editor

Run python -m app.main with an optional project folder. Classes shows zero-based YOLO indices. Boxes uses display-only numbers starting at #1 per class per image. Hovering anywhere inside a box shows its label. The smallest containing box wins overlaps. Two clicks define opposite box corners. Escape cancels the preview. The QGraphicsView canvas uses image pixels. Each box command writes through core.editor.Editor to SQLite. History resets on navigation. Missing files are skipped without deleting records. Class removal requires confirmation and atomically reassigns or deletes associated boxes. GUI and CLI share 24 preset class colors followed by generated unused bright RGB colors.

## Phase 4 collection

app.main starts Workspace with Collection and Annotation pages. QThread workers handle import, extraction and thumbnail decoding. The core checks cancellation before committing the batch. Preview playback is separate from extraction. Confirmed deletion stages project files while SQLite deletes image records and associated boxes. Missing-file records stay untouched.

## Phase 5 export

CLI and desktop use app.core.exporters for seeded image splits, box validation and staged output. Missing annotated images block export. Existing folders are protected. YOLO produces Ultralytics data.yaml and normalized labels, COCO writes per-split JSON and Pascal VOC writes XML with JPEGs. ExportPage.last_yaml holds the latest successful YOLO config for the active project in this session.

## Remaining roadmap

CLI verification, editor refinement, training UI, detection UI, ROS2 integration, then packaging, documentation and benchmarks. Verify YOLO12n availability before training and keep YOLO11n as a fallback.

## Acceptance

Demonstrate video or photo input through trained-model detection in the desktop app. Verify both ROS2 topics on a compatible host. Compare preparation time and manual steps against the CVAT and scripts workflow.
