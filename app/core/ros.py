"""Optional bounded output to the system ROS2 interpreter."""
import json
import os
from pathlib import Path
from queue import Empty, Full, Queue
import shutil
import subprocess
import tempfile
from threading import Thread
from time import monotonic, time_ns


def ros2_available():
    return bool(os.getenv("ROS_DISTRO") or shutil.which("ros2"))


def defaults():
    return dict(domain=os.getenv("ROS_DOMAIN_ID", "0"), images_reliable=False,
                detections_reliable=True, publish_json=True,
                topics={key: "/vision/" + key for key in
                        ("detections", "detections_json", "image_raw", "image_annotated", "status")})


class BridgeError(RuntimeError):
    pass


class RosSink:
    def __init__(self, config):
        self.config = config
        self.pending = Queue(maxsize=1)
        self.error = None

    def __enter__(self):
        script = Path(__file__).resolve().parents[1] / "ros" / "ros_bridge.py"
        python = os.getenv("VISION_ROS_PYTHON") or shutil.which("python3", path=os.defpath) or "python3"
        self.log = tempfile.TemporaryFile()
        try:
            self.proc = subprocess.Popen(
                [python, "-u", str(script), json.dumps(self.config)],
                env=dict(os.environ, ROS_DOMAIN_ID=str(self.config["domain"])),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log)
        except OSError as exc:
            self.log.close()
            raise BridgeError(f"Cannot start ROS2 Python: {exc}") from exc
        ready = Queue()
        Thread(target=lambda: ready.put(self.proc.stdout.readline()), daemon=True).start()
        try:
            if ready.get(timeout=12).strip() == b"READY":
                self.writer = Thread(target=self._write, daemon=True)
                self.writer.start()
                return self
        except Empty:
            pass
        self._finish("ROS2 bridge did not become ready")

    def _write(self):
        try:
            with self.proc.stdin as pipe:
                while (packet := self.pending.get()) is not None:
                    for block in packet:
                        pipe.write(block)
                    pipe.flush()
        except OSError as exc:
            self.error = exc

    def _replace(self, packet):
        try:
            self.pending.get_nowait()
        except Empty:
            pass
        self.pending.put_nowait(packet)

    def publish(self, result, annotated, started):
        if self.error or self.proc.poll() is not None:
            raise BridgeError("ROS2 bridge disconnected")
        boxes = result.boxes
        detections = [{"class": result.names[int(cls)], "conf": score, "bbox": xy}
                      for cls, score, xy in zip(boxes.cls.tolist(), boxes.conf.tolist(),
                                                boxes.xyxy.tolist())]
        raw = result.orig_img
        elapsed = monotonic() - started
        header = dict(timestamp=time_ns() - int(elapsed * 1e9), shape=raw.shape, detections=detections,
                      latency_ms=elapsed * 1000,
                      lengths=[raw.nbytes, annotated.nbytes])
        self._replace((json.dumps(header).encode() + b"\n", raw.tobytes(), annotated.tobytes()))

    def _finish(self, reason=None):
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
            reason = reason or "ROS2 bridge timed out"
        self.proc.stdout.close()
        self.proc.stdin.close()
        with self.log as log:
            if reason or self.proc.returncode or self.error:
                log.seek(0)
                detail = log.read().decode(errors="replace").strip()
                raise BridgeError(detail[-1500:] or reason or str(self.error or "ROS2 bridge failed"))

    def __exit__(self, *args):
        try:
            self.pending.put(None, timeout=1)
        except Full:
            self._replace(None)
        self.writer.join(1)
        self._finish()
