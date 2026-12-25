import pytest

from tutor.advisor import Advisor
from tutor.config import Config
from tutor.demo import DemoScene
from tutor.patterns import PatternLearner
from tutor.vision import Vision


def play(scene, seconds, learner=None, fps=20):
    v, a = Vision(Config()), Advisor(learner)
    obs, said = [], []
    for i in range(int(seconds * fps)):
        t = i / fps
        o = v.process(t, scene.frame(t))
        obs.append(o)
        if (adv := a.update(o)):
            said.append((t, adv.text))
    return obs, said, a


@pytest.mark.parametrize("pan", [0, 60])
def test_segue_e_prevede(pan):
    obs, said, a = play(DemoScene(rush_every=0, pan=pan), 40)
    assert sum(o.visible for o in obs) > 0.95 * len(obs)
    # aggancia tutto il marcatore (56 px), non uno dei suoi angoli
    assert all(50 < o.box[2] < 70 and 50 < o.box[3] < 70 for o in obs if o.visible)
    order = ["destra", "su", "sinistra", "giu"]
    says = {"a destra": 0, "in alto": 1, "a sinistra": 2, "in basso": 3}
    pred = [(t, s) for t, s in said if s.startswith("Sta per")]
    assert len(pred) >= 8, said
    good = 0
    for t, s in pred:
        # la manovra annunciata deve iniziare dopo la frase ed entro 1,6 s
        good += int(t / 1.6 + 1) % 4 == says[s.removeprefix("Sta per andare ")]
    assert good >= 0.85 * len(pred), pred
    assert not [s for _, s in said if "ollisione" in s or "Ostacolo" in s], said
    assert set(order) <= set(a.learner.durations)


def test_avvisa_prima_dello_scontro():
    # avvicinamento da t=14; distanza d = 20 - t, impatto teorico a t=20
    _, said, _ = play(DemoScene(), 20)
    hits = [t for t, s in said if s.startswith("Collisione")]
    assert hits and 16.5 < hits[0] < 19, said


def test_schermo_nero_silenzio():
    import numpy as np
    v, a = Vision(Config()), Advisor()
    for i in range(60):
        assert a.update(v.process(i / 20, np.zeros((540, 960, 3), np.uint8))) is None


def test_salva_e_ricarica(tmp_path):
    a = PatternLearner()
    for i, m in enumerate(["su", "giu"] * 40):
        for k in range(10):
            a.update(i + k / 10, m)
    a.save(tmp_path / "m.json")
    b = PatternLearner()
    b.load(tmp_path / "m.json")
    assert b.next == a.next and dict(b.durations) == dict(a.durations)
    (tmp_path / "m.json").write_text("rotto")
    PatternLearner().load(tmp_path / "m.json")


@pytest.mark.parametrize("fps", [8, 12, 30])
def test_scontro_a_fps_diversi(fps):
    scene, v, a, said = DemoScene(), Vision(Config()), Advisor(), []
    for i in range(12 * fps, 20 * fps):
        # tempi irregolari come nella cattura reale
        t = i / fps + (i % 3) * 0.2 / fps
        if (adv := a.update(v.process(t, scene.frame(t)))):
            said.append((t, adv.text))
    hits = [t for t, s in said if s.startswith("Collisione")]
    assert hits and hits[0] < 19.2, said
