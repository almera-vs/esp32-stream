import time
import wave
from pathlib import Path


class Recorder:
    """Server-side WAV recorder for the live PCM stream (16 kHz mono 16-bit)."""

    def __init__(self, directory: str, rate: int = 16000):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.rate = rate
        self._wav = None
        self._path = None
        self._bytes = 0

    @property
    def active(self) -> bool:
        return self._wav is not None

    def start(self) -> str:
        if self.active:
            raise RuntimeError("already recording")
        name = time.strftime("rec-%Y%m%d-%H%M%S.wav")
        self._path = self.dir / name
        w = wave.open(str(self._path), "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(self.rate)
        self._wav = w
        self._bytes = 0
        return name

    def feed(self, pcm: bytes) -> None:
        if self._wav is not None:
            self._wav.writeframes(pcm)
            self._bytes += len(pcm)

    def stop(self) -> dict:
        if self._wav is None:
            raise RuntimeError("not recording")
        self._wav.close()
        info = {
            "filename": self._path.name,
            "bytes": self._bytes,
            "seconds": round(self._bytes / (2 * self.rate), 3),
        }
        self._wav = None
        self._path = None
        self._bytes = 0
        return info

    def delete(self, name: str) -> None:
        """Delete a recording by bare filename. Rejects anything that isn't a
        plain `*.wav` in our directory (no path components / traversal)."""
        if name != Path(name).name or not name.endswith(".wav"):
            raise ValueError("invalid recording name")
        p = self.dir / name
        if not p.is_file():
            raise FileNotFoundError(name)
        p.unlink()

    def list(self) -> list:
        out = []
        for p in sorted(self.dir.glob("*.wav"), reverse=True):
            st = p.stat()
            frames = max(0, st.st_size - 44)  # 44-byte WAV header
            out.append({
                "name": p.name,
                "bytes": st.st_size,
                "seconds": round(frames / (2 * self.rate), 2),
                "mtime": int(st.st_mtime),
            })
        return out
