"""CPU inference, voting and detection postprocessing. No ROS imports."""

from collections import Counter, deque
from pathlib import Path

import numpy as np

from .scene import DOORS, SIGNS, mock_door, mock_sign


class DoorVote:
    def __init__(self, window=5):
        if window < 1:
            raise ValueError('vote_window must be positive')
        self.history = deque(maxlen=window)

    def add(self, state, confidence):
        self.history.append((state, confidence))
        if len(self.history) < self.history.maxlen:
            return None
        counts = Counter(s for s, _ in self.history)
        most = max(counts.values())
        winner = next(s for s, _ in reversed(self.history) if counts[s] == most)
        return winner, sum(c for s, c in self.history if s == winner) / most


class RateLimit:
    def __init__(self, hz):
        if not np.isfinite(hz) or hz <= 0:
            raise ValueError('max_hz must be positive')
        self.interval = int(np.ceil(1e9 / min(hz, 10.0)))
        self.next_ns = 0

    def accept(self, now_ns):
        if now_ns < self.next_ns:
            return False
        self.next_ns = now_ns + self.interval
        return True


def postprocess(detections, confidence_threshold, nms_threshold):
    """Class-wise greedy NMS. Boxes use x1,y1,x2,y2 in original image pixels."""
    candidates = sorted(
        (d for d in detections if d[1] >= confidence_threshold),
        key=lambda d: d[1], reverse=True,
    )
    kept = []
    for label, score, box in candidates:
        x1, y1, x2, y2 = box
        area = (x2 - x1) * (y2 - y1)
        if x2 <= x1 or y2 <= y1:
            continue
        for other, _, (a, b, c, d) in kept:
            if other != label:
                continue
            overlap = max(0, min(c, x2) - max(a, x1)) * max(0, min(d, y2) - max(b, y1))
            if overlap > nms_threshold * (area + (c-a)*(d-b) - overlap):
                break
        else:
            kept.append((label, score, box))
    return kept


def decode_yolo(output, width, height, scale, left, top, threshold):
    """Decode single-output YOLOv8 or YOLOv5 ONNX without embedded NMS."""
    rows = np.asarray(output)
    if rows.ndim == 3 and rows.shape[0] == 1:
        rows = rows[0]
    if rows.ndim != 2:
        raise ValueError(f'Unsupported YOLO output {rows.shape}')
    if rows.shape[1] not in (9, 10):
        rows = rows.T
    if rows.shape[1] not in (9, 10) or not np.isfinite(rows).all():
        raise ValueError(f'Expected finite YOLO boxes for five classes, got {rows.shape}')
    classes = rows[:, -5:]
    labels = classes.argmax(axis=1)
    scores = classes.max(axis=1)
    if rows.shape[1] == 10:
        scores *= rows[:, 4]
    if (scores > 1).any() or (scores < 0).any():
        raise ValueError('Expected YOLO probability scores')
    result = []
    for i in np.flatnonzero(scores >= threshold):
        x, y, w, h = map(float, rows[i, :4])
        box = (max(0., (x-w/2-left)/scale), max(0., (y-h/2-top)/scale),
               min(float(width), (x+w/2-left)/scale), min(float(height), (y+h/2-top)/scale))
        result.append((SIGNS[labels[i]], float(scores[i]), box))
    return result


class ModelWrapper:
    def __init__(self, path, logger, allow_mock=True):
        self.net = None
        self.input_name = None
        self.allow_mock = allow_mock
        try:
            if not path:
                raise ValueError('Empty model_path')
            file = Path(path).expanduser()
            if not file.is_file():
                raise FileNotFoundError(str(file))
            import cv2
            self.cv2 = cv2
            try:
                import onnxruntime as ort
            except ImportError:
                net = cv2.dnn.readNetFromONNX(str(file))
                net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
                net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            else:
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                net = ort.InferenceSession(str(file), sess_options=options,
                                           providers=['CPUExecutionProvider'])
                self.input_name = net.get_inputs()[0].name
            self.net = net
        except Exception as exc:
            if allow_mock:
                logger.warning(f'Cannot load {path} ({exc}). Using MOCK predictions.')
            else:
                logger.error(f'Cannot load {path} ({exc}). Output disabled. Fix and restart.')
        else:
            backend = 'ONNX Runtime' if self.input_name else 'OpenCV DNN'
            logger.info(f'Loaded ONNX on CPU ({backend}): {file}')

    def forward(self, frame, size):
        blob = self.cv2.dnn.blobFromImage(frame, 1.0/255, (size, size), swapRB=True)
        if self.input_name:
            return self.net.run(None, {self.input_name: blob})[0]
        self.net.setInput(blob)
        return self.net.forward()


class DoorModel(ModelWrapper):
    def predict(self, frame):
        if self.net is None:
            if not self.allow_mock:
                raise RuntimeError('Door model unavailable and mock is disabled')
            return mock_door(frame)
        scores = np.asarray(self.forward(frame, 224), dtype=float).reshape(-1)
        if scores.size != len(DOORS) or not np.isfinite(scores).all():
            raise ValueError(f'Expected {len(DOORS)} finite door scores in order {DOORS}')
        if scores.min() < 0 or not np.isclose(scores.sum(), 1.0, atol=1e-5):
            scores = np.exp(scores - scores.max())
            scores /= scores.sum()
        index = int(scores.argmax())
        return DOORS[index], float(scores[index])


class FireModel(ModelWrapper):
    def __init__(self, path, logger, confidence_threshold=0.25, nms_threshold=0.45,
                 allow_mock=True):
        if not (0 <= confidence_threshold <= 1 and 0 <= nms_threshold <= 1):
            raise ValueError('Detection thresholds must be in [0, 1]')
        self.confidence = confidence_threshold
        self.nms = nms_threshold
        super().__init__(path, logger, allow_mock)

    def predict(self, frame):
        if self.net is None:
            if not self.allow_mock:
                raise RuntimeError('Fire model unavailable and mock is disabled')
            detections = [mock_sign(frame)]
        else:
            h, w = frame.shape[:2]
            scale = 640 / max(h, w)
            nw, nh = max(1, round(w*scale)), max(1, round(h*scale))
            left, top = (640-nw)//2, (640-nh)//2
            canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
            canvas[top:top+nh, left:left+nw] = self.cv2.resize(frame, (nw, nh))
            detections = decode_yolo(
                self.forward(canvas, 640), w, h, scale, left, top, self.confidence,
            )
        return postprocess(detections, self.confidence, self.nms)
