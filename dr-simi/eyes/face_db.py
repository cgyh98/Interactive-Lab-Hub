"""
Tiny face database: a few normalized embeddings per user, saved as one .npz file.
No images are stored — only 128 numbers per sample.
"""
from pathlib import Path

import numpy as np

import config


class FaceDB:
    def __init__(self, path: Path = config.DB_PATH):
        self.path = Path(path)
        self.users = {}   # name -> (N, 128) float32, rows L2-normalized
        if self.path.exists():
            with np.load(self.path) as data:
                self.users = {k: data[k].astype(np.float32) for k in data.files}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.stem + ".tmp.npz")
        np.savez(tmp, **self.users)
        tmp.replace(self.path)

    @staticmethod
    def _norm(x: np.ndarray) -> np.ndarray:
        x = np.atleast_2d(np.asarray(x, dtype=np.float32))
        return x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-9)

    def add(self, name: str, embeddings) -> int:
        name = name.strip().lower()
        if not name:
            raise ValueError("name is empty")
        new = self._norm(embeddings)
        old = self.users.get(name)
        self.users[name] = new if old is None else np.vstack([old, new])
        return len(self.users[name])

    def remove(self, name: str) -> bool:
        return self.users.pop(name.strip().lower(), None) is not None

    def names(self) -> list:
        return sorted(self.users)

    def scores(self, embedding) -> dict:
        """cosine similarity of one embedding to every user (best sample per user)"""
        e = self._norm(embedding)[0]
        return {n: float(np.max(m @ e)) for n, m in self.users.items()}

    def best_match(self, embedding, threshold: float = config.MATCH_THRESHOLD):
        """-> (name, score); name is None when no user clears the threshold"""
        s = self.scores(embedding)
        if not s:
            return None, 0.0
        name = max(s, key=s.get)
        return (name if s[name] >= threshold else None), s[name]
