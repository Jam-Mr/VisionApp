import io
import json
import subprocess
import sys
from time import monotonic
from types import SimpleNamespace as Record

import numpy as np
import pytest

from app.core.ros import BridgeError, RosSink, defaults, ros2_available
from app.ros.ros_bridge import detection_array, packets


def test_availability(monkeypatch):
    monkeypatch.delenv("ROS_DISTRO", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert not ros2_available()
    monkeypatch.setenv("ROS_DISTRO", "jazzy")
    assert ros2_available()


@pytest.mark.parametrize("nested", [True, False])
def test_message_fields(nested):
    point = Record()
    center = Record(position=point) if nested else point
    msg = Record(Detection2DArray=lambda header: Record(header=header, detections=[]),
                 Detection2D=lambda header: Record(header=header, bbox=Record(center=center), results=[]),
                 ObjectHypothesisWithPose=lambda: Record(hypothesis=Record()))
    header = object()
    assert detection_array([], header, msg).detections == []
    array = detection_array([dict(bbox=[1, 2, 11, 22], conf=0.75, **{"class": "cup"})], header, msg)
    item, = array.detections
    assert array.header is item.header is header
    assert (point.x, point.y, item.bbox.size_x, item.bbox.size_y) == (6, 12, 10, 20)
    assert vars(item.results[0].hypothesis) == {"class_id": "cup", "score": 0.75}


def test_truncated_frame():
    with pytest.raises(EOFError):
        list(packets(io.BytesIO(b'{"shape":[1,1,3],"lengths":[3,3]}\nabc')))


def test_publishers(monkeypatch):
    from app.ros.ros_bridge import main

    output = {}
    policies = {}

    def publisher(kind, topic, qos):
        policies[topic] = qos.reliability
        return Record(publish=lambda data: output.update({topic: data}))

    node = Record(create_publisher=publisher, destroy_node=lambda: None)
    vision = Record(Detection2DArray=lambda header: Record(header=header, detections=[]))
    modules = {
        "rclpy": Record(init=lambda args: None, create_node=lambda name: node, shutdown=lambda: None),
        "rclpy.qos": Record(QoSProfile=Record, ReliabilityPolicy=Record(RELIABLE=1, BEST_EFFORT=0)),
        "cv_bridge": Record(CvBridge=lambda: Record(cv2_to_imgmsg=lambda frame, encoding:
                                                   Record(frame=frame, encoding=encoding))),
        "sensor_msgs.msg": Record(Image=Record),
        "std_msgs.msg": Record(Header=lambda **kw: Record(stamp=Record(), **kw), String=Record),
        "vision_msgs": Record(msg=vision), "vision_msgs.msg": vision,
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    header = dict(shape=[1, 1, 3], lengths=[3, 3], timestamp=2000000001, detections=[], latency_ms=15)
    data = json.dumps(header).encode() + b"\nabcdef"
    monkeypatch.setattr(sys, "stdin", Record(buffer=io.BytesIO(data)))
    main(defaults())
    raw = output["/vision/image_raw"]
    annotated = output["/vision/image_annotated"]
    assert raw.header is annotated.header is output["/vision/detections"].header
    assert (raw.header.stamp.sec, raw.header.stamp.nanosec) == (2, 1)
    assert raw.frame.tobytes() == b"abc" and annotated.frame.tobytes() == b"def"
    assert output["/vision/detections_json"].data == "[]"
    assert policies["/vision/detections"] == 1 and policies["/vision/image_raw"] == 0


def substitute_bridge(monkeypatch, code):
    launch = subprocess.Popen

    def spawn(command, **kwargs):
        return launch([sys.executable, "-u", "-c", code, command[-1]], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", spawn)


def test_pipe_roundtrip(monkeypatch):
    substitute_bridge(monkeypatch, """
import os, sys
from app.ros.ros_bridge import packets
assert os.environ["ROS_DOMAIN_ID"] == "7"
print("READY")
packet, = packets(sys.stdin.buffer)
info, images = packet
assert info["detections"] == [{"class":"cup","conf":0.75,"bbox":[0,0,2,1]}]
assert images == [bytes(6), bytes([1])*6]
""")
    config = defaults()
    config["domain"] = "7"
    raw = np.zeros((1, 2, 3), np.uint8)
    result = Record(orig_img=raw, names={0: "cup"},
                    boxes=Record(cls=np.array([0]), conf=np.array([0.75]), xyxy=np.array([[0, 0, 2, 1]])))
    with RosSink(config) as sink:
        sink.publish(result, raw + 1, monotonic())
    assert sink.proc.returncode == 0


@pytest.mark.parametrize("ready", [False, True])
def test_bridge_failure(monkeypatch, ready):
    substitute_bridge(monkeypatch, ('print("READY")\n' if ready else '') +
                      'raise RuntimeError("missing ROS dependency")')
    with pytest.raises(BridgeError, match="missing ROS dependency"):
        with RosSink(defaults()):
            pass
