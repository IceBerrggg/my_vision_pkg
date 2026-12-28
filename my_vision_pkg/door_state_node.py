"""Publish the voted door state with the latest image timestamp."""

import json

from std_msgs.msg import String

from .model_wrapper import DoorModel, DoorVote, RateLimit
from .node_common import ImageNode, run


class DoorStateNode(ImageNode):
    def __init__(self):
        super().__init__('door_state_node', String, '/door_state')
        self.limit = RateLimit(self.declare_parameter('max_hz', 10.0).value)
        self.vote = DoorVote(self.declare_parameter('vote_window', 5).value)
        self.model = DoorModel(self.model_path, self.get_logger(), allow_mock=self.allow_mock)

    def infer(self, frame, header):
        result = self.vote.add(*self.model.predict(frame))
        if result is None:
            return None
        state, confidence = result
        return String(data=json.dumps({
            'state': state,
            'confidence': round(confidence, 6),
            'stamp': {'sec': header.stamp.sec, 'nanosec': header.stamp.nanosec},
        }))


def main(args=None):
    run(DoorStateNode, args)
