"""Run directly with ROS2 system Python. No application imports."""
import json
import sys
from threading import Event, Thread
from time import monotonic
from uuid import uuid4


def packets(pipe):
    while line := pipe.readline():
        info = json.loads(line)
        h, w, channels = info["shape"]
        size = h * w * 3
        if channels != 3 or min(h, w) <= 0 or info["lengths"] != [size, size]:
            raise ValueError("Expected two equally sized BGR8 images")
        frames = [pipe.read(size), pipe.read(size)]
        if any(len(frame) != size for frame in frames):
            raise EOFError("Incomplete ROS2 image packet")
        yield info, frames


def detection_array(items, header, msg):
    array = msg.Detection2DArray(header=header)
    for item in items:
        detection = msg.Detection2D(header=header)
        box = detection.bbox
        center = getattr(box.center, "position", box.center)
        x1, y1, x2, y2 = map(float, item["bbox"])
        center.x, center.y = (x1 + x2) / 2, (y1 + y2) / 2
        box.size_x, box.size_y = x2 - x1, y2 - y1
        result = msg.ObjectHypothesisWithPose()
        result.hypothesis.class_id = item["class"]
        result.hypothesis.score = float(item["conf"])
        detection.results.append(result)
        array.detections.append(detection)
    return array


def main(config):
    import numpy as np
    import rclpy
    from cv_bridge import CvBridge
    from rclpy.qos import QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import Image
    from std_msgs.msg import Header, String
    import vision_msgs.msg as msg

    rclpy.init(args=[])
    node = rclpy.create_node("vision_studio")
    bridge = CvBridge()
    topics = config["topics"]

    def publisher(key, kind, reliable=True):
        policy = ReliabilityPolicy.RELIABLE if reliable else ReliabilityPolicy.BEST_EFFORT
        return node.create_publisher(kind, topics[key], QoSProfile(depth=1, reliability=policy))

    detections = publisher("detections", msg.Detection2DArray, config["detections_reliable"])
    extra = publisher("detections_json", String, config["detections_reliable"]) if config["publish_json"] else None
    images = [publisher(key, Image, config["images_reliable"])
              for key in ("image_raw", "image_annotated")]
    status = publisher("status", String)
    state = dict(session_id=uuid4().hex, protocol_version=1, fps=0, latency_ms=0, state="starting")
    stopped = Event()
    last_frame = None

    def heartbeat():
        counter = 0
        try:
            while not stopped.wait(0.1):
                counter += 1
                snapshot = dict(state, heartbeat=counter)
                if last_frame is not None and monotonic() - last_frame > 1:
                    snapshot.update(state="waiting_for_frame", fps=0)
                status.publish(String(data=json.dumps(snapshot)))
        except Exception:
            import traceback
            import os
            traceback.print_exc()
            os._exit(1)

    worker = Thread(target=heartbeat)
    worker.start()
    try:
        print("READY", flush=True)
        for info, frames in packets(sys.stdin.buffer):
            header = Header(frame_id="camera")
            header.stamp.sec, header.stamp.nanosec = divmod(info["timestamp"], 10**9)
            items = info["detections"]
            detections.publish(detection_array(items, header, msg))
            if extra:
                extra.publish(String(data=json.dumps(items)))
            for pub, data in zip(images, frames):
                frame = np.frombuffer(data, dtype=np.uint8).reshape(info["shape"])
                image = bridge.cv2_to_imgmsg(frame, encoding="bgr8")
                image.header = header
                pub.publish(image)
            now = monotonic()
            state.update(fps=1 / (now - last_frame) if last_frame else 0,
                         latency_ms=info["latency_ms"], state="detecting")
            last_frame = now
    finally:
        stopped.set()
        worker.join()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main(json.loads(sys.argv[1]))
