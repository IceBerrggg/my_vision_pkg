"""Extract labeled training ROIs from the two supplied tables without resampling."""
from pathlib import Path
import sys

from PIL import Image

ROIS = (
    ((87, 50, 276, 242), (87, 265, 278, 460),
     (89, 482, 275, 673), (86, 698, 279, 893)),
    ((113, 63, 327, 281), (113, 286, 327, 499),
     (112, 551, 327, 754), (111, 770, 328, 982)),
)
CODES = ('3-01', '3-02', '3-03', '3-04', '3-05_R', '3-05_L', '3-06_R', '3-06_L')


def main(red, green):
    folder = Path(__file__).resolve().parent / 'icons'
    folder.mkdir(exist_ok=True)
    codes = iter(CODES)
    for file, size, boxes in zip((red, green), ((792, 912), (790, 1018)), ROIS):
        with Image.open(file) as table:
            if table.size != size:
                raise ValueError(f'Expected {size}, got {table.size}')
            for box in boxes:
                table.crop(box).convert('RGB').save(folder / (next(codes) + '.png'))


if __name__ == '__main__':
    main(*sys.argv[1:])
