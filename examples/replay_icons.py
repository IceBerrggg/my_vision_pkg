"""Publish reference pictograms to the D435 RGB input for ROS integration tests."""
from array import array
from pathlib import Path

import cv2
import numpy as np
from rclpy.node import Node
from sensor_msgs.msg import Image
from my_vision_pkg.node_common import run


class Replay(Node):
    def __init__(self):
        super().__init__('icon_replay')
        topic = self.declare_parameter('image_topic', '/camera/camera/color/image_raw').value
        self.pub = self.create_publisher(Image, topic, 1)
        self.files = sorted((Path(__file__).resolve().parents[1]/'training/icons').glob('*.png'))
        self.index = 0
        self.create_timer(.2, self.tick)

    def tick(self):
        frame = np.full((480, 640, 3), 200, np.uint8)
        for i in range(2):
            file = self.files[(self.index//10 + 4*i) % 8]
            icon = cv2.imdecode(np.fromfile(file, np.uint8), cv2.IMREAD_COLOR)
            x = 65 + 320*i
            frame[120:288, x:x+168] = cv2.resize(icon, (168, 168))
        msg = Image(height=480, width=640, encoding='rgb8', step=1920)
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'reference_replay'
        msg.data = array('B', frame[:, :, ::-1].tobytes())
        self.pub.publish(msg)
        self.index += 1


if __name__ == '__main__':
    run(Replay)
