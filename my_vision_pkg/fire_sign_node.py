"""Publish classified fire sign detections in source image coordinates."""

from vision_msgs.msg import Detection2D, Detection2DArray, ObjectHypothesisWithPose

from .model_wrapper import FireModel
from .node_common import ImageNode, run


class FireSignNode(ImageNode):
    def __init__(self):
        super().__init__('fire_sign_node', Detection2DArray, '/fire_signs')
        self.model = FireModel(
            self.model_path, self.get_logger(),
            self.declare_parameter('confidence_threshold', 0.25).value,
            self.declare_parameter('nms_threshold', 0.45).value,
            allow_mock=self.allow_mock,
        )

    def infer(self, frame, header):
        return detection_array(self.model.predict(frame), header)


def detection_array(predictions, header):
    result = Detection2DArray(header=header)
    for label, score, (x1, y1, x2, y2) in predictions:
        detection = Detection2D(header=header)
        bbox = detection.bbox
        bbox.center.position.x = (x1 + x2) / 2
        bbox.center.position.y = (y1 + y2) / 2
        bbox.size_x = float(x2 - x1)
        bbox.size_y = float(y2 - y1)
        hypothesis = ObjectHypothesisWithPose()
        hypothesis.hypothesis.class_id = label
        hypothesis.hypothesis.score = score
        detection.results.append(hypothesis)
        result.detections.append(detection)
    return result


def main(args=None):
    run(FireSignNode, args)
