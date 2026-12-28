"""Additional six pictograms, independent of the original five-class YOLO detector."""
from vision_msgs.msg import Detection2DArray

from .fire_sign_node import detection_array
from .icons import IconModel
from .model_wrapper import RateLimit
from .node_common import ImageNode, run


class IconNode(ImageNode):
    def __init__(self):
        super().__init__('icon_node', Detection2DArray, '/fire_icons')
        self.allow_mock = False
        self.limit = RateLimit(self.declare_parameter('max_hz', 8.0).value)
        self.model = IconModel(
            self.model_path, self.get_logger(),
            self.declare_parameter('confidence_threshold', .85).value,
            self.declare_parameter('min_side', 24).value,
            self.declare_parameter('max_regions', 12).value,
            self.declare_parameter('nms_threshold', .35).value)

    def infer(self, frame, header):
        return detection_array(self.model.predict(frame), header)


def main(args=None):
    run(IconNode, args)
