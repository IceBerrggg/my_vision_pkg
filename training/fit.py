"""Run in a separate training environment. Do not import from ROS nodes."""
import os
from pathlib import Path
import sys

os.environ['YOLO_OFFLINE']='true'
os.environ['YOLO_AUTOINSTALL']='false'
os.environ['YOLO_CONFIG_DIR']=str(Path('settings').resolve())
import torch
from ultralytics import YOLO

def fit(task):
    print(torch.__version__,torch.cuda.is_available(),flush=True)
    assert torch.cuda.is_available()
    common=dict(device=0,workers=0,project=str(Path('runs').resolve()),
                name='door4' if task=='door' else task,
                optimizer='AdamW',warmup_epochs=1.0,lr0=0.001,cos_lr=True,
                seed=42,plots=False,verbose=False,exist_ok=True,amp=task=='fire',save=True)
    if task=='door':
        model=YOLO('yolo11n-cls.pt')
        model.train(data=str(Path('square4').resolve()),imgsz=224,batch=48,epochs=14,
                    cache='ram',scale=0.15,erasing=0.06,auto_augment=None,**common)
    else:
        model=YOLO('yolo11n.pt')
        model.train(data=str(Path('signs.yaml').resolve()),imgsz=480,batch=12,
                    epochs=16,close_mosaic=4,mosaic=0.45,fliplr=0.0,hsv_h=0.01,
                    scale=0.32,cache='ram',**common)
    print('Best checkpoint',model.trainer.best,flush=True)

if __name__=='__main__':
    fit(sys.argv[1])
