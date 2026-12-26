"""Stream local inference results to the caller."""
import os
from collections import deque
from contextlib import closing
from pathlib import Path
from threading import Condition, Event, Thread
from time import monotonic, sleep


YOLOE_CHECKPOINT = "yoloe-26m-seg-pf.pt"


def latest_weights(project):
    paths = (project.root / "runs").glob("train*/weights/best.pt")
    return max((p for p in paths if p.is_file()), key=lambda p: p.stat().st_mtime_ns, default=None)


def _model(project, weights, confidence, iou):
    if not Path(weights).is_file():
        raise ValueError(f"Missing weights: {weights}")
    if not 0 <= confidence <= 1 or not 0 <= iou <= 1:
        raise ValueError("Confidence and IoU must be between zero and one")
    os.environ.setdefault("YOLO_CONFIG_DIR", str(project.root / "runs" / ".config"))
    if Path(weights).name.lower() == YOLOE_CHECKPOINT:
        from ultralytics import YOLOE

        return YOLOE(str(weights))
    from ultralytics import YOLO

    return YOLO(str(weights))


def detect(project, source, weights, confidence=0.25, iou=0.7):
    model = _model(project, weights, confidence, iou)
    yield from model.predict(source=source, stream=True, conf=confidence, iou=iou, verbose=False)


def preview_frames(project, source, weights, confidence, iou, cancelled, ros=None):
    """Yield annotated BGR images and class counts with interruptible video pacing."""
    from contextlib import nullcontext
    from app.core.ros import RosSink

    with RosSink(ros) if ros else nullcontext() as sink:
        yield from _frames(project, source, weights, confidence, iou, cancelled, sink)


def _live_frames(capture, cancelled):
    """Drain camera buffers independently. Only the newest frame waits for inference."""
    available = Condition()
    latest = deque(maxlen=1)
    stop = Event()
    error = None

    def read():
        nonlocal error
        try:
            while not stop.is_set():
                ok, frame = capture.read()
                if not ok:
                    raise ValueError("No frame received. Check the source connection.")
                with available:
                    latest.append((monotonic(), frame))
                    available.notify()
        except Exception as exc:
            with available:
                error = exc
                available.notify()
        finally:
            capture.release()

    reader = Thread(target=read, name="LiveCapture", daemon=True)
    reader.start()
    try:
        while not cancelled():
            with available:
                if latest:
                    frame = latest.pop()
                elif error is not None:
                    raise error
                else:
                    available.wait(0.05)
                    continue
            yield frame
    finally:
        stop.set()
        reader.join(timeout=1)


def _video_frames(capture, cancelled):
    """Preserve every video frame, including the final one."""
    seen = False
    try:
        while not cancelled():
            started = monotonic()
            ok, frame = capture.read()
            if not ok:
                if not seen:
                    raise ValueError("No frame received. Check the source connection.")
                return
            seen = True
            yield started, frame
    finally:
        capture.release()


def _frames(project, source, weights, confidence, iou, cancelled, sink):
    import cv2

    model = _model(project, weights, confidence, iou)
    if cancelled():
        return
    stream = isinstance(source, str) and source.lower().startswith("rtsp://")
    live = stream or isinstance(source, int)
    if stream:
        capture = cv2.VideoCapture(source, cv2.CAP_FFMPEG, [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 3000])
    else:
        capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        capture.release()
        raise ValueError("Cannot open the source. Check the video, camera or stream.")
    rate = 0 if live else capture.get(cv2.CAP_PROP_FPS)
    period = 1 / rate if 0 < rate <= 240 else 0
    frames = _live_frames if live else _video_frames
    with closing(frames(capture, cancelled)) as source_frames:
        for started, frame in source_frames:
            if cancelled():
                break
            result = model.predict(frame, conf=confidence, iou=iou, verbose=False)[0]
            counts = {}
            for key in result.boxes.cls.tolist():
                name = result.names[int(key)]
                counts[name] = counts.get(name, 0) + 1
            if cancelled():
                break
            annotated = result.plot()
            if sink:
                sink.publish(result, annotated, started)
            yield annotated, counts
            while not cancelled():
                remaining = period - (monotonic() - started)
                if remaining <= 0:
                    break
                sleep(min(remaining, 0.02))
