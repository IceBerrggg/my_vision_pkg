"""Publish a moving door and color-coded signs without camera hardware."""

from array import array

from rclpy.node import Node
from sensor_msgs.msg import Image

from .node_common import run
from .scene import render


class MockImagePublisher(Node):
    def __init__(self):
        super().__init__('mock_image_publisher')
        topic = self.declare_parameter('image_topic', '/camera/image_raw').value
        hz = self.declare_parameter('publish_hz', 10.0).value
        self.period = self.declare_parameter('frames_per_scene', 30).value
        self.frame_id = self.declare_parameter('frame_id', 'mock_camera').value
        if hz <= 0 or self.period < 1:
            raise ValueError('publish_hz and frames_per_scene must be positive')
        self.publisher = self.create_publisher(Image, topic, 1)
        self.index = 0
        self.timer = self.create_timer(1 / hz, self.publish_frame)
        self.get_logger().info(f'Mock camera publishing on {topic} at {hz} Hz')

    def publish_frame(self):
        if self.index % self.period == 0:
            frame = render(self.index // self.period)
            h, w = frame.shape[:2]
            self.image = Image(height=h, width=w, encoding='bgr8', step=w*3)
            self.image.header.frame_id = self.frame_id
            self.image.data = array('B', frame.tobytes())
        self.image.header.stamp = self.get_clock().now().to_msg()
        self.publisher.publish(self.image)
        self.index += 1


def main(args=None):
    run(MockImagePublisher, args)
