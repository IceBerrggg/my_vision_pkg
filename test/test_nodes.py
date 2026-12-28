import json
from unittest.mock import Mock

import pytest

rclpy = pytest.importorskip('rclpy')
from sensor_msgs.msg import Image

from my_vision_pkg.door_state_node import DoorStateNode
from my_vision_pkg.fire_sign_node import FireSignNode
from my_vision_pkg.node_common import to_bgr
from my_vision_pkg.scene import render


def test_rgb_row_padding():
    msg = Image(height=2, width=1, step=4, encoding='rgb8', data=[1, 2, 3, 0, 4, 5, 6, 0])
    assert to_bgr(msg).tolist() == [[[3, 2, 1]], [[6, 5, 4]]]


def test_ros_callbacks_and_recovery(monkeypatch):
    rclpy.init(args=[])
    nodes = []
    try:
        frame = render(2)
        msg = Image(height=360, width=640, step=1920, encoding='bgr8')
        msg.header.stamp.sec = 123
        msg.data = frame.tobytes()
        door = DoorStateNode()
        nodes.append(door)
        fire = FireSignNode()
        nodes.append(fire)
        for node in nodes:
            node.publisher = Mock()
            with monkeypatch.context() as m:
                m.setattr(node.model, 'predict', Mock(side_effect=RuntimeError('bad frame')))
                node.on_image(msg)
                node.publisher.publish.assert_not_called()
        for _ in range(5):
            door.limit.next_ns = 0
            door.on_image(msg)
        door.publisher.publish.assert_called_once()
        state = json.loads(door.publisher.publish.call_args.args[0].data)
        assert state['state'] == 'open' and state['stamp']['sec'] == 123
        fire.on_image(msg)
        result = fire.publisher.publish.call_args.args[0]
        detection = result.detections[0]
        assert detection.header == result.header == msg.header
        assert detection.bbox.center.position.x == 500
        assert detection.results[0].hypothesis.class_id == 'exit_sign'
    finally:
        for node in nodes:
            node.destroy_node()
        rclpy.shutdown()
