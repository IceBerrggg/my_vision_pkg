"""Laptop RGB collection with mouse and keyboard shortcuts. No ROS or network service required."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import threading
import time
import tkinter as tk
from tkinter import filedialog, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

KINDS = {'room': '普通房间门', 'glass': '玻璃门', 'shutter': '卷帘门', 'background': '无门背景'}
STATES = {'closed': '关闭', 'semi-open': '半开', 'open': '全开', 'no_door': '无门'}
SOURCES = ('D435', 'USB 0', 'USB 1', 'USB 2', '演示')


def valid_id(value):
    return (bool(re.fullmatch(r'[A-Za-z0-9_\-\u4e00-\u9fff]{1,48}', value)) and
            not re.fullmatch('CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]', value, re.I))


def assess(frame, previous):
    gray = cv2.cvtColor(cv2.resize(frame, (320, 240)), cv2.COLOR_BGR2GRAY)
    score = float(cv2.Laplacian(gray, cv2.CV_32F).var())
    thumb = cv2.resize(gray, (48, 36), interpolation=cv2.INTER_AREA)
    diff = 255 if previous is None else float(cv2.absdiff(thumb, previous).mean())
    return round(score, 2), round(diff, 2), thumb


class Album:
    def __init__(self, root):
        self.root = Path(root)
        self.history = []
        self.session = datetime.now().strftime('%Y%m%d_%H%M%S_%f')

    def save(self, frame, source, site, kind, state, sharp, change):
        if not valid_id(site) or kind not in KINDS or state not in STATES:
            raise ValueError('门编号只允许中文、字母、数字、下划线或短横线')
        if (state == 'no_door') != (kind == 'background'):
            raise ValueError('无门必须选择背景')
        now = datetime.now().astimezone()
        folder = self.root / ('demo' if source == '演示' else 'photos') / site / kind / state
        folder.mkdir(exist_ok=True, parents=True)
        path = folder / (now.strftime('%Y%m%d_%H%M%S_%f') + '.jpg')
        ok, data = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 96])
        if not ok:
            raise OSError('无法编码图像')
        info = dict(session=self.session, time=now.isoformat(), camera=source,
                    site=site, kind=kind, state=state, width=frame.shape[1],
                    height=frame.shape[0], sharpness=sharp, change=change)
        with path.open('xb') as f:
            f.write(data.tobytes())
        try:
            with path.with_suffix('.json').open('x', encoding='utf8') as f:
                json.dump(info, f, ensure_ascii=False, indent=2)
        except Exception:
            path.rename(path.with_suffix('.incomplete'))
            raise
        self.history.append(path)
        return path

    def undo(self):
        if not self.history:
            return
        path = self.history[-1]
        dest = self.root / 'review' / path.relative_to(self.root)
        dest.parent.mkdir(exist_ok=True, parents=True)
        if dest.exists() or dest.with_suffix('.json').exists():
            raise FileExistsError('复核区存在同名文件')
        path.rename(dest)
        try:
            path.with_suffix('.json').rename(dest.with_suffix('.json'))
        except Exception:
            dest.rename(path)
            raise
        self.history.pop()
        return path


class Camera(threading.Thread):
    def __init__(self, source):
        super().__init__(daemon=True)
        self.source = source
        self.stop = threading.Event()
        self.latest = None
        self.error = ''

    def run(self):
        pipe = cap = None
        try:
            if self.source == 'D435':
                import pyrealsense2 as rs
                cfg = rs.config()
                devices = [d for d in rs.context().query_devices()
                           if 'D435' in d.get_info(rs.camera_info.name).upper()]
                if len(devices) != 1:
                    raise RuntimeError('请只连接一台 D435 并退出其他相机软件')
                cfg.enable_device(devices[0].get_info(rs.camera_info.serial_number))
                cfg.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
                pipeline = rs.pipeline()
                pipeline.start(cfg)
                pipe = pipeline
            elif self.source.startswith('USB'):
                cap = cv2.VideoCapture(int(self.source[-1]))
                if not cap.isOpened():
                    raise RuntimeError('USB 相机打开失败，请检查编号或占用')
            while not self.stop.is_set():
                if pipe is not None:
                    frame = pipe.wait_for_frames(2500).get_color_frame()
                    if not frame:
                        raise RuntimeError('未获取彩色帧')
                    bgr = np.asanyarray(frame.get_data()).copy()
                elif cap is not None:
                    ok, bgr = cap.read()
                    if not ok:
                        raise RuntimeError('USB 读帧失败')
                else:
                    bgr = np.full((480, 640, 3), 224, np.uint8)
                    x = int(220 + 110*np.sin(time.monotonic()))
                    cv2.rectangle(bgr, (x, 75), (x+180, 455), (70, 96, 118), -1)
                    cv2.putText(bgr, 'DEMO', (32, 55), 0, 1.2, (80, 80, 80), 3)
                    self.stop.wait(.04)
                self.latest = (time.monotonic(), bgr)
        except Exception as exc:
            self.error = str(exc)
        finally:
            if pipe is not None:
                pipe.stop()
            if cap is not None:
                cap.release()


class App:
    def __init__(self, root, folder, demo=False):
        self.root = root
        root.title('门状态采集  ·  D435  /  笔记本版 0.4')
        root.configure(bg='#102536')
        root.geometry('1040x690')
        root.minsize(850, 590)
        self.album = Album(folder)
        self.cam = self.prev = self.sample = None
        self.last_tick = self.last_save = 0
        self.running = False
        self.kind, self.state = 'room', 'closed'
        self.view = tk.Label(root, bg='#102536', fg='white', text='选择右侧设备，点「打开相机」', font=('', 15))
        panel = tk.Frame(root, bg='#f3f7f8', padx=15, pady=8)
        panel.pack(side='right', fill='y')
        self.message = tk.StringVar(value='图片仅保存在本机')
        tk.Label(root, textvariable=self.message, bg='#164058', fg='white', anchor='w',
                 wraplength=480, font=('', 12), padx=14, pady=10).pack(side='bottom', fill='x')
        self.view.pack(fill='both', expand=True)
        def row():
            box = tk.Frame(panel, bg='#f3f7f8')
            box.pack(fill='x', pady=3)
            return box

        def label(text):
            tk.Label(panel, text=text, bg='#f3f7f8', fg='#23435b',
                     font=('', 11, 'bold')).pack(anchor='w', pady=(5, 1))

        def btn(parent, caption, action, color='#dce6ec', ink='#12354c'):
            b = tk.Button(parent, text=caption, command=lambda: (root.focus_set(), action()), font=('', 12, 'bold'),
                          bg=color, fg=ink, relief='flat', pady=7, padx=8, takefocus=0)
            b.pack(side='left', expand=True, fill='both', padx=2)
            return b

        label('01   图像来源')
        line = row()
        self.source = ttk.Combobox(line, values=SOURCES, width=10, state='readonly', font=('', 13))
        self.source.set('演示' if demo else 'D435')
        self.source.pack(side='left', padx=3)
        self.connect = btn(line, '打开相机', self.toggle_camera)
        label('02   实体门编号  ·  输入后按 Enter')
        self.site = tk.StringVar(value='演示01' if demo else '')
        self.entry = tk.Entry(row(), textvariable=self.site, font=('', 14), relief='flat')
        self.entry.pack(fill='x', ipady=5)
        self.site.trace_add('write', lambda *_: self.pause())
        self.buttons = {}
        for title, mapping in [('03   门型', KINDS), ('04   当前状态', STATES)]:
            label(title)
            for i, (key, title) in enumerate(mapping.items()):
                if i % 2 == 0:
                    line = row()
                self.buttons[key] = btn(line, title, lambda k=key: self.choose(k))
        label('05   连拍间隔（秒）')
        line = row()
        self.interval = ttk.Combobox(line, values=['0.5', '1', '2', '3'], width=4,
                                     state='readonly', font=('', 13))
        self.interval.set('1')
        self.interval.pack(side='left')
        self.filter = tk.BooleanVar(value=True)
        tk.Checkbutton(line, text='连拍跳过模糊 / 近重复', variable=self.filter, bg='#f3f7f8').pack()
        line = row()
        btn(line, '拍一张', self.shoot, '#087c70', 'white')
        self.auto = btn(line, '开始连拍', self.toggle_auto, '#195684', 'white')
        line = row()
        btn(line, '撤回上张', self.undo)
        btn(line, '更换目录', self.folder)
        self.info = tk.Label(panel, bg='#f3f7f8', fg='#174256', font=('', 10), wraplength=290)
        self.info.pack(pady=4)
        self.choose('room')
        self.entry.bind('<Return>', lambda _: root.focus_set())
        self.view.bind('<Button-1>', lambda _: root.focus_set())
        root.bind('<KeyRelease>', self.shortcut)
        root.bind('<Escape>', lambda e: self.pause())
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(45, self.loop)
        if demo:
            self.toggle_camera()

    def shortcut(self, event):
        if event.widget is not self.root or event.state & 0xC:
            return
        key = event.keysym.lower()
        labels = dict(zip('qwe1234', ('room', 'glass', 'shutter', *STATES)))
        if key in labels:
            self.choose(labels[key])
        elif key == 'space':
            self.shoot()
        elif key == 'r':
            self.toggle_auto()
        elif key == 'z':
            self.undo()

    def pause(self):
        self.running = False
        self.auto.configure(text='开始连拍', bg='#195684')
        self.prev = None

    def choose(self, key):
        self.pause()
        if key in KINDS:
            self.kind = key
            if key == 'background':
                self.state = 'no_door'
            elif self.state == 'no_door':
                self.state = 'closed'
        else:
            self.state = key
            if key == 'no_door':
                self.kind = 'background'
            elif self.kind == 'background':
                self.kind = 'room'
        for k, b in self.buttons.items():
            active = k in (self.kind, self.state)
            b.configure(bg='#147366' if active else '#dce6ec', fg='white' if active else '#12354c')
        self.message.set(f'单拍模式   {KINDS[self.kind]} · {STATES[self.state]}')

    def toggle_camera(self):
        self.pause()
        self.sample = None
        if self.cam:
            self.cam.stop.set()
            self.cam = None
            self.connect.configure(text='打开相机')
            self.source.configure(state='readonly')
            self.view.configure(image='', text='相机已关闭')
        else:
            self.cam = Camera(self.source.get())
            self.cam.start()
            self.source.configure(state='disabled')
            self.connect.configure(text='关闭相机')
            self.message.set('正在连接…')

    def folder(self):
        self.pause()
        path = filedialog.askdirectory()
        if path and Path(path) != self.album.root:
            self.album = Album(path)

    def toggle_auto(self):
        if self.running:
            self.pause()
            self.message.set('连拍已暂停')
        elif self.shoot():
            self.running = True
            self.auto.configure(text='停止连拍', bg='#b84533')

    def shoot(self, automatic=False):
        now = time.monotonic()
        self.last_save = now
        if self.sample is None or now - self.sample[0] > .75:
            self.pause()
            self.message.set('没有新画面，请检查连接')
            return False
        frame = self.sample[1]
        sharp, change, thumb = assess(frame, self.prev)
        if automatic and self.filter.get() and (sharp < 18 or change < 5):
            self.message.set('连拍中 · 已跳过' + ('低清晰度' if sharp < 18 else '相似画面'))
            return False
        try:
            path = self.album.save(frame, self.cam.source, self.site.get().strip(),
                                   self.kind, self.state, sharp, change)
        except Exception as exc:
            self.pause()
            self.message.set(str(exc))
            return False
        self.prev = thumb
        self.message.set(f'已保存   {KINDS[self.kind]} · {STATES[self.state]}   {path.name}')
        return True

    def undo(self):
        self.pause()
        try:
            path = self.album.undo()
            self.message.set(f'已移到复核区   {path.name}' if path else '本次没有可撤回图片')
        except OSError as exc:
            self.message.set(str(exc))

    def loop(self):
        try:
            if self.cam and self.cam.error:
                self.message.set('相机错误  ' + self.cam.error)
                self.toggle_camera()
            if self.cam and self.cam.latest:
                self.sample = self.cam.latest
                ts, frame = self.sample
                if time.monotonic() - ts > .75:
                    self.pause()
                    self.view.configure(image='', text='图像已过期，连拍已停止')
                elif ts != self.last_tick:
                    self.last_tick = ts
                    im = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    im.thumbnail((max(10, self.view.winfo_width()-6), max(10, self.view.winfo_height()-6)))
                    self.photo = ImageTk.PhotoImage(im)
                    self.view.configure(image=self.photo, text='')
                    if self.running and time.monotonic()-self.last_save >= float(self.interval.get()):
                        self.shoot(automatic=True)
            self.info.configure(text=f'已拍 {len(self.album.history)} 张 · 空格单拍 / R 连拍 / Z 撤回\nQ W E 门型 · 1–4 状态 · Esc 暂停\n{self.album.root}')
        finally:
            self.root.after(50, self.loop)

    def close(self):
        if self.cam:
            self.cam.stop.set()
            self.cam.join(timeout=3)
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--demo', action='store_true')
    parser.add_argument('--out', type=Path, default=Path.home()/'Pictures'/'DoorCapture')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    root = tk.Tk()
    if args.self_test:
        root.withdraw()
        import pyrealsense2 as rs
        assert rs.pipeline
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            app = App(root, temp, True)
            def test():
                try:
                    from types import SimpleNamespace
                    def key(k, widget=root):
                        app.shortcut(SimpleNamespace(keysym=k, state=0, widget=widget))
                    key('2', app.entry)
                    assert app.state == 'closed'
                    key('w')
                    key('2')
                    key('space')
                    assert app.kind == 'glass'
                    assert app.album.history[-1].parent.name == 'semi-open'
                    key('z')
                    assert not app.album.history
                    key('r')
                    assert app.running and len(app.album.history) == 1
                    key('4')
                    assert not app.running and app.kind == 'background'
                    args.out.mkdir(parents=True, exist_ok=True)
                    (args.out/'capture_test.txt').write_text('ok', encoding='utf8')
                finally:
                    app.close()
            root.after(650, test)
    else:
        App(root, args.out, args.demo)
    root.mainloop()


if __name__ == '__main__':
    main()
