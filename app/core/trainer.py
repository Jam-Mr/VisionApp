"""Shared training configuration and metrics for the CLI and desktop."""
import csv
import math
import os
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
    args = [sys.executable, "-u", "-X", "utf8", "-m", "app.core.train_worker",
            str(directory), str(dataset.resolve()), model.strip(), str(epochs), str(batch),
            str(workers), device, str(imgsz), str(patience)]
    return directory, args, env


def start_training(project, dataset, model, epochs, batch, workers, device, imgsz, patience=100):
    _, args, env = training_command(project, dataset, model, epochs, batch, workers,
                                    device, imgsz, patience)
    return subprocess.Popen(args, env=env)


def metrics(directory):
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
                if math.isfinite(loss) and math.isfinite(score):
                    samples.append((epoch, loss, score))
    except OSError:
        pass
    return samples
