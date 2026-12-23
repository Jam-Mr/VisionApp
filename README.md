# Diploma vision application

The CLI prototype covers collection through local inference. The desktop application supports collection, annotation and dataset export. Training and detection still use the CLI.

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

Run `python -m app.main` to create or open a project. To open an existing project directly, use `python -m app.main MyProject`. New project creates a new folder at the selected path.

- Import photos, a folder of photos (top level only), or drop them into Collection. Drop one video separately or click Open video.
- Play, pause or drag the preview slider. Enter an interval in seconds. Extract frames samples the entire video from time zero. The estimate excludes duplicate filtering. Cancel rolls back the current batch.
- Resize thumbnails with the gallery slider. Filter by annotation status. Ctrl or Shift selects multiple images. Delete selected permanently removes the project copies and their annotations after confirmation.
- Double-click a thumbnail to annotate it. Return to Collection to refresh counts. Missing database entries are reported as missing files and left untouched.

## Desktop annotation

Open Annotation from the sidebar after importing images. Click Add class, enter a name, then left-click two opposite corners of the object. Move the pointer to preview the box between clicks. Escape cancels. Changes save immediately. Missing files are skipped.

- Hover anywhere inside a box to see its class label. The smallest overlapping box takes priority.
- Drag inside a box to move it or drag a corner to resize. Shift + click starts a new box inside another one.
- Select a box and press Delete. Ctrl+Z and Ctrl+Y undo and redo box changes on the current image. Changing images clears history.
- Classes shows YOLO IDs in brackets. Boxes numbers each class separately on each image, starting at #1. Hover over a class for its keyboard shortcut.
- A/D navigate, 1 through 9 select a class for new boxes. Scroll to zoom, right-drag to pan and press F to fit.
- Rename and color changes apply across the project. New classes receive different default colors. Select a class and use Remove or press Delete with the class list focused. Move its boxes to another class or explicitly confirm permanent deletion across the project. Class removal clears undo history.

## Dataset export

Open Export to refresh statistics. Select YOLO, COCO or Pascal VOC. Set percentages totaling 100 with positive training and validation shares. Testing is optional. Each enabled group needs at least one image. Keep seed 42 for repeatable splits on an unchanged image set.

- Missing unlabeled files are excluded. A missing annotated file or invalid box blocks export. Image decoding and dimension checks are enabled by default. Leave Skip unannotated images checked unless empty images are intentional negative examples.
- Browse selects a parent directory. The text field specifies the new dataset folder. Existing folders are protected. Cancel discards the staged export.
- YOLO writes normalized text labels and data.yaml for Ultralytics. COCO writes annotations/instances_<split>.json with images under images/<split>. Pascal VOC uses JPEGImages, Annotations and ImageSets/Main. VOC converts other image formats to JPEG.
- CLI equivalents include `python -m app.cli export projects/Demo --format coco --val 0.2 --test 0.1 --seed 42`. Choose yolo, coco or voc. Use --include-empty to include unannotated images. For training specify --data pointing to the exported YOLO data.yaml.

## CLI pipeline

Use a real video path. The example assumes a 30 FPS video over one second long and images large enough for the example boxes. Replace the coordinates with actual object corners in pixels.

```powershell
python -m app.cli extract projects/Demo video.mp4 --step 1
python -m app.cli annotate projects/Demo video_000000.jpg car 10 10 60 60
python -m app.cli annotate projects/Demo video_000030.jpg car 15 10 65 60
python -m app.cli export projects/Demo --format yolo
python -m app.cli train projects/Demo --epochs 1 --device cpu --batch 2 --workers 0
python -m app.cli detect projects/Demo video.mp4
```

- Use --step 1 for one second or --step 0.1 for 100 ms. Sampling starts at zero and uses the first available frame at or after each target, based on the reported frame rate. Filenames retain source frame numbers. Shorter intervals than one frame save every frame once. Alternatively use --fps 2 for two frames per second. By default every frame is saved. Import files or a flat folder with `python -m app.cli import projects/Demo photos`. Import and extraction skip byte-identical images, including renamed copies. Different content with the same filename gets a numeric suffix. Counts show new images only.
- Supply image filenames from images/. Each annotation adds one box. Only labeled images enter the export by default. Default validation fraction is 0.2 with seed 42. Use --output for a new export and --data pointing to its data.yaml for training.
- Training defaults to yolo12n.yaml from scratch. Use --model with a trusted local checkpoint for fine-tuning and --device 0 for the first CUDA GPU. Ctrl+C stops training. Check runs/train*/results.csv and weights/best.pt. First-time label caching needs Windows pipe permissions even with zero workers.
- Detection defaults to the latest best.pt. Override with --weights. Use q or Escape to exit or --headless to skip the window. Video paths, camera indices and RTSP URLs are passed to Ultralytics.

## Storage

See [storage design](docs/storage.md). Copy the entire closed project directory when moving data. Keep private projects under the ignored projects/ directory. Git does not transfer ignored data.

## Credits

Jam-Mr leads the project. OpenAI Codex contributed to implementation, testing and documentation.
