"""Small deterministic BGR scene for camera-free tests."""

import numpy as np

DOORS = ('closed', 'semi-open', 'open', 'no_door')
SIGNS = ('fire_hydrant', 'extinguisher', 'exit_sign', 'alarm_button', 'emergency_light')
COLORS = np.array([(35, 40, 205), (25, 90, 250), (75, 168, 15),
                   (130, 45, 196), (234, 169, 25)], dtype=np.uint8)


def render(scene):
    frame = np.full((360, 640, 3), 218, dtype=np.uint8)
    frame[324:] = (125, 120, 116)
    state = scene % len(DOORS)
    if DOORS[state] != 'no_door':
        frame[28:324, 111:369] = (63, 55, 49)
        frame[36:324, 120:360] = (30, 30, 30)
        right = (360, 240, 135)[state]
        frame[36:324, 120:right] = (120, 160, 196)
        frame[180:190, right - 12:right - 2] = (15, 190, 225)
    # Colored sign and a unique one-to-five bar marker.
    frame[90:180, 440:560] = COLORS[scene % 5]
    for i in range(scene % 5 + 1):
        frame[117:153, 453 + 20*i:465 + 20*i] = 255
    return frame


def mock_door(frame):
    h, w = frame.shape[:2]
    if frame[h // 3, 115*w // 640, 2] > 100:
        return 'no_door', 0.95
    strip = frame[h // 3, 120*w // 640:max(1, 360*w // 640), 2]
    fraction = np.mean(strip > 100)
    return DOORS[0 if fraction > 0.75 else 1 if fraction > 0.25 else 2], 0.95


def mock_sign(frame):
    h, w = frame.shape[:2]
    sample = frame[100*h // 360, 450*w // 640].astype(float)
    index = int(np.argmin(np.sum((COLORS - sample) ** 2, axis=1)))
    return SIGNS[index], 0.90, (440*w/640, 90*h/360, 560*w/640, 180*h/360)
