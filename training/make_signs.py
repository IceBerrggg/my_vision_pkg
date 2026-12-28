"""Generate five classes of Chinese sign panels on disjoint DeepDoors2 backgrounds."""
import os, random
from pathlib import Path
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance, ImageFilter
import numpy as np

R=random.Random(2812)
names=['fire_hydrant','extinguisher','exit_sign','alarm_button','emergency_light']
words=[['消火栓','室内消火栓','消防栓'],['灭火器','灭火器箱','灭火器放置点'],
       ['安全出口','紧急出口','疏散出口'],['手动报警按钮','消防按钮','火警按钮'],
       ['应急照明','消防应急灯','应急照明灯']]
english=['FIRE HYDRANT','FIRE EXTINGUISHER','EXIT','FIRE ALARM','EMERGENCY LIGHT']
fonts=os.environ.get('CN_FONTS','C:/Windows/Fonts/msyhbd.ttc;C:/Windows/Fonts/simhei.ttf;C:/Windows/Fonts/msyh.ttc').split(';')

@lru_cache(maxsize=32)
def font(path,n):
    return ImageFont.truetype(path,n)

def symbol(k,fg,bg):
    p=Image.new('RGB',(160,160),bg)
    d=ImageDraw.Draw(p)
    def line(*pts,w=10): d.line(pts,fill=fg,width=w,joint='curve')
    if k==0:
        if R.random()<.6:
            for r in (19,32,46):
                d.ellipse((68-r,71-r,68+r,71+r),outline=fg,width=8)
            line((20,72),(20,127),(128,127),(128,49))
            d.rectangle((119,25,137,60),fill=fg)
        else:
            d.rounded_rectangle((49,31,111,144),12,fill=fg)
            d.rectangle((19,67,141,104),fill=fg)
            d.rectangle((64,16,96,42),fill=fg)
            line((34,48),(126,48))
            d.ellipse((66,73,94,101),fill=bg)
    elif k==1:
        d.rounded_rectangle((59,53,108,141),12,fill=fg)
        d.rectangle((76,36,91,65),fill=fg)
        line((64,33),(105,24))
        line((81,34),(111,41),w=6)
        line((66,39),(45,43),(32,73),w=7)
        d.polygon([(29,58),(44,66),(33,97),(13,86)],fill=fg)
        if R.random()<.55:d.rectangle((64,86,102,104),fill=bg)
    elif k==2:
        line((22,142),(22,12),(109,12),(109,55),w=9)
        d.ellipse((76,26,98,48),fill=fg)
        line((40,80),(62,51),(93,69),(134,67))
        line((82,60),(60,94),(101,107),(112,142),w=16)
        line((62,94),(37,123),(12,122),w=14)
        if R.random()<.5:p=ImageOps.mirror(p)
    elif k==3:
        d.rectangle((26,17,134,113),outline=fg,width=9)
        d.ellipse((48,30,112,94),outline=fg,width=8)
        d.rounded_rectangle((73,53,87,123),6,fill=fg)
        d.polygon([(47,97),(81,112),(116,99),(117,149),(67,149)],fill=fg)
        for x in (88,100,112):line((x,91),(x,121),w=9)
    elif k==4:
        d.rectangle((26,87,134,127),fill=fg)
        for x in (40,120):
            line((x,86),(x,71))
            d.ellipse((x-23,27,x+23,73),outline=fg,width=10)
            for dx in (-22,0,22):line((x+dx,18),(x+int(dx*1.3),5),w=5)
        d.rectangle((58,99,101,112),fill=bg)
    else:
        d.ellipse((21,21,139,139),outline=fg,width=14)
        line((37,37),(123,123),w=14)
    return p

def panel(k,test):
    col=(R.randint(140,239),R.randint(0,46),R.randint(0,40))
    if k==2 or (k==4 and R.random()<.65):
        col=(R.randint(0,28),R.randint(85,174),R.randint(44,105))
    fg=(248,248,240)
    layout=R.choice(['side','tall','icon','tall','side']+(['text'] if k!=2 else []))
    if k==2:layout=R.choice(['side','side','icon','side'])
    if k==5:layout='tall'
    if layout=='text' or R.random()<.12:fg,col=col,fg
    W,H={'side':(388,160),'tall':(192,240),'icon':(176,176),'text':(320,108)}[layout]
    p=Image.new('RGB',(W,H),col)
    d=ImageDraw.Draw(p)
    d.rectangle((4,4,W-5,H-5),outline=fg,width=R.choice([2,3,5]))
    if layout!='text':
        icon=symbol(k,fg,col)
        p.paste(icon,((W-160)//2 if layout!='side' else 8,8 if layout!='side' else 0))
    if layout!='icon':
        title=R.choice(words[k]) if k<5 else R.choice(['禁止吸烟','配电室','注意安全','严禁烟火','消防通道'])
        x,y,w={'side':(270,62,207),'tall':(96,187,168),'text':(160,46,293)}[layout]
        face=fonts[-1] if test else R.choice(fonts[:-1])
        d.text((x,y),title,fill=fg,font=font(face,min(w//len(title),56)),anchor='mm')
        subtitle=english[k] if k<5 else 'DANGER'
        d.text((x,y+(31 if layout=='tall' else 39)),subtitle,fill=fg,
               font=font(face,min(int(1.5*w/len(subtitle)),23)),anchor='mm')
    return p

def generate(split,n):
    root=Path('signs')
    images=root/'images'/split
    labels=root/'labels'/split
    for d in (images,labels):d.mkdir(exist_ok=True,parents=True)
    sources=sorted((Path('doors')/split).glob('*/*.png'))
    R.shuffle(sources)
    assert len(sources)>=n
    for i,src in enumerate(sources[:n]):
        with Image.open(src) as source:
            bg=ImageOps.fit(source.convert('RGB'),(640,480),centering=(.5,R.random()))
        boxes=[]
        annotations=[]
        classes=[] if i%7==0 else [(i+j*2)%5 for j in range(R.choice([1,2,2,3]))]
        if R.random()<.5:classes.append(5)
        for k in classes:
            p=panel(k,split=='test')
            h=R.randint(40 if split=='test' else 48,180)
            w=min(320,int(h*p.width/p.height*R.uniform(.77,1.18)))
            p=p.resize((w,h),Image.Resampling.BILINEAR)
            p=ImageEnhance.Brightness(p).enhance(R.uniform(.52,1.08))
            p=p.convert('RGBA').rotate(R.uniform(-11,11),Image.Resampling.BILINEAR,expand=True)
            w,h=p.size
            for trial in range(35):
                x,y=R.randint(0,640-w),R.randint(0,480-h)
                if all(x+w<=l or x>=r or y+h<=t or y>=b for l,t,r,b in boxes):break
            else:continue
            boxes.append((x,y,x+w,y+h))
            bg.paste(p,(x,y),p)
            if k<5:annotations.append(f'{k} {(x+w/2)/640:.6f} {(y+h/2)/480:.6f} {w/640:.6f} {h/480:.6f}')
        bg=ImageEnhance.Color(bg).enhance(R.uniform(.42,1.2))
        if R.random()<.5:bg=bg.filter(ImageFilter.GaussianBlur(R.uniform(.3,1.4)))
        bg.save(images/f'{i}.jpg',quality=R.randint(55,95))
        (labels/f'{i}.txt').write_text('\n'.join(annotations))
    print(split,n,flush=True)

if __name__=='__main__':
    for s,n in [('train',770),('val',120),('test',170)]:generate(s,n)
    Path('signs.yaml').write_text('path: '+Path('signs').resolve().as_posix()+'\ntrain: images/train\nval: images/val\ntest: images/test\nnames: '+str(names)+'\n')
