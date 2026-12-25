"""Impostazioni salvate nella cartella utente."""
import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path

FOLDER = Path.home() / ".dogfight-tutor"


@dataclass
class Config:
    # Colore del marcatore nemico (HSV di OpenCV: H 0-179, S e V 0-255)
    hue: int = 0
    sat: int = 220
    val: int = 230
    hue_tol: int = 8
    monitor: int = 1
    volume: int = 100
    rate: int = 3          # velocita' della voce, da -10 a 10
    predictions: bool = True

    @classmethod
    def load(cls, folder=FOLDER):
        try:
            data = json.loads((folder / "config.json").read_text("utf-8"))
            known = {f.name for f in fields(cls)}
            return cls(**{k: v for k, v in data.items() if k in known})
        except (OSError, ValueError, TypeError, AttributeError):
            return cls()

    def save(self, folder=FOLDER):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "config.json").write_text(json.dumps(asdict(self), indent=2), "utf-8")
