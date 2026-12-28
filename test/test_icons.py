import logging
from pathlib import Path

import pytest

cv2 = pytest.importorskip('cv2')
np = pytest.importorskip('numpy')
pytest.importorskip('onnxruntime')
from my_vision_pkg.icons import IconModel, LABELS

ROOT = Path(__file__).resolve().parents[1]


def test_icon_reference_and_localization():
    model = IconModel(ROOT/'models/icons.onnx', logging.getLogger('icons'))
    icons = sorted((ROOT/'training/icons').glob('*.png'))
    assert len(icons) == 8
    for p in icons:
        image = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
        panel = cv2.resize(image, (92, 96))
        frame = np.full((240, 320, 3), 214, np.uint8)
        frame[64:160, 80:172] = panel
        found = model.predict(frame)
        assert len(found) == 1
        label, score, box = found[0]
        assert label == LABELS[int(p.stem[2:4])-1] and score >= .85
        assert np.allclose(box, [80, 64, 172, 160], atol=4)
    assert model.predict(np.zeros_like(frame)) == []
    assert model.predict(np.full_like(frame, (0, 0, 205))) == []


def test_icon_message():
    rclpy = pytest.importorskip('rclpy')
    from std_msgs.msg import Header
    from my_vision_pkg.fire_sign_node import detection_array
    from my_vision_pkg.vision_reader import VisionReader
    rclpy.init(args=[])
    reader = VisionReader()
    try:
        reader.on_icons(detection_array([('slide_door', .96, (3., 5., 7., 9.))], Header()))
        assert reader.latest_icons()[0]['group'] == 'evacuation'
        assert reader.latest() == (None, None)
        reader.icon_time -= 3
        assert reader.latest_icons() is None
    finally:
        reader.destroy_node()
        rclpy.shutdown()
