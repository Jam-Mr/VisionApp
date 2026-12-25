# Diploma vision application

The CLI prototype covers collection through local inference. The desktop application supports collection, annotation, dataset export, training and local detection.

In Vision Studio, choose **New project** or **Open project** on the start screen. Use the left sidebar to switch projects and move between stages. Amber marks the active stage and primary actions.

On Windows 11 with Snap enabled, drag the title bar to the top of the screen and drop the window into a layout. From a maximized window, drag down to restore it and keep holding the mouse button as you move to the top or side of the screen.

Choose **Graphite** or **Light** and **English** or **Қазақша** in the top bar. The desktop saves both preferences for the current user. Changing them leaves the open project, frame and class names intact. Language selection is paused during background jobs. Operating system dialogs use the system language. Model logs and technical errors may remain in English.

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

Use matching domain IDs and compatible QoS on both hosts. Check multicast connectivity, firewall rules and Wi-Fi client isolation if discovery fails. Test on one native Ubuntu host first, especially when WSL2 networking is involved. See [the planned handshake](docs/HANDSHAKE.md).

## Setup

Use Python 3.11 from the repository root. Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Ubuntu with Python 3.11 and its venv package installed:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

On either platform:

```sh
python -m pip install -e ".[vision,test]"
python -m pytest -q
python -m app.cli project create projects/Demo
python -m app.cli project info projects/Demo
python -m app.cli project validate projects/Demo
```

Creation requires a new directory. Validation reports errors with exit code 1. Project management runs from source with the standard library. Phase 1 tests also run with `python -m unittest discover -s tests`. On Windows you can substitute `.venv\Scripts\python.exe` for python without activation.

For later vision work install compatible PyTorch and torchvision builds for your hardware, then run `python -m pip install -e ".[vision,test]"`. ROS2 is optional and separate. Recreate the virtual environment on each machine.

## Desktop collection

Vision Studio reopens the last project on startup. An explicit project path takes priority. If the saved project is unavailable, use the launcher to open another folder.

Run `python -m app.main` to create or open a project. To open an existing project directly, use `python -m app.main MyProject`. New project creates a new folder at the selected path.

- Import photos, a folder of photos (top level only), or drop them into Collection. Drop one video separately or click Open video.
- Drag the timeline or focus it and use the arrow keys to move one frame at a time. Click **Set In** at the first frame and **Set Out** at the last. Both bounds are inclusive and numbering starts at zero. **Play range** stops at Out. **Full video** resets both markers. The project remembers the range when you reopen a file with the same name, size and modification time.
- Enter an interval in seconds and click **Extract frames**. Sampling begins at In. The estimate precedes duplicate filtering. Cancel rolls back the current batch. The original video stays unchanged.
- Resize thumbnails with Ctrl + wheel. Filter by annotation status. Ctrl or Shift selects multiple images. Delete selected permanently removes the project copies and their annotations after confirmation.
- Double-click a thumbnail to annotate it. Return to Collection to refresh counts. Missing database entries are reported as missing files and left untouched.

## Desktop annotation

Open Annotation from the sidebar after importing images. Click Add class, enter a name, then left-click two opposite corners of the object. Move the pointer to preview the box between clicks. Escape cancels. Changes save immediately. Missing files are skipped.

Use **Classes** to manage labels and **Boxes** to select a drawing class, inspect objects and edit tracks. Drag the frame slider below the canvas to move through the collection.

### Automatic annotation and review

1. Open **Annotation → Auto-annotate**. Choose a trusted local .pt model and a minimum confidence. The default is 0.50. Click **Find objects**. Inference runs in a separate process and skips existing annotations, track markers and images already awaiting review.
2. Open **Boxes**. Each proposed box has a dashed and dotted amber outline, a model class and confidence. Select a suggestion to accept or reject it individually. Moving or resizing a proposal accepts the edited coordinates. With no proposal selected, **Accept all** and **Reject all** apply to the current frame. Review decisions save immediately and are separate from manual drawing undo.
3. Use **Next suggestion** or **Collection → Needs review** to find remaining work. Pending suggestions survive closing the project. Cancellation preserves completed frames. A later run can propose objects again on images with no labels or outstanding suggestions.
4. Acceptance matches class names exactly and creates missing classes. Review new class names before training. Images with outstanding suggestions are excluded from exports even when unannotated images are included.

For batch generation, run `python -m app.cli auto-annotate projects/Demo --weights model.pt --conf 0.5` and review in the desktop. Use only trusted model files.

- Hover anywhere inside a box to see its class label. The smallest overlapping box takes priority.
- Drag inside a box to move it or drag a corner to resize. Shift + click starts a new box inside another one.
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

Open Export to refresh statistics. Select YOLO, COCO or Pascal VOC. Set percentages totaling 100 with positive training and validation shares. Testing is optional. Each enabled group needs at least one image. Keep seed 42 for repeatable splits on an unchanged image set.

Each linked video stays in one subset by default. Actual percentages may differ because videos vary in length. Each standalone photo counts as one independent source. For a single-video smoke test, uncheck **Keep frames from each video together** or use `--random-split`. Nearby frames can then overlap across subsets and inflate validation scores.

- Missing unlabeled files are excluded. A missing annotated file or invalid box blocks export. Image decoding and dimension checks are enabled by default. Leave Skip unannotated images checked unless empty images are intentional negative examples.
- Browse selects a parent directory. The text field specifies the new dataset folder. Existing folders are protected. Cancel discards the staged export.
- YOLO writes normalized text labels and data.yaml for Ultralytics. COCO writes annotations/instances_<split>.json with images under images/<split>. Pascal VOC uses JPEGImages, Annotations and ImageSets/Main. VOC converts other image formats to JPEG.
- CLI equivalents include `python -m app.cli export projects/Demo --format coco --val 0.2 --test 0.1 --seed 42`. Choose yolo, coco or voc. Use --include-empty to include unannotated images. For training specify --data pointing to the exported YOLO data.yaml.

## Desktop training

Open Training after exporting a YOLO dataset. The latest successful YOLO export in the current session is selected automatically. On reopening a project the app looks under datasets/ for the most recently modified data.yaml. Use Browse for exports elsewhere. Use a dataset with training and validation images.

- Choose a YOLO12 or YOLO11 YAML to train from scratch, or enter a trusted local .pt path for fine-tuning. Auto prefers GPU 0 when CUDA is available. Select CPU or an individual GPU to override it.
- Set epochs, batch size, image size, loader workers and early stopping patience. Zero patience disables early stopping. For a quick check, use two epochs, batch size 2, workers 0 and image size 320.
- Click Start training. Settings collapse automatically during training. Use Show settings to inspect parameters or Expand log to hide charts and maximize log space. Restore layout brings the charts back. Scroll horizontally for long lines. Scrolling up pauses automatic following. Jump to latest returns to the end. The console retains the latest 10,000 lines. Box loss and validation mAP50-95 update after completed epochs. Stop interrupts the process and may leave an incomplete run. Closing during training asks for confirmation.
- Open run folder to inspect results.csv and weights/best.pt. Each run gets a timestamped directory under runs/. If GPU memory runs out, lower batch size or image size, or switch to CPU.

## Desktop detection

The desktop runs model inference in a separate Python process. The local preview and optional ROS2 output share its predictions.

Open Detection to use the newest best.pt under runs/train*/weights or select a trusted checkpoint with Browse model. Select a video file, camera index (usually 0 for the first camera) or RTSP stream. Enter the source and adjust confidence and IoU before pressing Start detection. Higher confidence filters weaker detections. A lower IoU threshold suppresses more overlapping predictions.

The preview shows class names and confidence scores on boxes. FPS is the processed frame rate. Counts describe the current frame and do not track unique objects over time. Expand preview hides settings. Stop requests cancellation after the current operation. Loading weights and reading a source can take a few seconds. A video stops on its last frame. RTSP addresses are not saved by the page.

## CLI pipeline

Use a real video path. The example assumes a 30 FPS video with at least 121 frames and images large enough for the example boxes. Replace the coordinates with actual object corners in pixels.

```powershell
python -m app.cli extract projects/Demo video.mp4 --step 1
python -m app.cli extract projects/Demo video.mp4 --start-frame 30 --end-frame 120 --step 0.5
python -m app.cli annotate projects/Demo video_000000.jpg car 10 10 60 60
python -m app.cli annotate projects/Demo video_000030.jpg car 15 10 65 60
python -m app.cli export projects/Demo --format yolo --random-split
python -m app.cli train projects/Demo --epochs 1 --device cpu --batch 2 --workers 0
python -m app.cli detect projects/Demo video.mp4
```

- Use --step 1 for one second or --step 0.1 for 100 ms. Sampling starts at --start-frame (default zero) and uses the first available frame at or after each target, based on the reported frame rate. Filenames retain source frame numbers. Shorter intervals than one frame save every frame once. Alternatively use --fps 2 for two frames per second. By default every frame is saved. Import files or a flat folder with `python -m app.cli import projects/Demo photos`. Import and extraction skip byte-identical images, including renamed copies. Different content with the same filename gets a numeric suffix. Counts show new images only.
- Supply image filenames from images/. Each annotation adds one box. Only labeled images enter the export by default. Default validation fraction is 0.2 with seed 42. Use --output for a new export and --data pointing to its data.yaml for training.
- Training defaults to yolo12n.yaml from scratch. Use --model with a trusted local checkpoint for fine-tuning and --device 0 for the first CUDA GPU. Ctrl+C stops training. Check runs/train*/results.csv and weights/best.pt. First-time label caching needs Windows pipe permissions even with zero workers.
- Detection defaults to the latest best.pt. Override with --weights. Use q or Escape to exit or --headless to skip the window. Video paths, camera indices and RTSP URLs are passed to Ultralytics.

## Storage

See [storage design](docs/storage.md). Copy the entire closed project directory when moving data. Keep private projects under the ignored projects/ directory. Git does not transfer ignored data.

## Credits

Jam-Mr leads the project. OpenAI Codex contributed to implementation, testing and documentation.

Desktop design review used [Unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky (CC BY 4.0).
