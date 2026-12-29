"""Laptop RGB collection with mouse and keyboard shortcuts. No ROS or network service required."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

if __package__:
    from .batch_tools import (Burst, KINDS, STATES, duplicate, export_dataset,
                              inspect_frame, read_jpg, valid_id)
else:
    from batch_tools import (Burst, KINDS, STATES, duplicate, export_dataset,
                             inspect_frame, read_jpg, valid_id)

SOURCES = ('D435', 'USB 0', 'USB 1', 'USB 2', '演示')


class Album:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.history = []
        self.session = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        self.dirty = False

    def next_id(self, background=False, current=''):
        prefix = 'BG' if background else 'D'
        used = {p.name.casefold() for d in ['photos', 'demo'] for p in (self.root/d).glob('*')}
        used.add(current.casefold())
        i = 1
        while f'{prefix}{i:03}'.casefold() in used:
            i += 1
        return f'{prefix}{i:03}'

    def folder(self, label):
        source, site, kind, state = label
        if not valid_id(site):
            raise ValueError('请填有效的实体门编号')
        if (state == 'no_door') != (kind == 'background'):
            raise ValueError('无门必须选择背景')
        return self.root/('demo' if source == '演示' else 'photos')/site/kind/state

    def previous(self, label):
        signatures = []
        for file in sorted(self.folder(label).glob('*.jpg'))[-60:]:
            try:
                signatures.append(inspect_frame(read_jpg(file))[1])
            except (ValueError, OSError, cv2.error):
                continue
        return signatures

    def save(self, label, item, batch='', review=False):
        source, site, kind, state = label
        folder = self.folder(label)
        if review:
            folder = self.root/'review'/'quality'/folder.relative_to(self.root)
        folder.mkdir(exist_ok=True, parents=True)
        _, stats, _, data, captured = item
        path = folder/(captured.strftime('%Y%m%d_%H%M%S_%f')+'.jpg')
        info = dict(session=self.session, time=captured.isoformat(), camera=source,
                    site=site, kind=kind, state=state, batch=batch, **stats)
        with path.open('xb') as f:
            f.write(data.tobytes())
        try:
            with path.with_suffix('.json').open('x', encoding='utf8') as f:
                json.dump(info, f, ensure_ascii=False, indent=2)
        except Exception:
            path.rename(path.with_suffix('.incomplete'))
            raise
        if not review:
            self.history.append(path)
            self.dirty |= source != '演示'
        return path

    def commit(self, batch):
        picks, rejected = batch.pick()
        if not batch.frames:
            return '没有收到新帧，请检查相机'
        stamp = batch.frames[0][-1].strftime('%Y%m%d_%H%M%S_%f')
        for item in picks:
            self.save(batch.label, item, stamp)
        notes = ' · '.join(f'{k} {v}' for k,v in rejected.most_common())
        report = self.root/('demo_logs' if batch.label[0]=='演示' else 'batch_logs')
        report.mkdir(parents=True, exist_ok=True)
        review = None
        if not picks and all(item[1]['reason'] for item in batch.frames):
            review = self.save(batch.label, max(batch.frames, key=lambda x: x[1]['score']),
                               stamp, review=True)
        (report/(stamp+'.json')).write_text(json.dumps(dict(
            label=batch.label, frames=len(batch.frames), kept=len(picks),
            skipped=rejected, review=str(review) if review else None),
            ensure_ascii=False, indent=2), encoding='utf8')
        hint = ''
        if review:
            hint = '请补拍，最佳候选已移至复核区'
        elif len(picks) < 3:
            hint = '建议换角度再拍'
        return f'本批 {len(batch.frames)} 帧，保留 {len(picks)} 张  {hint}\n{notes}'

    def undo_batch(self):
        if not self.history:
            return 0
        def batch_id(path):
            return json.loads(path.with_suffix('.json').read_text(encoding='utf8')).get('batch')
        batch = batch_id(self.history[-1])
        count = 0
        if batch:
            while self.history and batch_id(self.history[-1]) == batch:
                self.undo()
                count += 1
        return count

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
        self.dirty |= path.relative_to(self.root).parts[0] == 'photos'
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
        root.title('DoorCapture   /   门状态快采    0.5')
        root.geometry('1100x700')
        root.minsize(880, 620)
        root.configure(bg='#102535')
        self.album = Album(folder)
        self.cam = self.sample = self.batch = None
        self.last_tick = self.last_save = 0
        self.running = self.exporting = False
        self.kind, self.state = 'room', 'closed'
        self.ids = [self.album.next_id(), self.album.next_id(True)]
        self.events = queue.Queue()
        self.message = tk.StringVar(value='打开相机，选状态，按 B 拍一批')
        self.light = tk.StringVar(value='预览未开启')
        self.status = tk.StringVar()
        panel = tk.Frame(root, width=350, padx=16, pady=9, bg='#f2f6f7')
        panel.pack(side='right', fill='y')
        tk.Label(root, textvariable=self.status, fg='#d3f2e9', bg='#123646',
                 font=('', 13, 'bold'), pady=10).pack(fill='x')
        tk.Label(root, textvariable=self.message, anchor='w', justify='left', height=3,
                 fg='white', font=('', 11), wraplength=510, padx=15, bg='#123646').pack(side='bottom', fill='x')
        self.progress = ttk.Progressbar(root, maximum=100)
        self.progress.pack(side='bottom', fill='x')
        tk.Label(root, textvariable=self.light, bg='#102535', fg='#93dfce', pady=8,
                 font=('', 11)).pack(side='bottom', fill='x')
        self.view = tk.Label(root, text='D435   /   USB   /   演示', bg='#102535', fg='#bdd1d8', font=('', 17))
        self.view.pack(expand=True, fill='both')

        def row(title=''):
            if title:
                tk.Label(panel, text=title, fg='#23435b', bg='#f2f6f7',
                         font=('', 10, 'bold')).pack(anchor='w', pady=(5, 0))
            line = tk.Frame(panel, bg='#f2f6f7')
            line.pack(fill='x', pady=3)
            return line

        def btn(line, title, action, color='#dfe8ec', ink='#17374d'):
            def click():
                root.focus_set()
                if not self.exporting:
                    action()
            button = tk.Button(line, text=title, command=click, bg=color, fg=ink,
                               relief='flat', font=('', 11, 'bold'), padx=6, pady=6, takefocus=0)
            button.pack(side='left', expand=True, fill='both', padx=2)
            return button

        line = row('相机')
        self.source = ttk.Combobox(line, width=10, values=SOURCES, state='readonly', font=('', 12))
        self.source.set('演示' if demo else 'D435')
        self.source.pack(side='left', padx=3)
        self.connect = btn(line, '打开相机', self.toggle_camera)
        line = row('实体编号    ·    同一扇门请保持相同编号')
        self.site = tk.StringVar(value=self.ids[0])
        self.entry = tk.Entry(line, textvariable=self.site, font=('', 13), width=13, relief='flat')
        self.entry.pack(side='left', expand=True, fill='x', ipady=5)
        self.site.trace_add('write', lambda *_: self.pause())
        btn(line, '下一个  N', self.next_site)
        self.buttons = {}
        for title, mapping, keys in [('门型', KINDS, 'QWE4'), ('状态', STATES, '1234')]:
            for i, (key, name) in enumerate(mapping.items()):
                if i % 2 == 0:
                    line = row(('状态    ·    F1–F4 直接选状态并批拍' if title=='状态' else title) if not i else '')
                self.buttons[key] = btn(line, keys[i]+'  '+name, lambda k=key: self.choose(k))
        line = row('批次时长（秒）   ·   自动择优去重')
        self.duration = ttk.Combobox(line, values=['4','8','12','16'], width=4, state='readonly', font=('', 12))
        self.duration.set('8')
        self.duration.pack(side='left', padx=2)
        self.b = btn(line, 'B   拍一批', self.burst, '#047866', 'white')
        line = row()
        btn(line, '空格  单拍', self.shoot)
        btn(line, 'Z  撤回上张', self.undo)
        line = row('定时连拍间隔（秒）')
        self.interval = ttk.Combobox(line, values=['0.5','1','2','3'], width=4, state='readonly')
        self.interval.set('1')
        self.interval.pack(side='left')
        self.auto = btn(line, 'R  定时连拍', self.toggle_auto)
        self.filter = tk.BooleanVar(value=True)
        tk.Checkbutton(line, text='过滤', variable=self.filter, bg='#f2f6f7').pack()
        line = row()
        btn(line, '结束并划分数据集', self.export, '#174762', 'white')
        btn(line, '目录', self.folder)
        self.info = tk.Label(panel, fg='#2b5064', bg='#f2f6f7', font=('', 10), wraplength=310)
        self.info.pack(fill='x', pady=5)
        self.choose('room')
        self.entry.bind('<Return>', lambda _: root.focus_set())
        self.view.bind('<Button-1>', lambda _: root.focus_set())
        for box in [self.interval, self.duration, self.source]:
            box.bind('<<ComboboxSelected>>', lambda _: root.focus_set())
        root.bind('<KeyRelease>', self.shortcut)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(40, self.loop)
        if demo:
            self.toggle_camera()

    def shortcut(self, event):
        if self.exporting:
            return
        key = event.keysym.lower()
        if key == 'escape':
            self.pause()
            return
        if event.widget is not self.root or event.state & 0xC:
            return
        labels = dict(zip('qwe1234', ('room', 'glass', 'shutter', *STATES)))
        if key in ('f1','f2','f3','f4'):
            self.choose(labels[key[1]])
            self.burst()
        elif key == 'x':
            self.pause()
            try:
                count = self.album.undo_batch()
                self.message.set(f'本批 {count} 张已移至复核区' if count else '最近一张不属于批拍，请用 Z 撤回')
            except (OSError, ValueError) as exc:
                self.message.set(str(exc))
        elif key in labels:
            self.choose(labels[key])
        elif key in ('b', 'r', 'space', 'z', 'n'):
            dict(b=self.burst, r=self.toggle_auto, space=self.shoot,
                 z=self.undo, n=self.next_site)[key]()

    def pause(self):
        self.running = False
        self.auto.configure(text='R  定时连拍')
        self.b.configure(text='B   拍一批', bg='#047866')
        self.duration.configure(state='readonly')
        if self.batch:
            batch, self.batch = self.batch, None
            self.progress['value'] = 0
            try:
                self.message.set(self.album.commit(batch))
            except Exception as exc:
                self.message.set(f'保存出错，请检查磁盘  {exc}')

    def next_site(self):
        self.pause()
        self.site.set(self.album.next_id(self.kind == 'background', self.site.get().strip()))
        if self.kind != 'background':
            self.choose('closed')
        self.message.set('编号已更新，请确认当前状态')

    def choose(self, key):
        active = bool(self.batch)
        self.pause()
        old_bg = self.kind == 'background'
        self.ids[old_bg] = self.site.get().strip()
        if key in KINDS:
            self.kind = key
            if key == 'background':
                self.last_kind = getattr(self, 'last_kind', 'room')
                self.state = 'no_door'
            else:
                self.last_kind = key
                if self.state == 'no_door':
                    self.state = 'closed'
        else:
            self.state = key
            if key == 'no_door':
                self.kind = 'background'
            elif old_bg:
                self.kind = self.last_kind
        if old_bg != (self.kind == 'background'):
            self.site.set(self.ids[not old_bg])
        for k, button in self.buttons.items():
            on = k in (self.kind, self.state)
            button.configure(bg='#127464' if on else '#dfe8ec', fg='white' if on else '#17374d')
        if not active:
            self.message.set('按 B 拍一批，缓慢变换视角。B 或 Esc 提前结束并筛选，X 撤回整批。')

    def toggle_camera(self):
        self.pause()
        self.sample = None
        if self.cam:
            self.cam.stop.set()
            self.cam = None
            self.connect.configure(text='打开相机')
            self.source.configure(state='readonly')
            self.view.configure(image='', text='相机已关闭')
            self.light.set('预览未开启')
        else:
            self.cam = Camera(self.source.get())
            self.cam.start()
            self.source.configure(state='disabled')
            self.connect.configure(text='关闭相机')
            self.message.set('正在连接…')

    def folder(self):
        self.pause()
        if self.album.dirty:
            self.message.set('请先点“结束并划分数据集”，再更换目录')
            return
        folder = filedialog.askdirectory(initialdir=str(self.album.root))
        if folder and Path(folder) != self.album.root:
            self.album = Album(folder)
            self.ids = [self.album.next_id(), self.album.next_id(True)]
            self.site.set(self.ids[self.kind == 'background'])

    def label(self):
        if not self.cam or not self.sample or time.monotonic()-self.sample[0] > .75:
            raise ValueError('请先打开相机并确认画面正在更新')
        label = (self.cam.source, self.site.get().strip(), self.kind, self.state)
        self.album.folder(label)
        return label

    def burst(self):
        if self.batch:
            self.pause()
            return
        self.pause()
        try:
            label = self.label()
            previous = self.album.previous(label)
            self.batch = Burst(float(self.duration.get()), label, time.monotonic(), previous)
            self.duration.configure(state='disabled')
            self.b.configure(text='B   提前结束', bg='#ba4c37')
        except Exception as exc:
            self.message.set(str(exc))

    def toggle_auto(self):
        if self.running:
            self.pause()
            self.message.set('定时连拍暂停')
        else:
            self.pause()
            self.prev = []
            self.running = True
            self.auto.configure(text='R  停止连拍')
            self.shoot(True)

    def shoot(self, automatic=False):
        if self.batch:
            return
        self.last_save = time.monotonic()
        try:
            label = self.label()
            ts, frame = self.sample
            stats, sig = inspect_frame(frame)
            if automatic and self.filter.get() and (stats['reason'] or duplicate(sig, self.prev)):
                self.message.set('定时连拍跳过  '+(stats['reason'] or '近重复'))
                return
            ok, data = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 96])
            if not ok:
                raise OSError('图像编码失败')
            stats.update(width=frame.shape[1], height=frame.shape[0])
            path = self.album.save(label, (ts, stats, sig, data, datetime.now().astimezone()))
            self.prev = [sig]
            self.message.set('已保存  '+path.name)
        except Exception as exc:
            self.pause()
            self.message.set(str(exc))

    def undo_batch(self):
        if not self.history:
            return 0
        def batch_id(path):
            return json.loads(path.with_suffix('.json').read_text(encoding='utf8')).get('batch')
        batch = batch_id(self.history[-1])
        count = 0
        if batch:
            while self.history and batch_id(self.history[-1]) == batch:
                self.undo()
                count += 1
        return count

    def undo(self):
        self.pause()
        try:
            self.message.set('已移至复核区' if self.album.undo() else '本次没有可撤回图片')
        except OSError as exc:
            self.message.set(str(exc))

    def export(self, closing=False):
        if self.exporting:
            return
        self.pause()
        self.exporting = True
        self.message.set('按实体编号划分，请稍候…')

        def worker():
            try:
                result = export_dataset(self.album.root, lambda msg: self.events.put(('progress', msg)))
                self.events.put(('close' if closing else 'done', result))
            except Exception as exc:
                self.events.put(('error', str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def update_export(self):
        while not self.events.empty():
            mode, msg = self.events.get()
            self.message.set(msg.splitlines()[0])
            if mode == 'progress':
                continue
            if mode == 'error':
                messagebox.showerror('导出失败，原图仍保留', msg)
            else:
                self.album.dirty = False
                messagebox.showinfo('门状态数据集', msg)
                if mode == 'close':
                    self.root.destroy()
                    return True
            self.exporting = False

    def loop(self):
        try:
            if self.update_export():
                return
            if self.cam and self.cam.error:
                error = self.cam.error
                self.toggle_camera()
                self.message.set('相机错误  '+error)
            if self.cam and self.cam.latest:
                self.sample = self.cam.latest
                ts, frame = self.sample
                now = time.monotonic()
                if now-ts > .75:
                    self.pause()
                    self.view.configure(image='', text='图像过期，连拍已停止')
                elif ts != self.last_tick:
                    self.last_tick = ts
                    stats, sig = inspect_frame(frame)
                    hint = stats['reason'] or ('偏暗，保留有效细节' if stats['median'] < 55 else
                                               '偏亮，注意反光' if stats['median'] > 205 else '画面可用')
                    self.light.set(f"{hint}    ·    亮度 {stats['median']} / 255    ·    边缘清晰度 {stats['sharpness']:.2f}")
                    im = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    im.thumbnail((max(10, self.view.winfo_width()-6), max(10, self.view.winfo_height()-6)))
                    self.photo = ImageTk.PhotoImage(im)
                    self.view.configure(image=self.photo, text='')
                    if self.batch:
                        self.batch.add(ts, frame, stats, sig)
                    if self.running and now-self.last_save >= float(self.interval.get()):
                        self.shoot(True)
            if self.batch:
                left = self.batch.seconds - (time.monotonic()-self.batch.started)
                self.progress['value'] = 100*(1-max(0, left)/self.batch.seconds)
                self.message.set(f'还剩 {max(0, left):.1f} 秒    ·    已采 {len(self.batch.frames)} 帧    ·    保持门状态，缓慢移动')
                if left <= 0:
                    self.pause()
            self.info.configure(text=f'本次已存 {len(self.album.history)} 张  ·  正常退出自动划分\n{self.album.root}')
            self.status.set(f'{self.source.get()}     /     {self.site.get()}     /     {KINDS[self.kind]}  ·  {STATES[self.state]}')
        except Exception as exc:
            self.pause()
            self.message.set(str(exc))
        self.root.after(35, self.loop)

    def close(self):
        if self.exporting:
            return
        self.pause()
        if self.cam:
            cam = self.cam
            self.toggle_camera()
            cam.join(timeout=3)
        if self.album.dirty:
            self.export(True)
        else:
            self.root.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--demo', action='store_true')
    parser.add_argument('--out', type=Path, default=Path.home()/'Pictures'/'DoorCapture')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--export-only', action='store_true')
    args = parser.parse_args()
    if args.export_only:
        result = export_dataset(args.out)
        print(result)
        return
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
                    assert app.site.get().startswith('BG')
                    key('1')
                    assert app.site.get() == 'D001' and app.kind == 'glass'
                    key('n')
                    assert app.site.get() == 'D002'
                    key('f3')
                    assert app.batch is not None and app.batch.label[-1] == 'open'
                    root.after(1300, finish)
                except Exception:
                    app.close()
                    raise

            def finish():
                try:
                    assert len(app.batch.frames) > 2
                    app.pause()
                    assert len(app.album.history) >= 2, app.message.get()
                    assert not (app.album.root/'photos').exists()
                    assert app.album.undo_batch() and len(app.album.history) == 1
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
