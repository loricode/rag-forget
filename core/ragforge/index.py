"""Paso 4: guardar los vectores en archivos y buscar los más parecidos a la pregunta.

Búsqueda exacta: compara con TODOS los fragmentos. Con miles basta y sobra.
`postgres.py` hace lo mismo con pgvector y añade la búsqueda por palabras.
"""
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .chunker import Chunk
from .embedder import Embedder


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


class VectorIndex:
    modes = ("vector",)

    def __init__(self, chunks: list[Chunk], vectors: np.ndarray, model: str) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("Tiene que haber un vector por fragmento")
        self.chunks, self.vectors, self.model = chunks, vectors, model

    @classmethod
    def build(cls, chunks: list[Chunk], embedder: Embedder) -> "VectorIndex":
        if not chunks:
            raise ValueError("No hay nada que indexar: revisa la carpeta y las extensiones admitidas")
        return cls(chunks, embedder.passages(chunks), embedder.name)

    def search(self, question: str, embedder: Embedder, k: int = 6, mode: str = "vector") -> list[Hit]:
        if embedder.name != self.model:
            raise ValueError(f"El índice se creó con {self.model}, no con {embedder.name}: vuelve a indexar")
        # (n, 384) @ (384,) -> n similitudes coseno, porque todos los vectores miden 1.
        scores = self.vectors @ embedder.query(question)
        best = np.argsort(-scores, kind="stable")[:k]
        return [Hit(self.chunks[i], float(scores[i])) for i in best]

    def has(self, path: str, contains: str) -> bool:
        return any(c.path == path and contains in c.text for c in self.chunks)

    def file(self, path: str) -> list[Chunk]:
        """Los fragmentos de un archivo, en orden. Vacío si no está indexado."""
        return [c for c in self.chunks if c.path == path]

    def fingerprint(self) -> str:
        """Cambia si cambian los fragmentos o el modelo."""
        return hashlib.md5(repr((self.model, self.chunks)).encode()).hexdigest()

    def save(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        np.save(folder / "vectors.npy", self.vectors)
        data = {"model": self.model, "chunks": [asdict(c) for c in self.chunks]}
        (folder / "chunks.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> "VectorIndex":
        if not (folder / "chunks.json").exists():
            raise FileNotFoundError("Todavía no hay índice. Ejecuta: python -m ragforge index <carpeta>")
        data = json.loads((folder / "chunks.json").read_text(encoding="utf-8"))
        vectors = np.load(folder / "vectors.npy", allow_pickle=False)
        return cls([Chunk(**c) for c in data["chunks"]], vectors, data["model"])
