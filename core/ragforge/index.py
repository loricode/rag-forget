"""Paso 4: guardar los vectores y buscar los más parecidos a la pregunta.

Búsqueda exacta: compara con TODOS los fragmentos. Con miles basta y sobra; en la fase 2
lo hará pgvector y en la fase 3 tu motor en C++.
"""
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
    def __init__(self, chunks: list[Chunk], vectors: np.ndarray, model: str) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("Tiene que haber un vector por fragmento")
        self.chunks, self.vectors, self.model = chunks, vectors, model

    @classmethod
    def build(cls, chunks: list[Chunk], embedder: Embedder) -> "VectorIndex":
        if not chunks:
            raise ValueError("No hay nada que indexar: revisa la carpeta y las extensiones admitidas")
        return cls(chunks, embedder.passages(chunks), embedder.name)

    def search(self, question: str, embedder: Embedder, k: int = 6) -> list[Hit]:
        if k < 1:
            raise ValueError("k debe ser 1 o más")
        if embedder.name != self.model:
            raise ValueError(f"El índice se creó con {self.model}, no con {embedder.name}: vuelve a indexar")
        # (n, 384) @ (384,) -> n similitudes coseno, porque todos los vectores miden 1.
        scores = self.vectors @ embedder.query(question)
        best = np.argsort(-scores, kind="stable")[:k]
        return [Hit(self.chunks[i], float(scores[i])) for i in best]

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
