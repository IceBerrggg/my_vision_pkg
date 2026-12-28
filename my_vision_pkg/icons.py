"""Propose high-saturation red/green panels, then classify each candidate."""
import numpy as np

from .model_wrapper import ModelWrapper, postprocess

LABELS = ('fire_call_point', 'fire_alarm', 'fire_alarm_telephone',
          'fire_telephone', 'exit_sign', 'slide_door', 'other')
GROUPS = dict(zip(LABELS[:6], ['alarm'] * 4 + ['evacuation'] * 2))


class IconModel(ModelWrapper):
    def __init__(self, path, logger, threshold=.85, min_side=24, max_regions=12, nms=.35):
        super().__init__(path, logger, allow_mock=False)
        if not 0 <= threshold <= 1 or min_side < 1 or max_regions < 1 or not 0 <= nms <= 1:
            raise ValueError('Invalid pictogram settings')
        self.threshold, self.min_side, self.max_regions, self.nms = threshold, min_side, max_regions, nms

    def classify(self, roi):
        scores = np.asarray(self.forward(roi, 64)).reshape(-1)
        if scores.size != 7 or not np.isfinite(scores).all() or not np.isclose(scores.sum(), 1):
            raise ValueError('Expected 7 probabilities from icons.onnx')
        i = int(scores.argmax())
        return LABELS[i], float(scores[i])

    def predict(self, frame):
        cv = self.cv2
        hsv = cv.cvtColor(frame, cv.COLOR_BGR2HSV)
        masks = (cv.inRange(hsv, (0, 65, 45), (12, 255, 255)) |
                 cv.inRange(hsv, (165, 65, 45), (179, 255, 255)),
                 cv.inRange(hsv, (34, 48, 35), (96, 255, 255)))
        proposals = []
        for group, mask in zip(('alarm', 'evacuation'), masks):
            mask = cv.morphologyEx(mask, cv.MORPH_CLOSE, np.ones((3, 3), np.uint8))
            contours, _ = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                x, y, w, h = cv.boundingRect(contour)
                if (min(w, h) >= self.min_side and .52 <= w/h <= 1.9 and
                        cv.contourArea(contour) > .23*w*h):
                    proposals.append((w*h, group, x, y, x+w, y+h))
        found = []
        for _, group, x, y, r, b in sorted(proposals, reverse=True)[:self.max_regions]:
            label, score = self.classify(frame[y:b, x:r])
            if GROUPS.get(label) == group:
                found.append((label, score, (float(x), float(y), float(r), float(b))))
        return postprocess(found, self.threshold, self.nms)
