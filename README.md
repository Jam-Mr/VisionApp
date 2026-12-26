# Vision Studio

Desktop workspace for collecting images, annotating bounding boxes, exporting datasets, training and running local detection.

**[English user guide](docs/USER_GUIDE.md) · [Руководство пользователя](docs/USER_GUIDE.ru.md)**

## Start on Windows

With the prepared environment, double-click **Open Vision Studio.cmd** in the repository root. It switches to that directory, tries `.venv\portable\pythonw.exe` first, then `.venv\Scripts\pythonw.exe`, and forwards arguments. It installs nothing. For visible startup errors run either command from the root in PowerShell with the portable runtime available.

```powershell
.\.venv\portable\python.exe -m app.main
.\.venv\portable\python.exe -m app.cli --help
```

## Fresh source install

Use these steps on a fresh checkout. Leave an existing portable environment intact. [pyproject.toml](pyproject.toml) declares Python 3.10–3.12. Use 3.11 on Windows or the system Python 3.12 on Ubuntu 24.04. Install compatible CPU or CUDA builds of torch 2.7.1 and torchvision 0.22.1 before the editable install if you need a particular build. The vision extra also pins PySide6 6.11.1, Pillow 11.0.0, OpenCV 4.12.0.88 and Ultralytics 8.4.260. The test extra pins pytest 8.3.4.

Windows PowerShell from the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Ubuntu Desktop 24.04: follow [Установка на Ubuntu](docs/UBUNTU_SETUP.md) for system libraries, virtual environment, CPU or CUDA wheels and troubleshooting.

Windows after activation:

```sh
python -m pip install -e ".[vision,test]"
python -m app.cli --help
python -m app.main
```

Without activation use `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Ubuntu. Check GPU availability in that same environment with `python -c "import torch; print(torch.__version__, torch.cuda.is_available())"`. CPU works without CUDA. The Windows portable runtime was checked offscreen. Fresh installations, Ubuntu and ROS2 require separate verification.

## CLI reference

Run from the root with the environment active. The first command needs an unused folder. An explicit desktop path takes priority over the last project.

```sh
python -m app.cli project create projects/Demo
python -m app.cli project info projects/Demo
python -m app.cli project validate projects/Demo
python -m app.main projects/Demo
```

Validation errors return exit code 1. Use `python -m app.cli COMMAND --help` for options. The installed console entry is `diploma-vision`. These independent examples need your own inputs, project filenames, IDs and reviewed labels. Coordinates are left, top, right, bottom in pixels. Extraction bounds are inclusive. Omit both sampling options to save every frame.

```sh
python -m app.cli import projects/Demo photos
python -m app.cli extract projects/Demo video.mp4 --start-frame 0 --end-frame 120 --step 1
python -m app.cli annotate projects/Demo video_000000.jpg car 10 10 60 60
python -m app.cli track projects/Demo video_000000.jpg --box 1
python -m app.cli auto-annotate projects/Demo --weights model.pt --conf 0.5 --iou 0.45
python -m app.cli export projects/Demo --format yolo --val 0.2 --seed 42
python -m app.cli train projects/Demo --model yolo11n.yaml --epochs 50 --device cpu --batch 2 --workers 0
python -m app.cli detect projects/Demo video.mp4
```

Review suggestions in the GUI before export. Grouped splits need independent sources. CLI training defaults to `yolo12n.yaml` while desktop training defaults to `yolo11n.yaml`. Choose an export with `--data`. Ctrl+C requests an epoch-end stop, a second interrupt forces termination. Detection uses the latest best checkpoint unless given `--weights`. Press Q or Escape to exit or use `--headless`.

## Optional project-class search

This mode uses text embeddings, not a filter on prompt-free predictions. Place both official files directly in `AutoAnnotationModels/`. Downloads are manual and inference uses local assets only.

| Official Ultralytics v8.4.0 asset | Bytes | SHA-256 |
| --- | ---: | --- |
| [yoloe-26m-seg.pt](https://github.com/ultralytics/assets/releases/download/v8.4.0/yoloe-26m-seg.pt) | 70443185 | `585f5ec9028fd358035da8d860c27c56be285a795cba2076fba536a4391c2c83` |
| [mobileclip2_b.ts](https://github.com/ultralytics/assets/releases/download/v8.4.0/mobileclip2_b.ts) | 253794476 | `35d7f213e4d75f38514e4656ad3cb91158bd33e3805d8ac349f23b186f66982f` |

The text encoder is [Apple MobileCLIP 2](https://github.com/apple/ml-mobileclip). Install the [Ultralytics fork of OpenAI CLIP](https://github.com/ultralytics/CLIP) in the application environment for tokenization. Check their respective licenses before redistribution.

```sh
python -m pip install https://github.com/ultralytics/CLIP/archive/294e85f96fe82420faaf7bc07773efe869157ac2.zip
python -m app.cli auto-annotate projects/Demo --project-classes --prompt "1=person" --prompt "2=bus" --conf 0.5 --iou 0.45
```

CLI overrides use database class IDs (not export indices) and apply only to that run. Omit overrides to use saved prompts or class names. Add `--image-id ID` for one eligible image.

## Development

[Desktop](app/gui/) calls [core](app/core/) through the same project and processing code used by the [CLI](app/cli.py). Keep model imports out of Qt. Training and inference run in separate processes. The optional [ROS2 bridge](app/ros/) uses system Python. See [storage](docs/storage.md) and [ROS2 setup and checks](docs/USER_GUIDE.md#optional-ros2-output).

With the test and vision extras installed, run from the repository root.

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\portable\python.exe -m pytest -q
```

On Ubuntu use `QT_QPA_PLATFORM=offscreen python -m pytest -q`. For isolated desktop testing set `VISION_STUDIO_SETTINGS_INI` to a fresh absolute temporary INI path in the launch process and open a disposable project. Offscreen tests do not establish native display, camera, GPU performance or ROS2 compatibility.

### Institutional logos

Open **About** on the start screen or at the bottom of the project sidebar. To supply official artwork, create `app/gui/logos/` and add `college.png` and `region.png` before packaging. Either file is optional. Use PNG images up to 4096 pixels per side with enough contrast on white. Transparent backgrounds are supported. Images fit a 136 × 80 display area without stretching. Missing or unreadable files show localized labels. Reopen About after replacing files in a source installation.

## Credits

Jam-Mr leads the project. OpenAI Codex contributed to implementation, testing and documentation.

Desktop design review used [Unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky (CC BY 4.0).

### Third-party models and credits

The following credits cover external research, software and model weights only. Vision Studio and the diploma have their own authorship.

- **Original YOLOE research.** Ao Wang, Lihao Liu, Hui Chen, Zijia Lin, Jungong Han and Guiguang Ding. [YOLOE: Real-Time Seeing Anything](https://arxiv.org/abs/2503.07465), ICCV 2025. [Original research repository](https://github.com/THU-MIG/yoloe).
- **YOLO26 research.** Glenn Jocher, Jing Qiu, Mengyu Liu, Shuai Lyu, Fatih Cagatay Akyon and Muhammet Esat Kalfaoglu. [Ultralytics YOLO26: Unified Real-Time End-to-End Vision Models](https://arxiv.org/abs/2606.03748), arXiv:2606.03748, 2026.
- **Implementation and checkpoint publisher.** [Ultralytics YOLOE documentation](https://docs.ultralytics.com/models/yoloe/) and [official checkpoint download (binary)](https://github.com/ultralytics/assets/releases/download/v8.4.0/yoloe-26m-seg-pf.pt).

The optional local checkpoint `AutoAnnotationModels/yoloe-26m-seg-pf.pt` is **experimental**. This project pins **Ultralytics 8.4.260**. Keep the original filename. Open **Annotation → Auto-annotate → Available models** and select the checkpoint. Project runs appear first. Incomplete `.download` files are ignored. Vision Studio does not fetch the weights.

The prompt-free YOLOE loader uses the checkpoint’s built-in vocabulary. Only bounding boxes, class names and scores enter review. Masks are not imported. High-confidence predictions can still be wrong. Prefer a validated project model for known classes. Review each box and class before accepting. Predictions remain pending until an explicit review action or manual edit. Do not rely on confidence alone.

Ultralytics lists [AGPL-3.0 and Enterprise licensing options](https://www.ultralytics.com/license). Third-party models and libraries retain their own license terms. Review the applicable terms and obligations before distributing the application or model files. This attribution does not change Vision Studio's license or certify compliance.
