"""Combattimento finto, per provare voce e analisi senza aprire il gioco."""
import cv2
import numpy as np

W, H = 960, 540


class DemoScene:
    """NPC che ripete destra-su-sinistra-giu' e ogni tanto punta verso di te."""

    def __init__(self, rush_every=20.0, pan=0.0, seed=1):
        rng = np.random.default_rng(seed)
        self.stars = rng.uniform((-W, -H), (2 * W, 2 * H), (900, 2))
        self.lum = rng.integers(90, 230, 900)
        self.ship = cv2.resize(rng.integers(60, 230, (9, 9), np.uint8), (160, 160),
                               interpolation=cv2.INTER_CUBIC)
        self.rush_every, self.pan = rush_every, pan

    def target(self, t):
        s, leg = 1.6, 200.0
        k, f = int(t / s) % 4, (t % s) / s
        x, y = [(f, 0), (1, -f), (1 - f, -1), (0, f - 1)][k]
        dist = 6.0
        if self.rush_every:
            r = t % self.rush_every
            if r > self.rush_every - 6:
                dist = max(0.8, 6 - (r - self.rush_every + 6))
        return W / 2 - leg / 2 + x * leg, H / 2 + leg / 2 + y * leg, dist

    def frame(self, t):
        img = np.zeros((H, W, 3), np.uint8)
        off = np.array([self.pan * np.sin(t * 0.8), 0])
        for (x, y), l in zip(self.stars + off, self.lum):
            if 0 <= x < W and 0 <= y < H:
                cv2.circle(img, (int(x * 16), int(y * 16)), 24, (int(l),) * 3, -1, cv2.LINE_AA, 4)
        x, y, dist = self.target(t)
        x += off[0]
        k = 240 / dist / 160
        m = np.float32([[k, 0, x - 80 * k], [0, k, y - 80 * k]])
        ship = cv2.warpAffine(self.ship, m, (W, H))
        area = cv2.warpAffine(np.full_like(self.ship, 255), m, (W, H)) > 127
        img[area] = ship[area][:, None]
        p, r = (int(x), int(y)), 28  # il marcatore HUD ha dimensione fissa
        for sx in (-1, 1):
            for sy in (-1, 1):
                c = (p[0] + sx * r, p[1] + sy * r)
                cv2.line(img, c, (c[0] - sx * 18, c[1]), (30, 30, 235), 2)
                cv2.line(img, c, (c[0], c[1] - sy * 18), (30, 30, 235), 2)
        cv2.rectangle(img, (0, 490), (W, H), (60, 60, 60), -1)
        cv2.putText(img, "DEMO  SCM 210", (30, 60), 0, 0.7, (200, 180, 60), 2)
        return img
