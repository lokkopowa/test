"""Decide cosa dire e quando. Poche parole, le urgenze prima di tutto."""
from dataclasses import dataclass

from .patterns import PatternLearner, classify

SAY = {"destra": "a destra", "sinistra": "a sinistra", "su": "in alto", "giu": "in basso"}


@dataclass
class Advice:
    text: str
    urgent: bool = False


def dodge(obs):
    """Lato opposto al nemico; se e' al centro, opposto a dove sta andando."""
    side = obs.x if abs(obs.x) > 0.08 else obs.vx
    return "a sinistra" if side > 0 else "a destra"


class Advisor:
    COOLDOWN = {"collisione": 1.8, "ostacolo": 2.5, "frontale": 4.0, "previsione": 1.5, "perso": 3.0}
    GAP = 1.2  # silenzio minimo tra due consigli non urgenti

    def __init__(self, learner=None, predictions=True):
        self.learner = learner or PatternLearner()
        self.predictions = predictions
        self.last = {}
        self.last_any = -1e9
        self.seen = None
        self.lost_said = True
        self.announced = False
        self.streak = {"near": 0, "front": 0, "obstacle": 0}

    def _emit(self, t, kind, text, urgent=False):
        if t - self.last.get(kind, -1e9) < self.COOLDOWN[kind]:
            return None
        if not urgent and t - self.last_any < self.GAP:
            return None
        self.last[kind] = self.last_any = t
        return Advice(text, urgent)

    def _steady(self, key, active):
        """Vero solo se la condizione regge 3 immagini di fila: niente falsi allarmi."""
        self.streak[key] = self.streak[key] + 1 if active else 0
        return self.streak[key] >= 3

    def update(self, obs):
        t = obs.t
        if obs.visible:
            if self.seen is None or t - self.seen.t > 2:
                self.learner.new_target()
            self.seen, self.lost_said = obs, False
            if self.learner.update(t, classify(obs)):
                self.announced = False

        near = self._steady("near", obs.visible and obs.ttc is not None and obs.ttc < 2.5)
        front = self._steady("front", obs.visible and obs.ttc is not None and obs.ttc < 5)
        # Il bersaglio al centro si espande anch'esso: non va contato due volte
        blocked = self._steady("obstacle", obs.obstacle_ttc is not None and obs.obstacle_ttc < 2.5
                               and not (obs.visible and abs(obs.x) < 0.3 and abs(obs.y) < 0.35))
        if near:
            return self._emit(t, "collisione", f"Collisione! Scarta {dodge(obs)}!", True)
        if blocked:
            return self._emit(t, "ostacolo", "Ostacolo davanti! Vira!", True)
        if front:
            return self._emit(t, "frontale", f"Arriva addosso, spostati {dodge(obs)}")

        if not obs.visible:
            s = self.seen
            if s and not self.lost_said and 0.6 < t - s.t < 3 and max(abs(s.x), abs(s.y)) > 0.6:
                where = ("destra" if s.x > 0 else "sinistra") if abs(s.x) >= abs(s.y) \
                    else ("giu" if s.y > 0 else "su")
                advice = self._emit(t, "perso", f"È uscito {SAY[where]}, seguilo")
                self.lost_said = advice is not None
                return advice
            return None

        if self.predictions and not self.announced:
            p = self.learner.predict(t)
            if p and p[0] in SAY and -0.2 < p[2] < 1.4:
                advice = self._emit(t, "previsione", f"Sta per andare {SAY[p[0]]}")
                self.announced = advice is not None
                return advice
        return None
