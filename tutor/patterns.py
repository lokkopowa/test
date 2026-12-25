"""Impara in che ordine gli NPC concatenano le manovre e prevede la prossima."""
import json
from collections import Counter, defaultdict, deque
from statistics import median


def classify(obs):
    if abs(obs.vx) < 0.12 and abs(obs.vy) < 0.12:
        return "dritto"
    if abs(obs.vx) >= abs(obs.vy):
        return "destra" if obs.vx > 0 else "sinistra"
    return "giu" if obs.vy > 0 else "su"


class PatternLearner:
    HOLD = 0.2      # una manovra deve durare almeno cosi' per contare
    MIN_SEEN = 3
    MIN_CONF = 0.6

    def __init__(self):
        self.next = defaultdict(Counter)                    # contesto -> manovra seguente
        self.durations = defaultdict(lambda: deque(maxlen=30))
        self.new_target()

    def new_target(self):
        """Nemico nuovo: la sequenza riparte, l'esperienza resta."""
        self.history = []
        self.current = None
        self.since = 0.0
        self.candidate = None
        self.cand_since = 0.0
        self.partial = True

    def update(self, t, move):
        """Restituisce True quando inizia una manovra nuova."""
        if move == self.current:
            self.candidate = None
            return False
        if move != self.candidate:
            self.candidate, self.cand_since = move, t
        if t - self.cand_since < self.HOLD:
            return False
        if self.current is not None:
            if not self.partial:  # della prima manovra non si conosce l'inizio
                self.durations[self.current].append(self.cand_since - self.since)
            self.partial = False
            for n in (1, 2):
                if len(self.history) >= n:
                    self.next[tuple(self.history[-n:])][move] += 1
        self.history = (self.history + [move])[-4:]
        self.current, self.since, self.candidate = move, self.cand_since, None
        return True

    def predict(self, t):
        """(manovra, probabilita', secondi mancanti) oppure None."""
        if self.current is None or not self.durations[self.current]:
            return None
        for n in (2, 1):
            seen = self.next.get(tuple(self.history[-n:])) if len(self.history) >= n else None
            if seen and sum(seen.values()) >= self.MIN_SEEN:
                move, k = seen.most_common(1)[0]
                p = k / sum(seen.values())
                if p >= self.MIN_CONF:
                    return move, p, median(self.durations[self.current]) - (t - self.since)
        return None

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "next": {",".join(k): dict(v) for k, v in self.next.items()},
            "durations": {k: list(v) for k, v in self.durations.items()},
        }), "utf-8")

    def load(self, path):
        try:
            data = json.loads(path.read_text("utf-8"))
            nxt = {tuple(k.split(",")): Counter(v) for k, v in data["next"].items()}
            dur = {k: [float(x) for x in v] for k, v in data["durations"].items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return
        self.next.update(nxt)
        for k, v in dur.items():
            self.durations[k].extend(v)
