"""Dall'immagine alle misure: dov'e' il nemico, come si muove, quanto si avvicina.

Tutto si ricava dai pixel. La dimensione del marcatore HUD non e' affidabile
per la distanza, quindi l'avvicinamento si misura dall'espansione dell'immagine
attorno al bersaglio (tempo all'impatto = 1 / velocita' di espansione).
"""
from dataclasses import dataclass

import cv2
import numpy as np

WIDTH = 960


def shrink(frame):
    h, w = frame.shape[:2]
    if w <= WIDTH:
        return frame
    return cv2.resize(frame, (WIDTH, round(h * WIDTH / w)), interpolation=cv2.INTER_AREA)


@dataclass
class Observation:
    t: float
    visible: bool = False
    x: float = 0.0           # -1 sinistra, +1 destra
    y: float = 0.0           # -1 alto, +1 basso
    vx: float = 0.0          # moto rispetto allo sfondo, in mezzi schermi al secondo
    vy: float = 0.0
    ttc: float | None = None           # secondi all'impatto col bersaglio
    obstacle_ttc: float | None = None  # secondi all'impatto con cio' che si ha davanti
    box: tuple | None = None           # per l'anteprima


class Vision:
    MAX_GAP = 0.6  # secondi senza vedere il marcatore prima di dichiararlo perso

    def __init__(self, cfg):
        self.cfg = cfg
        self.reset()

    def reset(self):
        self.prev = None
        self.prev_clear = None
        self.t = None
        self.pos = None
        self.seen = -1e9
        self.vel = np.zeros(2)
        self.exp_target = 0.0
        self.exp_front = 0.0

    def mask(self, frame):
        c = self.cfg
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        # differenza circolare di tinta: il rosso sta a cavallo di 0/179
        diff = np.abs(hsv[..., 0].astype(np.int16) - c.hue)
        diff = np.minimum(diff, 180 - diff)
        ok = (diff <= c.hue_tol) & (hsv[..., 1] >= c.sat * 0.55) & (hsv[..., 2] >= c.val * 0.55)
        return ok.astype(np.uint8) * 255

    def _find(self, mask, dt):
        h, w = mask.shape
        # Il marcatore e' fatto di angoli staccati: vanno uniti in un solo riquadro.
        # Il bordo evita che la chiusura si appoggi ai margini dell'immagine.
        k = 41
        joined = cv2.copyMakeBorder(mask, k, k, k, k, cv2.BORDER_CONSTANT, value=0)
        joined = cv2.morphologyEx(joined, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))[k:-k, k:-k]
        n, _, stats, centers = cv2.connectedComponentsWithStats(joined)
        best, best_d = None, 1e9
        fresh = self.pos is not None
        ref = self.pos if fresh else np.array([w / 2, h / 2])
        for i in range(1, n):
            x, y, bw, bh, area = stats[i]
            if area < 40 or not (6 <= bw <= w * 0.3 and 6 <= bh <= h * 0.4):
                continue
            if max(bw / bh, bh / bw) > 3.5:  # scritte e barre
                continue
            c = np.array([x + bw / 2, y + bh / 2])
            if not (w * 0.04 < c[0] < w * 0.96 and h * 0.05 < c[1] < h * 0.9):
                continue
            d = np.linalg.norm(c - ref)
            if fresh and d > w * (0.06 + 0.8 * dt):  # salto impossibile
                continue
            if d < best_d:
                best, best_d = (c, (x, y, bw, bh)), d
        return best

    @staticmethod
    def _flow(prev, gray, area_mask, count, win=21):
        pts = cv2.goodFeaturesToTrack(prev, count, 0.01, 5, mask=area_mask)
        if pts is None:
            return np.empty((0, 2)), np.empty((0, 2))
        new, st, _ = cv2.calcOpticalFlowPyrLK(prev, gray, pts, None, winSize=(win, win), maxLevel=3)
        back, st2, _ = cv2.calcOpticalFlowPyrLK(gray, prev, new, None, winSize=(win, win), maxLevel=3)
        a, b, r = pts.reshape(-1, 2), new.reshape(-1, 2), back.reshape(-1, 2)
        good = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm(a - r, axis=1) < 0.7)
        return a[good], b[good]

    @staticmethod
    def _expansion(a, b, dt, minimum):
        """Velocita' di espansione (1/s), oppure None se non misurabile."""
        if len(a) < minimum:
            return None
        m, inl = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=1.0)
        if m is None or inl.sum() < max(minimum, 0.5 * len(a)):
            return None
        return (float(np.hypot(m[0, 0], m[1, 0])) - 1) / dt

    @staticmethod
    def _smooth(old, new, dt, tau):
        return old + (new - old) * (1 - np.exp(-dt / tau))

    def process(self, t, frame):
        frame = shrink(frame)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape
        mask = self.mask(frame)
        dt = 0.05 if self.t is None else t - self.t
        # Dopo una pausa o un cambio di risoluzione il confronto non ha senso
        if self.prev is not None and (self.prev.shape != gray.shape or not 0 < dt < 0.5):
            self.reset()
            dt = 0.05

        if self.pos is not None and t - self.seen > self.MAX_GAP:
            self.pos = None
            self.vel[:] = 0
            self.exp_target = 0.0
        old = None if self.pos is None else self.pos.copy()
        found = self._find(mask, max(dt, t - self.seen) if old is not None else dt)
        obs = Observation(t)

        # Margine ampio: le linee del marcatore non crescono avvicinandosi e, se
        # entrano nella finestra di confronto, nascondono l'avvicinamento.
        clear = cv2.bitwise_not(cv2.dilate(mask, np.ones((13, 13), np.uint8)))
        clear[int(h * 0.88):] = 0
        bg = np.zeros(2)
        if self.prev is not None:
            # I punti si scelgono nell'immagine precedente: serve la sua maschera
            area = self.prev_clear.copy()
            if old is not None:
                cv2.circle(area, tuple(int(v) for v in old), int(w * 0.08), 0, -1)
            a, b = self._flow(self.prev, gray, area, 150)
            # Cabina e HUD restano fermi sullo schermo: non sono sfondo
            moving = np.linalg.norm(b - a, axis=1) > 0.35
            a, b = a[moving], b[moving]
            if len(a) >= 8:
                bg = np.median(b - a, axis=0)
            near = (np.abs(a[:, 0] - w / 2) < w * 0.25) & (np.abs(a[:, 1] - h / 2) < h * 0.3)
            e = self._expansion(a[near], b[near], dt, 10)
            self.exp_front = self._smooth(self.exp_front, e or 0.0, dt, 0.25)

        if found:
            c, box = found
            if self.prev is not None and old is not None:
                if self.seen == self.t:
                    v = (c - old - bg) / dt / (w / 2)
                    self.vel = self._smooth(self.vel, v, dt, 0.15)
                area = np.zeros_like(gray)
                r = int(max(box[2], box[3], w * 0.06) * 0.75)
                cv2.circle(area, tuple(int(v) for v in old), r, 255, -1)
                a, b = self._flow(self.prev, gray, cv2.bitwise_and(area, self.prev_clear), 80, win=11)
                e = self._expansion(a, b, dt, 6)
                self.exp_target = self._smooth(self.exp_target, e or 0.0, dt, 0.25)
            self.pos, self.seen = c, t
            obs.visible = True
            obs.x, obs.y = c[0] / (w / 2) - 1, c[1] / (h / 2) - 1
            obs.vx, obs.vy = float(self.vel[0]), float(self.vel[1])
            obs.box = tuple(int(v) for v in box)
            if self.exp_target > 0.12:
                obs.ttc = 1 / self.exp_target
        if self.exp_front > 0.12:
            obs.obstacle_ttc = 1 / self.exp_front
        self.prev, self.prev_clear, self.t = gray, clear, t
        return obs


def pick_color(frame, x, y):
    """Colore HSV del marcatore vicino al punto cliccato: il pixel piu' vivo."""
    patch = frame[max(0, y - 4):y + 5, max(0, x - 4):x + 5]
    hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
    h, s, v = hsv[np.argmax(hsv[:, 1] * hsv[:, 2])]
    return int(h), int(s), int(v)
