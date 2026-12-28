"""Minimal consumer of both outputs. Only report fresh data, never drive hardware."""
import json
import math
import time

from rclpy.node import Node
from std_msgs.msg import String
from vision_msgs.msg import Detection2DArray

from .icons import GROUPS
from .node_common import run
from .scene import DOORS


def parse_door(msg):
    data = json.loads(msg.data)
    if not isinstance(data, dict) or data.get('state') not in DOORS:
        raise ValueError('unknown door state')
    score = float(data['confidence'])
    if not 0 <= score <= 1:
        raise ValueError('invalid confidence')
    return data['state'], score, data['stamp']


def parse_signs(msg):
    result = []
    for detection in msg.detections:
        if not detection.results:
            continue
        best = max(detection.results, key=lambda r: r.hypothesis.score).hypothesis
        box = detection.bbox
        result.append({
            'label': best.class_id, 'score': best.score,
            'cx': box.center.position.x, 'cy': box.center.position.y,
            'width': box.size_x, 'height': box.size_y,
        })
    return result


class VisionReader(Node):
    """Subclass on_door/on_signs or use latest() after spinning the node."""

    def __init__(self):
        super().__init__('vision_reader')
        door = self.declare_parameter('door_topic', '/door_state').value
        signs = self.declare_parameter('fire_topic', '/fire_signs').value
        self.timeout = self.declare_parameter('timeout_sec', 2.0).value
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError('timeout_sec must be positive')
        icons = self.declare_parameter('icon_topic', '/fire_icons').value
        self.icons = None
        self.icon_time = float('-inf')
        self.create_subscription(Detection2DArray, icons, self.on_icons, 1)
        self.door = self.signs = None
        self.door_time = self.sign_time = float('-inf')
        self.create_subscription(String, door, self.on_door, 1)
        self.create_subscription(Detection2DArray, signs, self.on_signs, 1)

    def on_door(self, msg):
        try:
            self.door = parse_door(msg)
        except (KeyError, ValueError, TypeError) as exc:
            self.door = None
            self.get_logger().warning(f'Invalid door message: {exc}')
            return
        self.door_time = time.monotonic()

    def on_signs(self, msg):
        self.signs = parse_signs(msg)
        self.sign_time = time.monotonic()

    def on_icons(self, msg):
        self.icons = parse_signs(msg)
        for item in self.icons:
            item['group'] = GROUPS.get(item['label'], 'unknown')
        self.icon_time = time.monotonic()

    def latest_icons(self):
        return self.icons if time.monotonic() - self.icon_time < self.timeout else None

    def latest(self):
        now = time.monotonic()
        door = self.door if now - self.door_time < self.timeout else None
        signs = self.signs if now - self.sign_time < self.timeout else None
        return door, signs

    def report(self):
        door, signs = self.latest()
        state = 'waiting/stale' if door is None else f'{door[0]} ({door[1]:.3f})'
        targets = 'waiting/stale' if signs is None else ', '.join(
            f"{s['label']} ({s['score']:.3f}) @ ({s['cx']:.0f},{s['cy']:.0f})"
            for s in signs) or '[]'
        icons = self.latest_icons()
        extra = ''
        if self.icons is not None:
            extra = '  icons=' + ('stale' if icons is None else ', '.join(
                f"{s['group']}/{s['label']} ({s['score']:.3f})" for s in icons) or '[]')
        self.get_logger().info(f'door={state}  signs={targets}{extra}')


def main(args=None):
    def create_reader():
        reader = VisionReader()
        reader.create_timer(1.0, reader.report)
        return reader
    run(create_reader, args)
