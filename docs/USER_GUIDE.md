# Vision Studio user guide

[Русская версия](USER_GUIDE.ru.md) · [Installation, model files and CLI](../README.md)

**First session:** create a project, import a few independent photos, draw boxes, inspect the export preview and save a YOLO dataset. Training and automatic annotation are optional. Only load trusted checkpoints.

## Start and manage projects

On Windows double-click **Open Vision Studio.cmd** with the prepared runtime. On Ubuntu follow [Ubuntu Desktop setup (Russian)](UBUNTU_SETUP.md) and activate the environment. From an activated environment on either platform run `python -m app.main` in the repository root. An existing folder can be supplied as an argument. Quote paths containing spaces.

In Vision Studio, choose **New project** or **Open project** on the start screen. In **New project**, enter a name and choose the parent folder. Check the preview and click **Create** to make a new folder. Existing folders cannot be reused. Use **Open project** to select an existing project folder. The left sidebar also lets you create or switch projects and move between stages. The accent color marks the active stage and primary actions.

On Windows 11 with Snap enabled, drag the title bar to the top of the screen and drop the window into a layout. From a maximized window, drag down to restore it and keep holding the mouse button as you move to the top or side of the screen.

Choose **Graphite**, **Light** or **Ubuntu** and **English**, **Қазақша** or **Русский** in the top bar. The desktop saves both preferences for the current user. Changing them leaves the open project, frame and class names intact. Language selection is paused during background jobs. Operating system dialogs use the system language. Model logs and technical errors may remain in English.

Vision Studio reopens the last project on startup. An explicit project path takes priority. **Open recent** lists other projects from the last eight folders you opened. If the previous folder moved, choose its new location with **Open project**. Project switching is paused during background work.

Hover over a grey control to see what is missing. Resolve the listed conditions or wait for the current task to finish.

Edits save automatically. Close the app and copy the whole folder for backup. Keep `project.json`, `annotations.db`, imported copies in `images/`, exports in `datasets/` and training outputs in `runs/` together. Keep original videos and externally saved exports separately. Avoid replacing images in place. See [storage](storage.md).

## Collection

- Import photos, a folder of photos (top level only), or drop them into Collection. Unreadable photos are skipped and reported. Hover over the result to see the skipped filenames. Drop one video separately or click Open video.
- Drag the timeline or focus it and use the arrow keys to move one frame at a time. Click **Set In** at the first frame and **Set Out** at the last. Both bounds are inclusive and numbering starts at zero. **Play range** stops at Out. **Full video** resets both markers. The project remembers the range when you reopen a file with the same name, size and modification time.
- Enter an interval in seconds and click **Extract frames**. Sampling begins at In. The estimate precedes duplicate filtering. Cancel rolls back the current batch. The original video stays unchanged.
- Resize thumbnails with Ctrl + wheel. Filter by annotation status. Ctrl or Shift selects multiple images. Delete selected permanently removes the project copies and their annotations after confirmation.
- Double-click a thumbnail to annotate it. **Next unannotated** skips images with annotations or pending suggestions. Returning to Annotation in the same project restores your last frame and class. Collection reports missing files and keeps their records.

## Desktop annotation

New classes use a temporary palette color until you finish the first manually drawn box. Vision Studio samples the inner area of that box. Tiny or mostly neutral samples keep the palette color. Canceling a drawing leaves sampling pending. Once saved, the color belongs to the class and stays fixed through edits, deletion, undo and redo. Suggestions do not trigger sampling. Choose **Classes → Color** at any time to set a permanent manual color. Existing classes keep their stored colors.

Open Annotation from the sidebar after importing images. Click Add class, enter a name, then left-click two opposite corners of the object. Move the pointer to preview the box between clicks. Escape cancels. Changes save immediately. Missing files are skipped.

Use **Classes** to manage labels and **Boxes** to select a drawing class, inspect objects and edit tracks. Drag the frame slider below the canvas to move through the collection.

### Automatic annotation and review

1. Open **Annotation → Auto-annotate**. Choose a trained project run or browse for a trusted local .pt model. Select all eligible unlabeled images or just the current image when eligible. Set a minimum confidence. Confidence defaults to 0.50 and desktop IoU to 0.45. Lower IoU suppresses more duplicate boxes but may hide overlapping objects. Click **Find objects**. Inference runs in a separate process and skips existing annotations, track markers and images already awaiting review.
2. Open **Boxes**. Each proposed box has a dashed and dotted amber outline, a model class and confidence. Select a suggestion to accept or reject it individually. Moving or resizing a proposal accepts the edited coordinates. With no proposal selected, **Accept all** and **Reject all** apply to the current frame. Review decisions save immediately and are separate from manual drawing undo.
3. Use **Next suggestion** or **Collection → Needs review** to find remaining work. Pending suggestions survive closing the project. Cancellation preserves completed frames. A later run can propose objects again on images with no labels or outstanding suggestions.
4. Acceptance matches class names exactly and creates missing classes. Review new class names before training. Images with outstanding suggestions are excluded from exports even when unannotated images are included.

### Search only project classes

In **Annotation → Auto-annotate**, enable **Search only project classes**. Add classes first. Short English descriptions work best. Each prompt starts with the original class name. For example, enter `bus` for `Автобус` and `person` for `Адам`. Starting a search saves the descriptions by class ID without renaming classes. Every prompt must be distinct and nonempty. Select the current eligible image or all unlabeled images. Review the proposed boxes manually. A restricted vocabulary can still misclassify unrelated objects or miss targets. Describe the object at the right scale. For example, try `toy car` instead of `car` for a miniature.

See [required model, encoder and tokenizer](../README.md#optional-project-class-search). The separate experimental `yoloe-26m-seg-pf.pt` under **Available models** uses its own vocabulary. It may suggest unrelated labels even at high confidence. Only bounding boxes enter review. Try one image before a batch.

### Editing and keyboard shortcuts

- Hover anywhere inside a box to see its class label. The smallest overlapping box takes priority.
- Drag inside a box to move it. Drag a corner to resize both dimensions or an edge handle to adjust one. Small boxes show only the handles that fit. Shift + click starts a box inside another one.
- Select a standalone box and choose **Change class** to correct its label. Undo and redo keep the coordinates and prediction confidence. Tracked boxes share a class across frames.
- Select a box and press Delete. Ctrl+Z and Ctrl+Y undo and redo box changes on the current image. Changing images clears history.
- Classes shows YOLO IDs in brackets. Boxes numbers each class separately on each image, starting at #1. Hover over a class for its keyboard shortcut.
- A/D navigate, 1 through 9 select a class for new boxes. Ctrl + wheel zooms at the pointer. Scroll vertically, hold Shift to scroll horizontally, right-drag to pan and press F to fit.
- Rename and color changes apply across the project. New classes receive different default colors. Select a class and use Remove or press Delete with the class list focused. Move its boxes to another class or explicitly confirm permanent deletion across the project. Class removal clears undo history.

### Video tracks

1. On an extracted frame, draw a box. Choose **New track** and click **Set keyframe**.
2. Move to another frame of the same video, draw the same object with the same class, select its track and click **Set keyframe**.
3. Review the dashed boxes between keyframes. Their positions use original frame indices. Moving or resizing a dashed box creates a keyframe. These boxes are saved and included in exports.
4. Select the track and choose **Outside** on the first absent frame. The last box holds its position up to that frame. Add a new keyframe when the object returns. **Clear outside** removes the gap marker. Deleting an interpolated box marks it outside. Removing a keyframe recalculates its neighbors.

Undo and redo cover the whole track edit until you change images. For older projects, re-extract the same source with matching sampling to associate existing frames. Matching requires the same filename and identical encoded bytes. Unlinked images remain standalone.

The CLI uses the numeric ID printed by annotate. For example, run `python -m app.cli track projects/Demo video_000000.jpg --box 1`, then `python -m app.cli track projects/Demo video_000030.jpg --box 2 --track 1`. Replace the example IDs with the actual annotation and track IDs. Use `--outside --track 1` on an absent frame.

## Dataset export

The preview excludes pending review frames from box counts and warns about classes absent from the training or validation split. Each export includes `vision-studio.json` with its split settings, image counts and project revision. Both the CLI and Training page warn if the project changed after a YOLO export. You can still train on a specific older snapshot. Legacy exports and external YAML files may have no revision information.

Open Export to refresh statistics. Select YOLO, COCO or Pascal VOC. Set percentages totaling 100 with positive training and validation shares. Testing is optional. Each enabled group needs at least one image. Keep seed 42 for repeatable splits on an unchanged image set.

Each linked video stays in one subset by default. Actual percentages may differ because videos vary in length. Each standalone photo counts as one independent source. For a single-video smoke test, uncheck **Keep frames from each video together** or use `--random-split`. Nearby frames can then overlap across subsets and inflate validation scores.

- Missing unlabeled files are excluded. A missing annotated file or invalid box blocks export. Image decoding and dimension checks are enabled by default. Leave Skip unannotated images checked unless empty images are intentional negative examples.
- Browse selects a parent directory. The text field specifies the new dataset folder. Existing folders are protected. Cancel discards the staged export.
- YOLO writes normalized text labels and data.yaml for Ultralytics. COCO writes annotations/instances_<split>.json with images under images/<split>. Pascal VOC uses JPEGImages, Annotations and ImageSets/Main. VOC converts other image formats to JPEG.
- CLI equivalents include `python -m app.cli export projects/Demo --format coco --val 0.2 --test 0.1 --seed 42`. Choose yolo, coco or voc. Use --include-empty to include unannotated images. For training specify --data pointing to the exported YOLO data.yaml.

## Desktop training

Open Training after exporting a YOLO dataset. The latest successful YOLO export in the current session is selected automatically. On reopening a project the app looks under datasets/ for the most recently modified data.yaml. Use Browse for exports elsewhere. Use a dataset with training and validation images.

- New desktop forms default to yolo11n.yaml. Choose a YOLO12 or YOLO11 YAML to train from scratch, or enter a trusted local .pt path for fine-tuning. Auto prefers GPU 0 when CUDA is available. Select CPU or an individual GPU to override it.
- Set epochs, batch size, image size, loader workers and early stopping patience. Zero patience disables early stopping. For a quick check, use two epochs, batch size 2, workers 0 and image size 320.
- Click Start training. Settings collapse automatically. Use Show settings to inspect parameters or Expand log to hide charts. Scrolling up pauses automatic following. Jump to latest returns to the end. The console retains 10,000 lines. Box loss and validation mAP50-95 update after completed epochs.
- **Stop** requests a checkpoint at the end of the current epoch. **Force stop** ends the process immediately and can discard progress. Closing during training asks for confirmation. After a successful checkpoint, **Use in Detection** selects that run's best model.
- Open run folder to inspect results.csv and weights/best.pt. Each run gets a timestamped directory under runs/. If GPU memory runs out, lower batch size or image size, or switch to CPU.

## Desktop detection

The desktop runs model inference in a separate Python process. The local preview and optional ROS2 output share its predictions. Camera and RTSP capture keep only the newest frame waiting for inference. Video files are processed in order. Editing the source, model or thresholds clears results from the previous configuration.

Open Detection to use the newest best.pt under runs/train*/weights or select a trusted checkpoint with Browse model. Select a video file, camera index (usually 0 for the first camera) or RTSP stream. Enter the source and adjust confidence and IoU before pressing Start detection. Higher confidence filters weaker detections. Desktop IoU defaults to 0.45. Lower values suppress more duplicates but can hide overlapping objects.

The preview shows class names and confidence scores on boxes. FPS is the processed frame rate. Counts describe the current frame and do not track unique objects over time. Expand preview hides settings. Stop requests cancellation after the current operation. Loading weights and reading a source can take a few seconds. A video stops on its last frame. RTSP addresses are not saved by the page.

## A demonstration run

1. Aim for **30 or more varied annotated images** from independent sources. Include different distances, lighting and backgrounds. Check every target and keep separate material for evaluation.
2. Export YOLO, confirm each class has examples in training and validation, then try **yolo11n.yaml**, **50 epochs**, image size 640, batch 2 and workers 0. These are demonstration settings. Adequate coverage depends on the task.
3. Watch the estimated time after several epochs. On returning to Training, **Previous run** can show saved metrics from `results.csv`. Exit status may be unknown. A partial curve or checkpoint does not prove completion. The original console is not replayed.
4. Precision measures the share of reported detections that match targets. Recall measures the share of targets found. mAP50 summarizes average precision at IoU 0.50 and mAP50-95 averages across stricter overlap thresholds too. Lower training loss alone cannot establish generalization. Inspect misses and false positives on independent footage.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Launcher closes | Run the console command in the [README](../README.md) and check the interpreter. |
| Nothing extracted | Check the inclusive range, interval and duplicate count. |
| No suggestions | Check eligibility, local files and prompts. Try one image at a lower confidence and inspect false positives. |
| Split blocked or suspiciously good | Add independent sources. Grouping only covers linked frames. Sequential legacy names can trigger a warning but never establish provenance. One validation image gives unreliable metrics. |
| Training data stale | Export again to a new folder and select its YAML. |
| Detection cannot start | Hover over Start, check the local checkpoint and source. For cameras close competing applications. For RTSP check connectivity and credentials. |

## Optional ROS2 output

Local detection is the default. For Ubuntu 22.04 with ROS2 Humble, run the following from the repository root with the application environment active. On Ubuntu 24.04 substitute jazzy for humble. Install ROS2 first. Source the same ROS environment in each terminal.

```bash
source /opt/ros/humble/setup.bash
sudo apt install ros-$ROS_DISTRO-vision-msgs ros-$ROS_DISTRO-cv-bridge ros-$ROS_DISTRO-rqt-image-view
export ROS_DOMAIN_ID=0
export VISION_ROS_PYTHON=/usr/bin/python3
python -m app.main
```

In Detection, choose a video, camera or RTSP stream and a trusted checkpoint. Open **ROS2 settings** to set topic names, domain, JSON output and reliability for images and detections. Enable **Publish to ROS2** and start detection. The checkbox is disabled when neither ROS_DISTRO nor the ros2 executable is available. Settings last for this app session. The bridge uses separate system Python. The app waits up to 12 seconds for READY and reports bridge errors in Detection.

For headless publishing with default topics, run `python -m app.cli detect projects/Demo video.mp4 --ros2 --headless`. Replace the file with 0 for the first camera. Use a long clip or live source for discovery. In other sourced terminals, run these checks individually.

```bash
ros2 topic list
ros2 topic echo /vision/detections
ros2 topic echo /vision/status
rqt_image_view
/usr/bin/python3 app/ros/fake_robot.py
```

Select /vision/image_raw and /vision/image_annotated in the viewer. Both BGR8 images share a header with the Detection2DArray. Images default to best effort and detections to reliable, both depth one. An empty array means no detections. Optional /vision/detections_json carries class, conf and bbox in pixel corners. The bridge keeps only the newest pending frame. Status reports bridge heartbeat at about 10 Hz, session ID, protocol version, outgoing FPS and vision processing latency. A pause longer than one second reports waiting_for_frame. The observer logs incoming data and never commands hardware.

Use matching domain IDs and compatible QoS on both hosts. Check multicast connectivity, firewall rules and Wi-Fi client isolation if discovery fails. Test on one native Ubuntu host first, especially when WSL2 networking is involved. See [the planned handshake](HANDSHAKE.md).
