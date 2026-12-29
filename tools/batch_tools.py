"""DoorCapture batch scoring, split planning and non-destructive export. No camera required."""
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
import csv
import hashlib
import json
import re
import uuid

import cv2
import numpy as np

KINDS = {'room': '普通房间门', 'glass': '玻璃门', 'shutter': '卷帘门', 'background': '无门背景'}
STATES = {'closed': '关闭', 'semi-open': '半开', 'open': '全开', 'no_door': '无门'}
SPLITS = ('train', 'val', 'test')
RATIOS = (.70, .15, .15)


def valid_id(value):
    return (bool(re.fullmatch(r'[A-Za-z0-9_\-\u4e00-\u9fff]{1,48}', value)) and
            not re.fullmatch('CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]', value, re.I))


def inspect_frame(frame):
    """Use multi-scale edges and local contrast, not raw Laplacian energy (noisy in dim light)."""
    gray = cv2.cvtColor(cv2.resize(frame, (320, 240), interpolation=cv2.INTER_AREA),
                        cv2.COLOR_BGR2GRAY)
    # Give the centre most of the weight, without ignoring the door frame at the sides.
    center = gray[24:216, 32:288]
    hist = np.bincount(center.ravel(), minlength=256).cumsum()
    lo, mid, hi = np.searchsorted(hist, center.size*np.array([.03, .5, .97])).tolist()
    dark = hist[8] / center.size
    white = 1 - hist[246] / center.size
    fine = cv2.GaussianBlur(gray, (3, 3), .72)
    coarse = cv2.GaussianBlur(gray, (9, 9), 1.9)
    def strength(a):
        x = cv2.Sobel(a, cv2.CV_32F, 1, 0)
        y = cv2.Sobel(a, cv2.CV_32F, 0, 1)
        return cv2.magnitude(x, y)
    edges = strength(fine)
    broad = strength(coarse)
    # Sharp structures have a higher peak at the same location than their blurred version.
    peaks = (edges == cv2.dilate(edges, np.ones((3, 3), np.uint8))) & (broad >= 16) & (edges >= 28)
    n = int(peaks.sum())
    ratio = float(np.median(edges[peaks]/broad[peaks])) if n else 0.
    density = min(1., n / 500)
    focus = min(1., max(0., (ratio-1.03)/.85))
    contrast = hi-lo
    exposure = min(1., (mid+15)/70, (265-mid)/65) * (1-max(dark, white))
    quality = .4*focus + .18*density + .27*exposure + .15*min(1., contrast/100)
    reason = ''
    if hi < 30 or dark > .65:
        reason = '欠曝'
    elif lo > 226 or white > .65:
        reason = '过曝'
    elif contrast < 12 or n < 18:
        reason = '细节不足'
    elif ratio < 1.30:
        reason = '模糊'
    data = dict(median=mid, contrast=contrast, shadow=round(float(dark), 3),
                highlight=round(float(white), 3), edge_count=n, sharpness=round(ratio, 3),
                score=round(quality, 4), reason=reason)
    return data, signature(gray)


def signature(gray):
    small = cv2.resize(gray, (40, 30), interpolation=cv2.INTER_AREA).astype(np.float32)
    return ((small-small.mean()) / max(float(small.std()), 12.)).ravel()


def duplicate(sig, others):
    return any(float(np.mean(np.abs(sig-other))) < .105 for other in others)


class Burst:
    def __init__(self, seconds, label, started, previous=()):
        self.seconds, self.label, self.started = seconds, label, started
        self.previous = list(previous)
        self.last = started - .2
        self.frames = []
        self.limit = min(24, max(1, round(seconds * 1.5)))

    def add(self, ts, frame, metrics, sig):
        if ts < self.started or ts-self.last < .06 or ts-self.started > self.seconds:
            return
        self.last = ts
        ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 96])
        if not ok:
            raise OSError('无法编码图像')
        self.frames.append((ts, dict(metrics, width=frame.shape[1], height=frame.shape[0]), sig, encoded, datetime.now().astimezone()))

    def pick(self):
        # Rank all candidates in each time bin, then take the best across bins first.
        rejected = Counter()
        bins = defaultdict(list)
        for item in sorted(self.frames, key=lambda x: -x[1]['score']):
            ts, metrics, sig, _, _ = item
            if metrics['reason']:
                rejected[metrics['reason']] += 1
            elif duplicate(sig, self.previous):
                rejected['跨批重复'] += 1
            else:
                slot = int((ts-self.started)*self.limit/self.seconds)
                bins[slot].append(item)
        selected = []
        while bins and len(selected) < self.limit:
            for slot in sorted(bins, key=lambda i: -bins[i][0][1]['score']):
                queue = bins[slot]
                while queue:
                    item = queue.pop(0)
                    if duplicate(item[2], [f[2] for f in selected]):
                        rejected['批内重复'] += 1
                    else:
                        selected.append(item)
                        break
                if not queue:
                    del bins[slot]
                if len(selected) == self.limit:
                    break
        rejected['超过上限'] += sum(len(q) for q in bins.values())
        return sorted(selected, key=lambda x: x[0]), +rejected


def read_jpg(path):
    frame = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError('图片损坏')
    return frame


def grouped_split(records, locked=None):
    """Prioritise independent physical IDs and coverage before matching ratios."""
    totals = Counter()
    groups = defaultdict(Counter)
    for path, site, kind, state in records:
        for key in ('all', 's/'+state, 'k/'+kind, kind+'/'+state):
            groups[site][key] += 1
            totals[key] += 1
    support = Counter(k for g in groups.values() for k in g)
    locked = locked or {}
    allocation = {k:v for k, v in locked.items() if k in groups}
    if any(v not in SPLITS for v in allocation.values()):
        raise ValueError('split_map.json 中有无效集合名称')
    counts = {s: Counter() for s in SPLITS}
    for site, split in allocation.items():
        counts[split].update(groups[site])

    def cost(split, key, number):
        frac = RATIOS[SPLITS.index(split)]
        # Empty state or door-type coverage dominates slight ratio errors.
        penalty = 0
        if not number and (support[key] >= 3 or split == 'train'):
            penalty = 500 if key.startswith('s/') else 8
        weight = 5 if key == 'all' else 2 if key.startswith('s/') else .5
        return penalty + weight * (number/totals[key]-frac)**2 / frac

    def delta(split, g, direction):
        return sum(cost(split, k, counts[split][k]+direction*n) -
                   cost(split, k, counts[split][k]) for k, n in g.items())
    order = sorted(set(groups)-set(allocation),
                   key=lambda i: (-len(groups[i]), -groups[i]['all'],
                                  hashlib.sha256(i.encode()).hexdigest()))
    for site in order:
        group = groups[site]
        dest = min(SPLITS, key=lambda s: delta(s, group, 1))
        allocation[site] = dest
        counts[dest].update(group)
    for _ in range(8):
        changed = False
        for site in order:
            g = groups[site]
            source = allocation[site]
            dest = min((s for s in SPLITS if s != source), key=lambda s: delta(s, g, 1))
            if delta(source, g, -1) + delta(dest, g, 1) < -1e-8:
                counts[source].subtract(g)
                counts[dest].update(g)
                allocation[site] = dest
                changed = True
        if not changed:
            break
    return allocation


def export_dataset(root, progress=lambda msg: None):
    """Only export valid original pairs. Never overwrite an existing training snapshot."""
    root = Path(root)
    source = root/'photos'
    paths = sorted(source.glob('*/*/*/*.jpg'))
    if not paths:
        return '尚无现场照片。演示和复核图片不参与划分。'
    out = root/'datasets'
    out.mkdir(exist_ok=True)
    mapping = out/'split_map.json'
    locked = json.loads(mapping.read_text(encoding='utf8')) if mapping.exists() else {}
    records, rejected, seen, descriptors = [], [], {}, defaultdict(list)
    digest = hashlib.sha256()
    for n, path in enumerate(paths):
        if n % 40 == 0:
            progress(f'筛查既有素材  {n+1} / {len(paths)}')
        rel = path.relative_to(source).as_posix()
        site, kind, state = path.parts[-4:-1]
        try:
            meta = json.loads(path.with_suffix('.json').read_text(encoding='utf8'))
            if not isinstance(meta, dict) or [meta.get(k) for k in ('site','kind','state')] != [site, kind, state]:
                raise ValueError('标签与目录不一致')
            if (not valid_id(site) or kind not in KINDS or state not in STATES or
                    (kind == 'background') != (state == 'no_door') or meta.get('camera') == '演示'):
                raise ValueError('非法标签或演示图')
            frame = read_jpg(path)
            stats, sig = inspect_frame(frame)
            if stats['reason']:
                raise ValueError(stats['reason'])
            key = hashlib.sha256(frame.tobytes()).hexdigest()
            if key in seen:
                raise ValueError('完全重复 '+seen[key])
            bucket = descriptors[(site.casefold(), state)]
            if duplicate(sig, bucket):
                raise ValueError('同门同状态近重复')
            bucket.append(sig)
            seen[key] = rel
            records.append((path, site.casefold(), kind, state))
            digest.update((rel+key).encode())
        except (ValueError, OSError, cv2.error) as exc:
            rejected.append([rel, str(exc)])
    allocation = grouped_split(records, locked)
    counts = {s: Counter() for s in SPLITS}
    kinds = {s: Counter() for s in SPLITS}
    ids = {k: set() for k in STATES}
    for _, site, kind, state in records:
        counts[allocation[site]][state] += 1
        kinds[allocation[site]][kind] += 1
        ids[state].add(site)
    missing = [s+'/'+STATES[c] for s in SPLITS for c in STATES if not counts[s][c]]
    ready = not missing
    name = ('ready_' if ready else 'pending_')+datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    temp = out/('.building_'+uuid.uuid4().hex)
    temp.mkdir()
    report = dict(ready=ready, photos=len(paths), selected=len(records), excluded=len(rejected),
                  states=counts, kinds=kinds, split_by_id=allocation, missing=missing,
                  distinct_ids={k:len(v) for k,v in ids.items()}, fingerprint=digest.hexdigest())
    summary = ['可用于训练' if ready else '尚未凑齐三组四种状态，仅生成清单，继续补拍',
               f'现场 {len(paths)} 张，入选 {len(records)} 张，排除 {len(rejected)} 张']
    for s in SPLITS:
        summary.append(s+'   '+'  '.join(f'{v} {counts[s][k]}' for k,v in STATES.items()))
        summary.append('   '+'  '.join(f'{v} {kinds[s][k]}' for k,v in KINDS.items()))
    if missing:
        summary.append('缺少  '+'、'.join(missing))
    summary.append('各状态独立编号数  '+'  '.join(f'{v} {len(ids[k])}' for k,v in STATES.items()))
    summary.append('每个状态至少覆盖 3 个不同编号。缺少时请补采新编号，切勿给同一扇门改名。')
    (temp/'summary.txt').write_text('\n'.join(summary), encoding='utf-8-sig')
    (temp/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    with (temp/'excluded.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.writer(stream)
        writer.writerow(['图片', '原因'])
        writer.writerows(rejected)
    with (temp/'manifest.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.writer(stream)
        writer.writerow(['原图','集合','实体编号','门型','状态','输出'])
        for i, (path, site, kind, state) in enumerate(records):
            split = allocation[site]
            target = temp/'square4'/split/f'{list(STATES).index(state)}_{state}'
            dest = target/f'{i:07d}_{site}.png'
            if ready:
                if i % 40 == 0:
                    progress(f'导出四分类数据  {i+1} / {len(records)}')
                target.mkdir(exist_ok=True, parents=True)
                resized = cv2.resize(read_jpg(path), (224, 224))
                ok, data = cv2.imencode('.png', resized, [cv2.IMWRITE_PNG_COMPRESSION, 1])
                if not ok:
                    raise OSError('PNG 编码失败')
                data.tofile(dest)
            writer.writerow([path.relative_to(source).as_posix(), split, site, kind, state,
                             dest.relative_to(temp).as_posix() if ready else ''])
    if ready:
        tmp_map = temp/'ids.tmp'
        tmp_map.write_text(json.dumps({**locked, **allocation}, ensure_ascii=False, indent=2), encoding='utf8')
        tmp_map.replace(mapping)
    temp.rename(out/name)
    return '\n'.join(summary)+f'\n\n报告目录  {out/name}'
