"""Measure actual CPU deployment predictions on the two held-out splits."""
import json, logging, sys
from pathlib import Path
from time import perf_counter
import cv2
import numpy as np
sys.path.insert(0,str(Path(sys.argv[2]).resolve()))
from my_vision_pkg.scene import DOORS,SIGNS
from my_vision_pkg.model_wrapper import DoorModel, FireModel
task=sys.argv[1]
model=(DoorModel if task=='door' else FireModel)(
    str(Path(sys.argv[2])/'models'/(task+'.onnx')),logging.getLogger('test'),allow_mock=False)
assert model.net is not None and model.input_name
latency=[]
def predict(p):
    frame=cv2.imread(str(p))
    start=perf_counter()
    pred=model.predict(frame)
    latency.append((perf_counter()-start)*1000)
    return pred

def iou(box,other):
    a,b,c,d=other
    l,t,r,s=box
    inter=max(0,min(c,r)-max(l,a))*max(0,min(d,s)-max(t,b))
    return inter/((c-a)*(d-b)+(r-l)*(s-t)-inter)

def fire():
    true=np.zeros(5,int)
    n=np.zeros(5,int)
    preds=[[] for _ in SIGNS]
    empty=false_positive=0
    for p in sorted(Path('signs/images/test').glob('*.jpg')):
        truth=[]
        for line in (Path('signs/labels/test')/(p.stem+'.txt')).read_text().splitlines():
            c,x,y,w,h=map(float,line.split())
            n[int(c)]+=1
            truth.append((int(c),((x-w/2)*640,(y-h/2)*480,(x+w/2)*640,(y+h/2)*480)))
        result=predict(p)
        if not truth:
            empty+=1
            false_positive+=int(bool(result))
        for label,score,box in result:
            cls=SIGNS.index(label)
            best,idx=max(((iou(box,g),j) for j,(k,g) in enumerate(truth) if k==cls),default=(0,None))
            if best>=.5:
                true[cls]+=1
                truth.pop(idx)
            preds[cls].append((score,best>=.5))
    detected=np.array([len(v) for v in preds])
    return dict(classes=SIGNS,gt=n.tolist(),detected=detected.tolist(),tp=true.tolist(),
                precision=(true/np.maximum(detected,1)).tolist(),recall=(true/n).tolist(),
                micro_precision=float(true.sum()/max(1,detected.sum())),micro_recall=float(true.sum()/n.sum()),
                empty=empty,false_positive_images=false_positive)

def door():
    cm=np.zeros((len(DOORS),len(DOORS)),int)
    samples=sorted(Path('doors/test').glob('[012]_*/*.png'))
    samples+=sorted(Path('square4/test/3_no_door').glob('*.png'))
    for p in samples:
        label,prob=predict(p)
        cm[int(p.parent.name[0]),DOORS.index(label)]+=1
    assert (cm.sum(1)==100).all()
    return dict(classes=DOORS,confusion=cm.tolist(),accuracy=float(np.trace(cm)/cm.sum()),
                recall=(cm.diagonal()/cm.sum(1)).tolist())

results=door() if task=='door' else fire()
results.update(count=len(latency),median_ms=float(np.median(latency)),p95_ms=float(np.percentile(latency,95)))
print(results)
Path(task+'_eval.json').write_text(json.dumps(results,indent=2))
