"""Stream local inference results to the caller."""
import os
from pathlib import Path


def detect(project, source, weights, confidence=0.25, iou=0.7):
    if not Path(weights).is_file():
        raise ValueError(f"Missing weights: {weights}")
    if not 0 <= confidence <= 1 or not 0 <= iou <= 1:
        raise ValueError("Confidence and IoU must be between zero and one")
    os.environ.setdefault("YOLO_CONFIG_DIR", str(project.root / "runs" / ".config"))
    from ultralytics import YOLO

    yield from YOLO(str(weights)).predict(source=source, stream=True, conf=confidence,
                                          iou=iou, verbose=False)
