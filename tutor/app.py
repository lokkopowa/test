"""Finestra principale. Uso: python -m tutor"""
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
import mss
import numpy as np
from PIL import Image, ImageTk

from .advisor import Advice, Advisor
from .config import FOLDER, Config
from .demo import DemoScene
from .patterns import PatternLearner
from .vision import Vision, pick_color, shrink
from .voice import Voice

FPS = 20


def screen_source(cfg, stop):
    with mss.mss() as sct:
        mon = sct.monitors[cfg.monitor if cfg.monitor < len(sct.monitors) else 1]
        while not stop.is_set():
            start = time.perf_counter()
            yield start, np.asarray(sct.grab(mon))[:, :, :3]
            stop.wait(max(0, 1 / FPS - (time.perf_counter() - start)))


def demo_source(stop):
    scene, start = DemoScene(), time.perf_counter()
    while not stop.is_set():
        t = time.perf_counter() - start
        yield t, scene.frame(t)
        stop.wait(max(0, 1 / FPS - (time.perf_counter() - start - t)))


def video_source(path, stop):
    cap = cv2.VideoCapture(path)
    try:
        if not cap.isOpened():
            raise RuntimeError("non riesco ad aprire il video")
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        start, i = time.perf_counter(), 0
        while not stop.is_set() and cap.grab():
            t = i / fps
            i += 1
            late = time.perf_counter() - start - t
            if i % max(1, round(fps / FPS)) or late > 0.2:
                continue
            ok, frame = cap.retrieve()
            if ok:
                stop.wait(max(0, -late))
                yield t, frame
    finally:
        cap.release()


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = Config.load()
        self.voice = Voice(self.cfg)
        self.learner = PatternLearner()
        self.learner.load(FOLDER / "manovre.json")
        self.events = queue.Queue()
        self.worker = self.stop = self.photo = None

        root.title("Tutor dogfight")
        root.attributes("-topmost", True)
        root.protocol("WM_DELETE_WINDOW", self.close)
        bar = ttk.Frame(root, padding=8)
        bar.pack(fill="x")
        self.go = ttk.Button(bar, text="Avvia", command=self.toggle)
        self.buttons = [
            ttk.Button(bar, text="Calibra colore", command=self.calibrate),
            ttk.Button(bar, text="Demo", command=lambda: self.start("demo", demo_source)),
            ttk.Button(bar, text="Prova un video", command=self.open_video),
        ]
        for b in [self.go, *self.buttons]:
            b.pack(side="left", padx=3)
        ttk.Button(bar, text="Prova voce", command=lambda: self.voice.say(
            Advice("Tutor pronto", True))).pack(side="left", padx=3)

        opts = ttk.Frame(root, padding=(8, 0))
        opts.pack(fill="x")
        with mss.mss() as sct:
            count = len(sct.monitors) - 1
        self.monitor = tk.IntVar(value=min(self.cfg.monitor, count))
        self.volume = tk.IntVar(value=self.cfg.volume)
        self.predict = tk.BooleanVar(value=self.cfg.predictions)
        ttk.Label(opts, text="Schermo").pack(side="left")
        ttk.Spinbox(opts, from_=1, to=count, width=3, textvariable=self.monitor,
                    state="readonly", command=self.sync).pack(side="left", padx=5)
        ttk.Label(opts, text="Volume").pack(side="left")
        ttk.Scale(opts, from_=0, to=100, variable=self.volume,
                  command=lambda _: self.sync()).pack(side="left", padx=5)
        ttk.Checkbutton(opts, text="Prevedi le manovre", variable=self.predict,
                        command=self.sync).pack(side="left", padx=5)

        self.view = ttk.Label(root)
        self.view.pack(padx=8, pady=8)
        self.advice = ttk.Label(root, text="Premi Demo per provare", font=("Segoe UI", 15))
        self.advice.pack()
        self.status = ttk.Label(root, padding=8)
        self.status.pack()
        self.poll()

    def sync(self):
        self.cfg.monitor = self.monitor.get()
        self.cfg.volume = int(self.volume.get())
        self.cfg.predictions = self.predict.get()

    def toggle(self):
        if self.worker:
            self.stop.set()
        else:
            self.start("schermo", lambda stop: screen_source(self.cfg, stop))

    def open_video(self):
        path = filedialog.askopenfilename(filetypes=[("Video", "*.mp4 *.mkv *.mov *.avi")])
        if path:
            self.start("video", lambda stop: video_source(path, stop))

    def start(self, name, source):
        if self.worker:
            return
        self.sync()
        self.stop = threading.Event()
        # La demo non deve sporcare cio' che si e' imparato, ne' usare il colore calibrato
        demo = name == "demo"
        cfg = Config() if demo else self.cfg
        learner = PatternLearner() if demo else self.learner
        self.worker = threading.Thread(target=self.run, daemon=True,
                                       args=(source, cfg, learner, self.stop))
        self.worker.start()
        self.go["text"] = "Ferma"
        self.advice["text"] = "In ascolto..."
        for b in self.buttons:
            b.state(["disabled"])

    def run(self, source, cfg, learner, stop):
        vision, advisor = Vision(cfg), Advisor(learner)
        learner.new_target()
        shown = 0.0
        try:
            for t, frame in source(stop):
                begin = time.perf_counter()
                frame = shrink(frame)
                obs = vision.process(t, frame)
                advisor.predictions = self.cfg.predictions
                advice = advisor.update(obs)
                if advice:
                    self.voice.say(advice)
                    self.events.put(("advice", advice.text))
                now = time.perf_counter()
                if now - shown > 0.2:
                    shown = now
                    self.events.put(("view", (frame, obs, learner.current, (now - begin) * 1000)))
        except Exception as e:
            self.events.put(("error", str(e)))
        self.events.put(("done", None))

    def show(self, frame, obs, move, ms):
        img = frame.copy()
        if obs.box:
            x, y, w, h = obs.box
            cv2.rectangle(img, (x - 5, y - 5), (x + w + 5, y + h + 5), (0, 255, 0), 2)
        img = cv2.resize(img, (480, round(480 * img.shape[0] / img.shape[1])))
        self.photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)))
        self.view["image"] = self.photo
        text = f"Nemico agganciato, manovra: {move or '...'}" if obs.visible else "Nessun nemico visibile"
        self.status["text"] = f"{text}   |   analisi {ms:.0f} ms"

    def poll(self):
        while not self.events.empty():
            kind, data = self.events.get()
            if kind == "advice":
                self.advice["text"] = data
            elif kind == "view":
                self.show(*data)
            elif kind == "error":
                messagebox.showerror("Tutor dogfight", data)
            elif kind == "done":
                self.worker = None
                self.go["text"] = "Avvia"
                for b in self.buttons:
                    b.state(["!disabled"])
        if self.voice.error:
            self.status["text"], self.voice.error = self.voice.error, None
        self.root.after(50, self.poll)

    def calibrate(self):
        self.sync()
        self.status["text"] = "Torna al gioco: fotografo lo schermo tra 5 secondi"
        for b in [self.go, *self.buttons]:
            b.state(["disabled"])
        self.root.after(5000, self.snapshot)

    def snapshot(self):
        for b in [self.go, *self.buttons]:
            b.state(["!disabled"])
        frame = shrink(next(screen_source(self.cfg, threading.Event()))[1])
        win = tk.Toplevel(self.root)
        win.title("Clicca sul marcatore del nemico")
        win.attributes("-topmost", True)
        photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        label = tk.Label(win, image=photo, cursor="crosshair", bd=0)
        label.image = photo
        label.pack()

        def click(e):
            hue, sat, val = pick_color(frame, e.x, e.y)
            if sat < 60 or val < 60:
                messagebox.showwarning("Calibrazione", "Punto troppo grigio o scuro: "
                                       "clicca proprio sulla linea colorata.", parent=win)
                return
            self.cfg.hue, self.cfg.sat, self.cfg.val = hue, sat, val
            self.cfg.save()
            self.status["text"] = "Colore salvato"
            win.destroy()
        label.bind("<Button-1>", click)

    def close(self):
        if self.worker:
            self.stop.set()
            self.worker.join(timeout=2)
        self.sync()
        try:
            self.cfg.save()
            self.learner.save(FOLDER / "manovre.json")
        finally:
            self.voice.close()
            self.root.destroy()


def main():
    try:  # coordinate reali con lo zoom di Windows attivo
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (ImportError, AttributeError, OSError):
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()
