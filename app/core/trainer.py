"""Shared training configuration and metrics for the CLI and desktop."""
import csv
import math
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def latest_dataset(project):
    candidates = (project.root / "datasets").rglob("data.yaml")
    return max((p for p in candidates if p.is_file()),
               key=lambda p: p.stat().st_mtime_ns, default=None)


def training_command(project, dataset, model, epochs, batch, workers, device, imgsz, patience=100):
    if not dataset.is_file():
        raise ValueError(f"Missing dataset: {dataset}")
    if min(epochs, batch, imgsz) < 1 or min(workers, patience) < 0 or not model.strip():
        raise ValueError("Check the model and training parameters.")
    directory = project.root / "runs" / datetime.now().strftime("train-%Y%m%d-%H%M%S-%f")
    env = os.environ.copy()
    env.setdefault("YOLO_CONFIG_DIR", str(directory.parent / ".config"))
    env["PYTHONIOENCODING"] = "utf-8"
    # Keep the flag outside the run so stopping during model setup never
    # creates a directory that Ultralytics would then rename.
    env["VISION_STOP_FILE"] = str(directory.with_suffix(".stop"))
    args = [sys.executable, "-u", "-X", "utf8", "-m", "app.core.train_worker",
            str(directory), str(dataset.resolve()), model.strip(), str(epochs), str(batch),
            str(workers), device, str(imgsz), str(patience)]
    return directory, args, env


def start_training(project, dataset, model, epochs, batch, workers, device, imgsz, patience=100):
    _, args, env = training_command(project, dataset, model, epochs, batch, workers,
                                    device, imgsz, patience)
    return subprocess.Popen(args, env=env)


def run_file(directory, name):
    """Only read regular artifacts inside the selected run."""
    path = directory / name
    try:
        if path.is_file() and path.resolve().is_relative_to(directory.resolve()):
            return path
    except (OSError, RuntimeError):
        return None


def saved_runs(project):
    root = project.root / "runs"
    entries = []
    try:
        if root.resolve() != project.root.resolve() / "runs":
            return []
        for directory in root.glob("train*"):
            try:
                if not directory.is_dir() or directory.resolve().parent != root.resolve():
                    continue
                artifact = (run_file(directory, "results.csv")
                            or run_file(directory, "weights/best.pt"))
                if artifact:
                    entries.append((artifact.stat().st_mtime_ns, directory))
            except (OSError, RuntimeError):
                continue
    except (OSError, RuntimeError):
        pass
    return [directory for _, directory in sorted(entries, reverse=True)]


def saved_results(directory):
    """Read a bounded snapshot. Epoch counts cannot establish process exit status."""
    target = None
    args = run_file(directory, "args.yaml")
    if args:
        try:
            with args.open(encoding="utf-8") as stream:
                match = re.search(r"^epochs: *([1-9]\d{0,5}) *$", stream.read(65536), re.M)
                if match:
                    target = int(match[1])
        except (OSError, UnicodeError):
            pass
    path = run_file(directory, "results.csv")
    if path:
        try:
            if path.stat().st_size <= 8 * 1024 * 1024:
                return target, metrics(directory, snapshot=True)
        except OSError:
            pass
    return target, []


def metrics(directory, *, snapshot=False):
    """Return complete epoch, box loss and mAP50-95 samples during live CSV writes."""
    samples = []
    try:
        with (Path(directory) / "results.csv").open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream, skipinitialspace=True):
                try:
                    epoch = int(row["epoch"])
                    loss = float(row["train/box_loss"])
                    score = float(row["metrics/mAP50-95(B)"])
                except (KeyError, TypeError, ValueError):
                    continue
                if snapshot and (not 1 <= epoch <= 999999 or not 0 <= score <= 1
                                 or not 0 <= loss < 1e10 or None in row.values()
                                 or (samples and epoch <= samples[-1][0])):
                    continue
                if math.isfinite(loss) and math.isfinite(score):
                    sample = (epoch, loss, score)
                    if snapshot:
                        extra = []
                        for key in ("metrics/precision(B)", "metrics/recall(B)", "metrics/mAP50(B)"):
                            try:
                                value = float(row[key])
                            except (KeyError, TypeError, ValueError):
                                value = math.nan
                            extra.append(value if 0 <= value <= 1 else None)
                        sample += tuple(extra)
                    samples.append(sample)
    except (OSError, UnicodeError, csv.Error):
        pass
    return samples
