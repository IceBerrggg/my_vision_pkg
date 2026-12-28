"""Image transport and lifecycle shared by both inference nodes."""

import time
from pathlib import Path

import numpy as np
from ament_index_python.packages import get_package_share_directory
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image


def to_bgr(msg):
    channels = {'bgr8': 3, 'rgb8': 3, 'mono8': 1}.get(msg.encoding)
    if channels is None:
        raise ValueError(f'Unsupported image encoding {msg.encoding}')
    h, w = msg.height, msg.width
    if not h or not w or msg.step < w * channels or len(msg.data) != h * msg.step:
        raise ValueError('Invalid image dimensions or row stride')
    rows = np.frombuffer(msg.data, np.uint8).reshape(h, msg.step)
    pixels = rows[:, :w * channels].reshape(h, w, channels)
    if channels == 1:
        return pixels.repeat(3, axis=2)
    if msg.encoding == 'rgb8':
        return np.ascontiguousarray(pixels[:, :, ::-1])
    return pixels


class ImageNode(Node):
    def __init__(self, name, msg_type, output):
        super().__init__(name)
        topic = self.declare_parameter('image_topic', '/camera/image_raw').value
        output = self.declare_parameter('output_topic', output).value
        self.model_path = self.declare_parameter('model_path', '').value
        if self.model_path.startswith('package://my_vision_pkg/'):
            self.model_path = str(Path(get_package_share_directory('my_vision_pkg')) /
                                  self.model_path.removeprefix('package://my_vision_pkg/'))
        self.allow_mock = self.declare_parameter('allow_mock', True).value
        self.limit = None
        self.last_error = float('-inf')
        self.publisher = self.create_publisher(msg_type, output, 10)
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.subscription = self.create_subscription(Image, topic, self.on_image, qos)
        self.get_logger().info(f'{topic} -> {output}')

    def on_image(self, msg):
        if not self.allow_mock and self.model.net is None:
            return
        if self.limit is not None and not self.limit.accept(time.monotonic_ns()):
            return
        try:
            result = self.infer(to_bgr(msg), msg.header)
            if result is not None:
                self.publisher.publish(result)
        except Exception as exc:
            now = time.monotonic()
            if now - self.last_error >= 5:
                self.get_logger().error(f'Skipping frame ({type(exc).__name__}): {exc}')
                self.last_error = now


def run(node_class, args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = node_class()
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()
