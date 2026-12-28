from unittest.mock import Mock

import pytest

rclpy = pytest.importorskip('rclpy')
pytest.importorskip('cv2')
from std_msgs.msg import String
from vision_msgs.msg import Detection2DArray

from my_vision_pkg.door_state_node import DoorStateNode
from my_vision_pkg.fire_sign_node import FireSignNode
from my_vision_pkg.scene import render
from my_vision_pkg.usb_camera import UsbCamera
from my_vision_pkg.vision_reader import VisionReader


def test_camera_reader_and_disconnect(monkeypatch):
    rclpy.init(args=[])
    nodes = []
    try:
        camera = Mock()
        camera.read.side_effect = [(False, None), (True, render(3))]
        monkeypatch.setattr('cv2.VideoCapture', lambda _: camera)
        for cls in (UsbCamera, DoorStateNode, FireSignNode, VisionReader):
            nodes.append(cls())
        source, door, fire, reader = nodes
        source.publisher = Mock()
        source.read_frame()
        camera.release.assert_called_once()
        source.publisher.publish.assert_not_called()
        source.retry_at = 0
        source.read_frame()
        msg = source.publisher.publish.call_args.args[0]
        assert msg.encoding == 'bgr8' and msg.step == 1920
        assert reader.latest() == (None, None)
        door.publisher = Mock()
        fire.publisher = Mock()
        for _ in range(4):
            door.limit.next_ns = 0
            door.on_image(msg)
        door.last_valid -= 3
        door.limit.next_ns = 0
        door.on_image(msg)
        door.publisher.publish.assert_not_called()
        for _ in range(4):
            door.limit.next_ns = 0
            door.on_image(msg)
        reader.on_door(door.publisher.publish.call_args.args[0])
        fire.on_image(msg)
        reader.on_signs(fire.publisher.publish.call_args.args[0])
        state, signs = reader.latest()
        assert state[0] == 'no_door'
        assert state[2]['sec'] == msg.header.stamp.sec
        assert signs[0]['label'] == 'alarm_button'
        assert signs[0]['cx'] == 500.0
        reader.on_signs(Detection2DArray())
        assert reader.latest()[1] == []
        reader.sign_time -= 3
        reader.door_time -= 3
        assert reader.latest() == (None, None)
        reader.on_door(String(data='invalid'))
        assert reader.latest()[0] is None
    finally:
        for node in nodes:
            node.destroy_node()
        rclpy.shutdown()
