"""Export static, FP32, batch-one ONNX files with no embedded NMS."""
import os, sys, ast
from pathlib import Path
os.environ['YOLO_OFFLINE']='true'
os.environ['YOLO_AUTOINSTALL']='false'
import onnx
from ultralytics import YOLO

def export(task, out):
    run='door4' if task=='door' else task
    model=YOLO(str(Path('runs')/run/'weights'/'best.pt'))
    labels=list(model.names.values())
    print(labels)
    if task=='door':
        assert labels==['0_closed','1_semi-open','2_open','3_no_door']
        labels=[s.split('_',1)[1] for s in labels]
    else:
        assert labels==['fire_hydrant','extinguisher','exit_sign','alarm_button','emergency_light']
    src=model.export(format='onnx',imgsz=224 if task=='door' else 640,
                     simplify=True,dynamic=False,half=False,nms=False,opset=12,device='cpu')
    graph=onnx.load(src)
    props={m.key:m.value for m in graph.metadata_props}
    props['names']=str(dict(enumerate(labels)))
    props['description']='YOLO11n '+task+' experimental model for ROS 2 my_vision_pkg'
    onnx.helper.set_model_props(graph,props)
    print(props)
    assert not any('Users' in v for v in props.values())
    onnx.checker.check_model(graph)
    out.mkdir(exist_ok=True,parents=True)
    onnx.save(graph,str(out/(task+'.onnx')))

if __name__=='__main__':
    export(sys.argv[1],Path(sys.argv[2]))
