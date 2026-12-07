"""
Spoken reminders on the USB speaker.

Voice: piper (natural, offline) -> espeak-ng (robotic) -> print only, whichever works first.
  piper:     pip install piper-tts      + a voice in brain/voices/ (python3 speaker_setup.py downloads it)
  espeak-ng: sudo apt install -y espeak-ng
Playback: aplay on the Pi (afplay on a Mac). Speaking happens on a background thread, so the
brain never waits for audio; lines are spoken in order.
"""
import math
import platform
import queue
import shutil
import struct
import subprocess
import tempfile
import threading
import wave
from pathlib import Path


def make_chime(path: Path, rate: int = 22050):
    """two soft notes, written once (no sound files in the repo)"""
    frames = bytearray()
    for freq, dur in ((880, 0.18), (1318.5, 0.32)):
        n = int(rate * dur)
        for i in range(n):
            env = min(1.0, i / (0.01 * rate)) * math.exp(-4 * i / n)
            frames += struct.pack("<h", int(12000 * env * math.sin(2 * math.pi * freq * i / rate)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


class SimSpeaker:
    def __init__(self, log):
        self.log = log

    def say(self, text: str):
        self.log(f'SAY  "{text}"')

    def chime(self):
        self.log("CHIME")

    def close(self):
        pass


class Speaker:
    def __init__(self, log, engine: str = "piper", voice: Path = None, device: str = None,
                 speed: float = 1.0):
        self.log, self.device, self.speed = log, device, max(0.5, min(2.0, speed))
        self.tmp = Path(tempfile.mkdtemp(prefix="drsimi_audio_"))
        self.chime_wav = self.tmp / "chime.wav"
        make_chime(self.chime_wav)
        self.player = self._find_player()
        self.engine, self._voice = self._pick_engine(engine, voice)
        log(f"speaker: voice={self.engine}, player={self.player[0] if self.player else 'none'}")
        self._q = queue.Queue()
        self._pending, self._lock = set(), threading.Lock()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    # ---------- setup ----------
    def _find_player(self):
        if platform.system() == "Darwin" and shutil.which("afplay"):
            return ["afplay"]
        if shutil.which("aplay"):
            return ["aplay", "-q"] + (["-D", self.device] if self.device else [])
        self.log("no audio player found (sudo apt install -y alsa-utils), speech will only be printed")
        return None

    def _pick_engine(self, wanted, voice):
        if wanted == "piper" and voice and Path(voice).exists():
            try:
                try:
                    from piper_tts import PiperVoice           # piper-tts >= 1.9
                except ImportError:
                    from piper import PiperVoice
                return "piper", PiperVoice.load(str(voice))
            except Exception as e:   # not installed, or a broken voice file
                self.log(f"piper not available ({e.__class__.__name__}: {e}), trying espeak-ng")
        elif wanted == "piper":
            self.log(f"piper voice not found at {voice} (run: python3 speaker_setup.py), trying espeak-ng")
        if shutil.which("espeak-ng"):
            return "espeak-ng", None
        return "print", None

    # ---------- public ----------
    def say(self, text: str):
        with self._lock:
            if text in self._pending:                       # same sentence already waiting: don't stack it
                return
            self._pending.add(text)
        self.log(f'SAY  "{text}"')
        self._q.put(("say", text))

    def chime(self):
        self._q.put(("chime", None))

    def close(self):
        self._q.put(None)
        self._t.join(timeout=10)

    # ---------- worker ----------
    def _run(self):
        while True:
            job = self._q.get()
            if job is None:
                return
            kind, text = job
            try:
                if kind == "chime":
                    self._play(self.chime_wav)
                else:
                    wav = self._synth(text)
                    if wav:
                        self._play(wav)
            except Exception as e:
                self.log(f"speaker error: {e}")
            finally:
                if kind == "say":
                    with self._lock:
                        self._pending.discard(text)     # finished: the same sentence may be said again later

    def _synth(self, text):
        out = self.tmp / "say.wav"
        if self.engine == "piper":
            with wave.open(str(out), "wb") as w:
                if hasattr(self._voice, "synthesize_wav"):      # piper-tts >= 1.3
                    self._voice.synthesize_wav(text, w, syn_config=self._piper_config())
                else:                                          # older piper-tts
                    self._voice.synthesize(text, w)
            return out
        if self.engine == "espeak-ng":
            subprocess.run(["espeak-ng", "-s", str(round(150 * self.speed)), "-w", str(out), text], check=True, capture_output=True)
            return out
        return None

    def _piper_config(self):
        """speed > 1 = faster (piper's length_scale is the inverse: < 1 = shorter words)"""
        try:
            from piper_tts import SynthesisConfig
        except ImportError:
            from piper import SynthesisConfig
        return SynthesisConfig(length_scale=1.0 / self.speed)

    def _play(self, wav):
        if self.player:
            subprocess.run(self.player + [str(wav)], check=False, capture_output=True)
