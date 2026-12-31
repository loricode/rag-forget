"""Medir la búsqueda sin gastar en LLM: ¿aparece el fragmento correcto entre los k primeros?

Si la búsqueda no lo trae, ni el mejor LLM puede responder bien.
"""
import json
from dataclasses import dataclass
from pathlib import Path

from .embedder import Embedder
from .index import Hit, VectorIndex


@dataclass(frozen=True)
class Case:
    question: str
    path: str      # archivo donde está la respuesta
    contains: str  # texto que debe aparecer en el fragmento


def load_cases(file: Path) -> list[Case]:
    cases = [Case(**c) for c in json.loads(file.read_text(encoding="utf-8"))]
    if not cases:
        raise ValueError(f"No hay preguntas en {file}")
    return cases


def rank_of(case: Case, hits: list[Hit]) -> int | None:
    """Puesto (desde 1) del primer fragmento correcto, o None si no está."""
    for position, hit in enumerate(hits, start=1):
        if hit.chunk.path == case.path and case.contains in hit.chunk.text:
            return position
    return None


def evaluate(cases: list[Case], index: VectorIndex, embedder: Embedder, k: int) -> list[int | None]:
    return [rank_of(case, index.search(case.question, embedder, k)) for case in cases]


def recall(ranks: list[int | None]) -> float:
    return sum(r is not None for r in ranks) / len(ranks)


def mrr(ranks: list[int | None]) -> float:
    """Media de 1/puesto: vale 1 si el correcto sale siempre primero."""
    return sum(1 / r for r in ranks if r) / len(ranks)
