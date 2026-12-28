"""Read a local OpenCV camera and publish uncompressed ROS images."""
from array import array
import time

import cv2
from rclpy.node import Node
from sensor_msgs.msg import Image

from .node_common import run


class UsbCamera(Node):
    def __init__(self):
        super().__init__('usb_camera')
        self.index = self.declare_parameter('camera_index', 0).value
        self.frame_id = self.declare_parameter('frame_id', 'usb_camera').value
        topic = self.declare_parameter('image_topic', '/camera/image_raw').value
        hz = self.declare_parameter('publish_hz', 15.0).value
        if hz <= 0 or self.index < 0:
            raise ValueError('Expected positive publish_hz and non-negative camera_index')
        self.publisher = self.create_publisher(Image, topic, 1)
        self.capture = None
        self.retry_at = 0.0
        self.timer = self.create_timer(1.0 / hz, self.read_frame)

    def close_camera(self):
        if self.capture is not None:
            self.capture.release()
            self.capture = None

    def read_frame(self):
        if time.monotonic() < self.retry_at:
            return
        try:
            if self.capture is None:
                self.capture = cv2.VideoCapture(self.index)
                if not self.capture.isOpened():
                    raise OSError('device unavailable or already in use')
                self.get_logger().info(f'Camera {self.index} -> {self.publisher.topic_name}')
            ok, frame = self.capture.read()
            if not ok or frame is None:
                raise OSError('empty frame')
            if frame.ndim != 3 or frame.shape[2] != 3 or frame.dtype.name != 'uint8':
                raise ValueError('expected an 8-bit BGR frame')
            h, w = frame.shape[:2]
            msg = Image(height=h, width=w, encoding='bgr8', step=w*3)
            msg.header.stamp = self.get_clock().now().to_msg()
            msg.header.frame_id = self.frame_id
            msg.data = array('B', frame.tobytes())
            self.publisher.publish(msg)
        except (cv2.error, OSError, ValueError) as exc:
            self.close_camera()
            self.retry_at = time.monotonic() + 2
            self.get_logger().error(f'Camera {self.index}: {exc}. Retrying in 2 seconds.')

    def destroy_node(self):
        self.close_camera()
        return super().destroy_node()


def main(args=None):
    run(UsbCamera, args)
