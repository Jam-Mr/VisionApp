"""Launch training outside the caller's process."""
import os
import subprocess
import sys


def start_training(project, dataset, model, epochs, batch, workers, device, imgsz):
    if not dataset.is_file():
        raise ValueError(f"Missing dataset: {dataset}")
    if min(epochs, batch, imgsz) < 1 or workers < 0:
        raise ValueError("Invalid training parameters")
    env = os.environ.copy()
    env.setdefault("YOLO_CONFIG_DIR", str(project.root / "runs" / ".config"))
    return subprocess.Popen([
        sys.executable, "-m", "app.core.train_worker", str(project.root), str(dataset.resolve()),
        model, str(epochs), str(batch), str(workers), device, str(imgsz)
    ], env=env)
