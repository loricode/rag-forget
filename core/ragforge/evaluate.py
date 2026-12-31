"""Medir la búsqueda sin gastar en LLM: ¿aparece el fragmento correcto entre los k primeros?

Si la búsqueda no lo trae, ni el mejor LLM puede responder bien.
"""
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .index import Hit


@dataclass(frozen=True)
class Case:
    question: str
    path: str      # archivo donde está la respuesta
    contains: str  # texto que debe aparecer en el fragmento
    # dev: para ajustar. test: solo para la comprobación final; si se mira antes, deja de servir.
    split: str = "dev"


@dataclass(frozen=True)
class Result:
    name: str
    ranks: list[int | None]
    seconds: float  # media por pregunta


def load_cases(file: Path, split: str = "dev") -> list[Case]:
    cases = [Case(**c) for c in json.loads(file.read_text(encoding="utf-8"))]
    cases = [c for c in cases if c.split == split]
    if not cases:
        raise ValueError(f"No hay preguntas «{split}» en {file}")
    return cases


def split_valid(cases: list[Case], has: Callable[[str, str], bool]) -> tuple[list[Case], list[Case]]:
    """Aparta las preguntas imposibles: ningún fragmento contiene la respuesta esperada."""
    valid = [c for c in cases if has(c.path, c.contains)]
    return valid, [c for c in cases if c not in valid]


def rank_of(case: Case, hits: list[Hit]) -> int | None:
    """Puesto (desde 1) del primer fragmento correcto, o None si no está."""
    for position, hit in enumerate(hits, start=1):
        if hit.chunk.path == case.path and case.contains in hit.chunk.text:
            return position
    return None


def evaluate(name: str, cases: list[Case], search: Callable[[str], list[Hit]]) -> Result:
    begin = time.perf_counter()
    ranks = [rank_of(case, search(case.question)) for case in cases]
    return Result(name, ranks, (time.perf_counter() - begin) / len(cases))


def recall(ranks: list[int | None]) -> float:
    return sum(r is not None for r in ranks) / len(ranks)


def mrr(ranks: list[int | None]) -> float:
    """Media de 1/puesto: vale 1 si el correcto sale siempre primero."""
    return sum(1 / r for r in ranks if r) / len(ranks)


def report(cases: list[Case], results: list[Result], k: int) -> str:
    """Una columna por variante con el puesto de cada pregunta, y debajo las métricas."""
    width = max(9, *(len(r.name) + 2 for r in results))

    def row(cells: list[str], label: str) -> str:
        return "".join(f"{c:>{width}}" for c in cells) + "   " + label

    lines = [row([r.name for r in results], "puesto del fragmento correcto (- = no está)")]
    lines += [row([str(r.ranks[i] or "-") for r in results], c.question) for i, c in enumerate(cases)]
    lines += ["", row([f"{recall(r.ranks):.2f}" for r in results], f"recall@{k}"),
              row([f"{mrr(r.ranks):.2f}" for r in results], "MRR"),
              row([f"{r.seconds:.2f}" for r in results], "segundos por pregunta")]
    return "\n".join(lines)
