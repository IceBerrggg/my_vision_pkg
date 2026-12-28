"""Standalone CPU inference without ROS. Run from the source tree."""
import argparse
import logging
from pathlib import Path
import sys
import time

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from my_vision_pkg.model_wrapper import DoorModel, DoorVote, FireModel, RateLimit


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--index', type=int, default=0)
    parser.add_argument('--video', type=Path, help='Read a local recording instead of USB')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    log = logging.getLogger('vision')
    door = DoorModel(ROOT / 'models/door.onnx', log, allow_mock=False)
    fire = FireModel(ROOT / 'models/fire.onnx', log, allow_mock=False)
    if door.net is None or fire.net is None:
        raise SystemExit('Check the model paths and dependencies')
    cap = cv2.VideoCapture(str(args.video) if args.video else args.index)
    vote = DoorVote(5)
    limit = RateLimit(10)
    last = None
    try:
        if not cap.isOpened():
            raise SystemExit('Cannot open the camera or file')
        fps = cap.get(cv2.CAP_PROP_FPS) if args.video else 0
        while True:
            ok, frame = cap.read()
            if not ok:
                if args.video:
                    break
                raise SystemExit('Camera disconnected or read failed')
            # Use the recording timeline for offline tests.
            now = (int(cap.get(cv2.CAP_PROP_POS_FRAMES)*1e9/fps)
                   if fps > 0 else time.monotonic_ns())
            if not limit.accept(now):
                continue
            if last is not None and now - last > 2_000_000_000:
                vote.history.clear()
            try:
                state = vote.add(*door.predict(frame))
                last = now
                signs = fire.predict(frame)
            except Exception:
                log.exception('Frame failed')
                continue
            print('door', state, 'signs', signs, flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()


if __name__ == '__main__':
    main()
