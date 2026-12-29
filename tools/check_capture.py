"""Run with python tools/check_capture.py in the capture environment. No hardware needed."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

from batch_tools import Burst, STATES, export_dataset, inspect_frame
from collect_doors import Album


def photo(offset=0):
    frame = np.full((480, 640, 3), 182, np.uint8)
    cv2.rectangle(frame, (40+offset, 20), (210+offset, 450), (40, 90, 50), -1)
    cv2.rectangle(frame, (100+offset, 80), (160+offset, 140), (220,)*3, -1)
    cv2.line(frame, (15, 330), (300, 280), (90,)*3, 5)
    return frame


def add_batch(label, frames, previous=()):
    batch = Burst(8, label, 0., previous)
    for i, frame in enumerate(frames):
        batch.add(i*.1, frame, *inspect_frame(frame))
    return batch


class CaptureChecks(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.album = Album(self.folder)
        self.label = ('USB 0', '东楼01', 'room', 'closed')

    def test_quality(self):
        frame = photo()
        self.assertFalse(inspect_frame(frame)[0]['reason'])
        self.assertFalse(inspect_frame(frame//2)[0]['reason'])
        self.assertTrue(inspect_frame(frame//18)[0]['reason'])
        self.assertTrue(inspect_frame(np.full_like(frame, 251))[0]['reason'])
        self.assertTrue(inspect_frame(cv2.GaussianBlur(frame,(39,39),9))[0]['reason'])

    def test_duplicates(self):
        frames = [photo(), photo()//2, photo(), photo(55), photo(125)]
        batch = add_batch(self.label, frames)
        self.album.commit(batch)
        self.assertEqual(len(self.album.history), 3)
        again = add_batch(self.label, frames, self.album.previous(self.label))
        self.assertEqual(len(again.pick()[0]), 0)

    def test_quota(self):
        frames = [photo(5*i) for i in range(72)]
        keep, counter = add_batch(self.label, frames).pick()
        self.assertTrue(4 <= len(keep) <= 12)
        self.assertEqual(sum(counter.values())+len(keep), len(frames))

    def test_batch_undo(self):
        self.album.commit(add_batch(self.label, [photo(),photo(60)]))
        self.album.commit(add_batch(self.label, [photo(130),photo(190)]))
        self.assertEqual(self.album.undo_batch(), 2)
        self.assertEqual(len(self.album.history), 2)
        self.assertEqual(len(list((self.folder/'review').rglob('*.jpg'))), 2)

    def test_review(self):
        self.album.commit(add_batch(self.label, [photo()//30]*5))
        self.assertFalse(self.album.history)
        self.assertEqual(len(list((self.folder/'review').rglob('*.jpg'))), 1)
        self.assertFalse((self.folder/'photos').exists())

    def populate(self, start, end):
        for i in range(start, end):
            for index, state in enumerate(STATES):
                bg = index == 3
                label = ('D435', ('BG' if bg else 'D')+str(i), 'background' if bg else 'room', state)
                self.album.commit(add_batch(label, [photo(4*i+index)]))

    def test_incomplete(self):
        self.populate(0,2)
        export_dataset(self.folder)
        dest = next((self.folder/'datasets').glob('pending_*'))
        self.assertFalse((dest/'square4').exists())
        self.assertFalse((dest.parent/'split_map.json').exists())
        self.assertTrue(json.loads((dest/'report.json').read_text())['missing'])

    def test_split(self):
        self.populate(0,10)
        self.album.commit(add_batch(self.label, [photo()]))  # cross-ID duplicate
        (self.album.history[-1].parent/'damaged.jpg').write_bytes(b'broken')
        export_dataset(self.folder)
        dest = next((self.folder/'datasets').glob('ready_*'))
        report = json.loads((dest/'report.json').read_text())
        self.assertEqual(report['excluded'], 2)
        self.assertEqual(report['selected'], 40)
        self.assertEqual(len(list((dest/'square4').rglob('*.png'))), 40)
        assignment = report['split_by_id']
        with (dest/'manifest.csv').open(encoding='utf-8-sig') as f:
            rows=list(csv.reader(f))[1:]
        for _, split, site, _, _, name in rows:
            self.assertEqual(assignment[site], split)
            image = cv2.imdecode(np.fromfile(dest/name,np.uint8), 1)
            self.assertEqual(image.shape, (224,224,3))
        self.populate(10,12)
        export_dataset(self.folder)
        mapping = json.loads((dest.parent/'split_map.json').read_text())
        self.assertTrue(all(mapping[k]==v for k,v in assignment.items()))
        self.assertEqual(len(mapping), 24)

    def test_demo_and_undo(self):
        self.album.commit(add_batch(('演示', 'D001','glass','open'),[photo()]))
        self.album.commit(add_batch(self.label, [photo(10)]))
        self.album.undo()
        export_dataset(self.folder)
        self.assertFalse((self.folder/'datasets').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
