"""Turn reviewed captures into a fresh YOLO classification dataset, by physical door."""
import argparse
from collections import Counter
import json
from pathlib import Path

from PIL import Image

STATES = ('closed', 'semi-open', 'open', 'no_door')


def convert(root, out, validation, test):
    if out.exists():
        raise FileExistsError('Choose a new output directory')
    if not validation or not test or validation & test:
        raise ValueError('Specify distinct validation and test IDs')
    groups, files, count = set(), [], Counter()
    for path in sorted((root / 'photos').glob('*/*/*/*.jpg')):
        site, kind, state = path.parts[-4:-1]
        meta = json.loads(path.with_suffix('.json').read_text(encoding='utf8'))
        if [site, kind, state] != [meta.get(k) for k in ('site', 'kind', 'state')]:
            raise ValueError(f'Metadata mismatch at {path}')
        if state not in STATES or (kind == 'background') != (state == 'no_door'):
            raise ValueError(f'Invalid label at {path}')
        groups.add(site)
        split = 'test' if site in test else 'val' if site in validation else 'train'
        count[split, state] += 1
        files.append((path, split, site, kind, state))
    if (test | validation) - groups:
        raise ValueError(f'Unknown IDs: {(test | validation) - groups}')
    for split in ('train', 'val', 'test'):
        print(split, {s: count[split, s] for s in STATES})
        if not all(count[split, s] for s in STATES):
            raise ValueError(f'Each split needs all four states, including background: {split}')
    for path, split, site, kind, state in files:
        target = out / split / f'{STATES.index(state)}_{state}'
        target.mkdir(parents=True, exist_ok=True)
        with Image.open(path) as im:
            im.convert('RGB').resize((224, 224), Image.Resampling.BILINEAR).save(
                target / f'{site}_{kind}_{path.stem}.png')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--val', nargs='+', required=True)
    parser.add_argument('--test', nargs='+', required=True)
    args = parser.parse_args()
    convert(args.root, args.output, set(args.val), set(args.test))
