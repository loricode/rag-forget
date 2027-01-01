"""Buscar: elegir el almacenamiento, combinar listas y, si se pide, reordenar."""
import os
from collections.abc import Callable
from itertools import zip_longest
from pathlib import Path
from typing import Protocol

from .embedder import Embedder
from .index import Hit, VectorIndex

MODES = ("vector", "text", "hybrid")
RERANK_POOL = 24  # cuántos resultados relee el reranker: unos 0,1 s cada uno en CPU


class Store(Protocol):
    modes: tuple[str, ...]

    def search(self, question: str, embedder: Embedder, k: int, mode: str) -> list[Hit]: ...
    def has(self, path: str, contains: str) -> bool: ...
    def fingerprint(self) -> str: ...


def rrf(rankings: list[list[int]], k: int = 60) -> list[int]:
    """Reciprocal Rank Fusion: une varias listas ordenadas usando solo los puestos.

    Cada lista aporta 1 / (k + puesto). La similitud coseno y BM25 tienen escalas distintas y no se
    pueden sumar; los puestos sí. `k` suaviza la ventaja del primero. En empate gana el que apareció antes.
    """
    scores: dict[int, float] = {}
    for ranking in rankings:
        for position, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0) + 1 / (k + position)
    return sorted(scores, key=lambda item: -scores[item])


class Reranker(Protocol):
    def scores(self, question: str, texts: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    """Lee JUNTOS la pregunta y cada fragmento: más preciso que comparar vectores, pero mucho más lento."""

    MODEL = "BAAI/bge-reranker-v2-m3-int8"  # multilingüe, 0,57 GB, licencia Apache 2.0

    def __init__(self) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        self._model = TextCrossEncoder(self.MODEL, cache_dir=str(Path.home() / ".cache" / "ragforge"))

    def scores(self, question: str, texts: list[str]) -> list[float]:
        # De uno en uno: en CPU es más rápido y la puntuación no depende de los demás textos del lote.
        return [float(s) for s in self._model.rerank(question, texts, batch_size=1)]


def retrieve(store: Store, question: str, embedder: Embedder, k: int = 6, mode: str = "vector",
             reranker: Reranker | None = None, pool: int = RERANK_POOL) -> list[Hit]:
    if k < 1 or pool < 1:
        raise ValueError("-k y --pool deben ser 1 o más")
    if mode not in store.modes:
        raise ValueError(f"El modo «{mode}» necesita PostgreSQL: usa RAG_STORE=postgres y vuelve a indexar")
    hits = store.search(question, embedder, max(k, pool) if reranker else k, mode)
    if reranker and hits:
        texts = [f"{h.chunk.path} {h.chunk.heading}\n{h.chunk.text}" for h in hits]
        rescored = [Hit(h.chunk, s) for h, s in zip(hits, reranker.scores(question, texts))]
        hits = sorted(rescored, key=lambda h: -h.score)
    return hits[:k]


def retrieve_follow_up(find: Callable[[str], list[Hit]], question: str, before: str = "") -> list[Hit]:
    """Con un turno anterior, busca dos veces y alterna los resultados, empezando por la pregunta nueva.

    «¿Y eso cómo se hace?» no tiene nada que buscar sin la anterior; y si se cambia de tema, la anterior estorba.
    Repartir los huecos cubre los dos casos.
    """
    if not before:
        return find(question)
    mixed: dict = {}  # un dict recuerda el orden y no admite repetidos
    for pair in zip_longest(find(question), find(f"{before} {question}")):
        for hit in pair:
            if hit:
                mixed.setdefault(hit.chunk, hit)
    return list(mixed.values())


def store_name() -> str:
    name = os.environ.get("RAG_STORE", "files").lower()
    if name not in ("files", "postgres"):
        raise ValueError(f"RAG_STORE={name} no existe. Opciones: files, postgres")
    return name


def open_store(data: Path) -> Store:
    if store_name() == "files":
        return VectorIndex.load(data)
    from .postgres import PostgresStore

    return PostgresStore()
