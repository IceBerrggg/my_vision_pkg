import logging

import numpy as np
import pytest

from my_vision_pkg.model_wrapper import (
    DoorModel, DoorVote, FireModel, RateLimit, decode_yolo, postprocess,
)
from my_vision_pkg.scene import DOORS, SIGNS, render


def test_missing_and_invalid_weights(tmp_path, caplog):
    logger = logging.getLogger('model')
    door = DoorModel(str(tmp_path / 'absent.onnx'), logger)
    bad = tmp_path / 'invalid.onnx'
    bad.write_bytes(b'not an ONNX file')
    fire = FireModel(str(bad), logger)
    assert caplog.text.count('MOCK') == 2
    for index in range(20):
        frame = render(index)
        assert door.predict(frame)[0] == DOORS[index % 4]
        assert fire.predict(frame) == [(SIGNS[index % 5], 0.9, (440, 90, 560, 180))]
    assert FireModel('', logger, 0.91).predict(frame) == []


def test_sliding_majority_and_tie():
    vote = DoorVote()
    for state in ['open', 'closed', 'open', 'closed']:
        assert vote.add(state, 0.8) is None
    assert vote.add('semi-open', 0.7) == ('closed', 0.8)
    assert vote.add('closed', 0.5) == ('closed', pytest.approx(0.7))
    assert vote.add('open', 0.6) == ('open', pytest.approx(0.7))


def test_strict_mode_never_fakes_results():
    for cls in (DoorModel, FireModel):
        model = cls('', logging.getLogger('strict'), allow_mock=False)
        with pytest.raises(RuntimeError, match='mock is disabled'):
            model.predict(render(0))


def test_rate_limit():
    limit = RateLimit(50)
    assert limit.accept(0)
    assert not limit.accept(99_999_999)
    assert limit.accept(100_000_000)
    assert not limit.accept(100_000_001)
    assert RateLimit(5).interval == 200_000_000


def test_classwise_nms_and_threshold():
    box = (0, 0, 10, 10)
    best = ('exit_sign', 0.9, box)
    other = ('extinguisher', 0.25, box)
    candidates = [('exit_sign', 0.8, (1, 1, 11, 11)), best, other,
                  ('fire_hydrant', 0.24, box)]
    assert postprocess(candidates, 0.25, 0.45) == [best, other]
    assert len(postprocess(candidates, 0.25, 0.9)) == 3


@pytest.mark.parametrize('objectness', [[], [0.5]])
def test_yolo_and_letterbox(objectness):
    row = [320, 320, 160, 80] + objectness + [0, 0, 0.8, 0, 0]
    tensor = np.array([[row]])
    if not objectness:
        tensor = tensor.transpose(0, 2, 1)
    actual = decode_yolo(tensor, 1280, 720, 0.5, 0, 140, 0.25)
    assert actual == [('exit_sign', 0.4 if objectness else 0.8, (480, 280, 800, 440))]


def test_cpu_input_and_outputs(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, 'onnxruntime', None)
    cv2 = pytest.importorskip('cv2')
    from unittest.mock import Mock
    net = Mock()
    monkeypatch.setattr(cv2.dnn, 'readNetFromONNX', lambda _: net)
    logger = logging.getLogger('model')
    door = DoorModel(__file__, logger)
    net.forward.return_value = np.array([[0., 1., 2.]])
    with pytest.raises(ValueError, match='4 finite'):
        door.predict(render(0))
    net.forward.return_value = np.array([[0., 1., 2., 3.]])
    assert door.predict(render(0))[0] == 'no_door'
    net.forward.return_value = np.array([[0., 1., 2., 0.]])
    assert door.predict(render(0))[0] == 'open'
    net.setPreferableTarget.assert_called_with(cv2.dnn.DNN_TARGET_CPU)
    assert net.setInput.call_args.args[0].shape == (1, 3, 224, 224)
    fire = FireModel(__file__, logger)
    net.forward.return_value = np.array([[[320, 320, 80, 40, 0, 0.75, 0, 0, 0]]])
    assert fire.predict(render(0)) == [('extinguisher', 0.75, (280, 160, 360, 200))]
    assert net.setInput.call_args.args[0].shape == (1, 3, 640, 640)
