import ast
import hashlib
import logging
from pathlib import Path

import pytest

from my_vision_pkg.model_wrapper import DoorModel, FireModel
from my_vision_pkg.scene import DOORS, SIGNS, render


MODELS = Path(__file__).resolve().parents[1] / 'models'


def test_model_hashes():
    entries = (MODELS / 'SHA256SUMS').read_text().splitlines()
    assert len(entries) == 3
    for line in entries:
        checksum, filename = line.split()
        assert hashlib.sha256((MODELS / filename).read_bytes()).hexdigest() == checksum


@pytest.mark.parametrize('cls,file,size,classes,shape', [
    (DoorModel, 'door.onnx', 224, DOORS, [1, 4]),
    (FireModel, 'fire.onnx', 640, SIGNS, [1, 9, 8400]),
])
def test_exported_weights(cls, file, size, classes, shape):
    pytest.importorskip('onnxruntime')
    model = cls(str(MODELS / file), logging.getLogger('cpu'), allow_mock=False)
    assert model.net.get_inputs()[0].shape == [1, 3, size, size]
    assert model.net.get_outputs()[0].shape == shape
    names = ast.literal_eval(model.net.get_modelmeta().custom_metadata_map['names'])
    assert names == dict(enumerate(classes))
    result = model.predict(render(0))
    if cls is DoorModel:
        assert result[0] in DOORS and 0 <= result[1] <= 1
    else:
        assert all(label in SIGNS and 0.25 <= score <= 1 for label, score, box in result)
