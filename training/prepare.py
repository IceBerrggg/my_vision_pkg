"""Prepare the public DeepDoors2 RGB splits without mixing depth frames."""
from pathlib import Path
from collections import Counter
from PIL import Image
import json, tarfile, io, hashlib, re

def prepare():
    labels, seen, counts = {}, set(), Counter()
    names = {'close':'0_closed', 'semi-open':'1_semi-open', 'open':'2_open'}
    with tarfile.open('deepdoors.tar') as data:
        for item in data:
            match = re.fullmatch(r'(\w+)/(ann|img)/(Door\d+.png)(.json)?', item.name)
            if not match:
                continue
            split, kind, file, _ = match.groups()
            if split == 'validation':
                split = 'val'
            assert split in ('train','test','val'), split
            b = data.extractfile(item).read()
            if kind == 'ann':
                tags = [t['name'] for t in json.loads(b)['tags'] if t['name'] in names]
                assert len(tags) == 1
                labels[file] = names[tags[0]]
                continue
            dest = Path('doors') / split / labels[file] / file
            with Image.open(io.BytesIO(b)) as source:
                image = source.convert('RGB').resize((224,224), Image.Resampling.BILINEAR)
            digest = hashlib.sha256(image.tobytes()).digest()
            if digest in seen:
                print('Skipping duplicate', dest)
                continue
            seen.add(digest)
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(b)
            small = Path('square')/dest.relative_to('doors')
            small.parent.mkdir(parents=True,exist_ok=True)
            image.save(small,compress_level=1)
            counts[split,labels[file]]+=1
    print(counts)
    assert len(counts)==9 and len(seen)==2896

if __name__=='__main__':
    prepare()
