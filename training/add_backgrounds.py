"""Build a separate four-class dataset from the original DeepDoors2 split."""
import base64
import hashlib
import io
import json
from pathlib import Path
import random
import shutil
import tarfile
import zlib

from PIL import Image


def background_box(annotation):
    # Exclude all door rectangles plus a margin. Never fill or black out the door.
    w, h = annotation['size']['width'], annotation['size']['height']
    left, top, right, bottom = w, h, 0, 0
    if not annotation['objects']:
        return None
    for obj in annotation['objects']:
        bitmap = obj['bitmap']
        x, y = bitmap['origin']
        mask = Image.open(io.BytesIO(zlib.decompress(base64.b64decode(bitmap['data']))))
        left, top = min(left, x), min(top, y)
        right, bottom = max(right, x+mask.width), max(bottom, y+mask.height)
    candidates = [(0, 0, left-14, h), (right+14, 0, w, h),
                  (0, 0, w, top-14), (0, bottom+14, w, h)]
    x, y, r, b = max(candidates, key=lambda box: min(box[2]-box[0], box[3]-box[1]))
    if min(r-x, b-y) < 128:
        return None
    # Limit distortion of very tall / narrow strips.
    width, height = min(r-x, int(1.55*(b-y))), min(b-y, int(1.55*(r-x)))
    return (x+(r-x-width)//2, y+(b-y-height)//2,
            x+(r-x-width)//2+width, y+(b-y-height)//2+height)


def main():
    boxes = {}
    with tarfile.open('deepdoors.tar') as data:
        for item in data:
            if '/ann/Door' in item.name and item.name.endswith('.png.json'):
                boxes[Path(item.name).stem] = background_box(json.load(data.extractfile(item)))
    rng = random.Random(2027)
    seen = set()
    for split, target in [('test', 100), ('val', 100), ('train', 900)]:
        dest = Path('square4') / split
        originals = sorted((Path('square') / split).glob('[012]_*/*.png'))
        assert originals
        for p in originals:
            out = dest / p.parent.name / p.name
            out.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(p, out)
        rng.shuffle(originals)
        folder = dest / '3_no_door'
        folder.mkdir(exist_ok=True, parents=True)
        count = 0
        for p in originals:
            box = boxes[p.name]
            if box is None:
                continue
            source = Path('doors') / split / p.parent.name / p.name
            with Image.open(source) as im:
                crop = im.convert('RGB').crop(box).resize((224, 224), Image.Resampling.BILINEAR)
            digest = hashlib.sha256(crop.tobytes()).digest()
            if digest in seen:
                continue
            seen.add(digest)
            crop.save(folder / p.name, compress_level=1)
            count += 1
            if count == target:
                break
        print(split, len(originals), count, flush=True)
        assert count == target and len(list(folder.glob('*.png'))) == target


if __name__ == '__main__':
    main()
