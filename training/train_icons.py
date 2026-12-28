"""Small 64px pictogram classifier. Validation shares templates and is synthetic only."""
import json
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import torch
from torch import nn

ROOT = Path(__file__).resolve().parent
LABELS = ['fire_call_point', 'fire_alarm', 'fire_alarm_telephone',
          'fire_telephone', 'exit_sign', 'slide_door', 'other']


def dataset(n, seed):
    rng = np.random.default_rng(seed)
    images, targets = [], []
    corners = np.float32([[0, 0], [63, 0], [63, 63], [0, 63]])
    templates = [[cv2.resize(cv2.imread(str(p)), (64, 64))
                  for p in sorted((ROOT / 'icons').glob(f'3-0{i}*.png'))] for i in range(1, 7)]
    for label in range(7):
        for _ in range(n):
            if label == 6:
                img = np.full((64, 64, 3), [(20, 20, 195), (38, 99, 30)][rng.integers(2)], np.uint8)
                for _ in range(rng.integers(7)):
                    a, b, c, d = map(int, rng.integers(3, 61, 4))
                    if a % 3 == 0:
                        cv2.rectangle(img, (a, b), (c, d), (245,)*3, -1)
                    else:
                        cv2.line(img, (a, b), (c, d), (245,)*3, int(rng.integers(2, 10)))
                if rng.random() < .3:
                    cv2.putText(img, str(rng.integers(999)), (2, 42), 0, .9, (255,)*3, 2)
            else:
                bank = templates[label]
                img = bank[rng.integers(len(bank))]
            offset = rng.uniform(-7, 7, (4, 2)) + rng.uniform(-3, 3, (1, 2))
            matrix = cv2.getPerspectiveTransform(corners, np.float32(corners + offset))
            img = cv2.warpPerspective(img, matrix, (64, 64),
                                      borderValue=(float(rng.integers(25, 248)),)*3)
            if rng.random() < .65:
                img = cv2.GaussianBlur(img, (5, 5), rng.uniform(.25, 2.1))
            img = img * rng.uniform(.48, 1.32) * rng.uniform(.84, 1.16, (1, 1, 3))
            img += rng.uniform(-24, 36) + rng.normal(0, rng.uniform(0, 13), img.shape)
            images.append(np.uint8(np.clip(img[:, :, ::-1], 0, 255)))
            targets.append(label)
    x = np.stack(images).transpose(0, 3, 1, 2).copy().astype('float32') / 255
    return torch.from_numpy(x), torch.tensor(targets)


def main():
    cv2.setNumThreads(1)
    torch.manual_seed(435)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(4)
    x, y = [a.to(device) for a in dataset(460, 435)]
    val, truth = dataset(100, 901)
    layers = []
    prev = 3
    for channels in (12, 24, 32):
        layers.extend([nn.Conv2d(prev, channels, 3, padding=1), nn.BatchNorm2d(channels),
                       nn.ReLU(), nn.MaxPool2d(2)])
        prev = channels
    net = nn.Sequential(*layers, nn.AvgPool2d(2), nn.Flatten(), nn.Dropout(.15),
                        nn.Linear(32 * 4 * 4, 7)).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=.002)
    history = []
    for epoch in range(16):
        net.train()
        for ix in torch.randperm(len(y), device=device).split(96):
            loss = nn.functional.cross_entropy(net(x[ix]), y[ix])
            opt.zero_grad()
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            pred = net(val.to(device)).argmax(1).cpu()
            history.append(float((pred == truth).float().mean()))
            print(device, epoch + 1, history[-1], flush=True)
    model = nn.Sequential(net.cpu(), nn.Softmax(dim=1)).eval()
    out = ROOT.parent / 'models' / 'icons.onnx'
    torch.onnx.export(model, val[:1], str(out), input_names=['images'],
                      output_names=['scores'], opset_version=12)
    session = ort.InferenceSession(str(out), providers=['CPUExecutionProvider'])
    probs = np.vstack([session.run(None, {'images': sample.numpy()[None]})[0] for sample in val])
    confusion = np.zeros((7, 7), int)
    np.add.at(confusion, (truth.numpy(), probs.argmax(1)), 1)
    report = dict(labels=LABELS, train=len(y), synthetic_validation=len(truth),
                  note='Same 8 source icons in both sets. Includes synthetic negatives. No field test.',
                  accuracy_by_epoch=history, onnx_confusion=confusion.tolist(),
                  onnx_top1=confusion.trace()/len(truth))
    (ROOT / 'icons_eval.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    print(confusion, out.stat().st_size)


if __name__ == '__main__':
    main()
