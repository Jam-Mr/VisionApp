"""Observe vision output without a physical robot or application dependencies."""


def main():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image
    from std_msgs.msg import String
    from vision_msgs.msg import Detection2DArray

    rclpy.init()
    node = rclpy.create_node("fake_robot")
    log = node.get_logger()
    node.create_subscription(Detection2DArray, "/vision/detections",
                             lambda msg: log.info(f"Objects: {len(msg.detections)}"),
                             qos_profile_sensor_data)
    node.create_subscription(String, "/vision/status", lambda msg: log.info(msg.data), 1)
    for topic in ("/vision/image_raw", "/vision/image_annotated"):
        node.create_subscription(Image, topic,
                                 lambda msg, name=topic: log.info(f"{name}: {msg.width}x{msg.height}"),
                                 qos_profile_sensor_data)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
