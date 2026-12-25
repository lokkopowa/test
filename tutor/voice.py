"""Voce di Windows. Se sta gia' parlando, un consiglio normale si salta:
detto in ritardo sarebbe sbagliato. Uno urgente interrompe la frase in corso."""
import queue
import sys
import threading


class Voice:
    def __init__(self, cfg):
        self.cfg = cfg
        self.error = None
        self.q = queue.Queue()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def say(self, advice):
        self.q.put(advice)

    def close(self):
        self.q.put(None)
        self.thread.join(timeout=2)

    def _run(self):
        try:
            if sys.platform != "win32":
                raise RuntimeError("la voce funziona solo su Windows")
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            sp = win32com.client.Dispatch("SAPI.SpVoice")
            italian = sp.GetVoices("Language=410")
            if italian.Count:
                sp.Voice = italian.Item(0)
            else:
                self.error = "manca una voce italiana in Windows, uso quella predefinita"
        except Exception as e:  # senza voce l'app continua a mostrare i consigli
            self.error = f"Voce non disponibile: {e}"
            while self.q.get() is not None:
                pass
            return
        while (advice := self.q.get()) is not None:
            try:
                sp.Volume, sp.Rate = self.cfg.volume, self.cfg.rate
                if advice.urgent:
                    sp.Speak(advice.text, 1 | 2)  # asincrona + interrompi
                elif sp.Status.RunningState != 2:  # 2 = sta parlando
                    sp.Speak(advice.text, 1)
            except Exception as e:
                self.error = f"Errore della voce: {e}"
