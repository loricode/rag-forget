"""Paso 2: partir cada documento en fragmentos (chunks).

El modelo de embeddings resume un texto entero en UN vector. Si el fragmento es muy largo,
mezcla temas y no se parece a ninguna pregunta; si es muy corto, pierde el contexto.
Cortamos por líneas completas para poder citar `archivo:inicio-fin`.
"""
import os
from dataclasses import dataclass

from .loader import Document

MAX_CHARS = 400    # elegido midiendo 400, 600, 800 y 1200; el modelo de embeddings admite unos 1500
OVERLAP_LINES = 3  # líneas repetidas entre vecinos, por si la respuesta cae en el corte



def chunk_chars() -> int:
    """Tamaño máximo de un fragmento. Se cambia con RAG_CHUNK_CHARS y obliga a volver a indexar."""
    value = os.environ.get("RAG_CHUNK_CHARS", str(MAX_CHARS))
    if not value.isdecimal() or int(value) < 1:
        raise ValueError(f"RAG_CHUNK_CHARS={value} no es válido: debe ser un entero positivo")
    return int(value)


@dataclass(frozen=True)
class Chunk:
    path: str
    start: int    # primera línea, contando desde 1
    end: int      # última línea, incluida
    heading: str  # título de Markdown al que pertenece, o ""
    text: str

    @property
    def source(self) -> str:
        return f"{self.path}:{self.start}-{self.end}"


def _cut_quality(line: str, is_markdown: bool) -> int:
    """Qué tan bueno es cortar JUSTO ANTES de esta línea (más = mejor)."""
    if is_markdown and line.startswith("#"):
        return 3
    if not line.strip():
        return 2
    if not line[0].isspace() and line[0] not in "})]":
        return 1  # sin sangría: suele empezar una función, clase o párrafo
    return 0


def _headings(lines: list[str]) -> list[str]:
    """Título vigente en cada línea. Ignora los `#` dentro de bloques ```."""
    result, current, in_code = [], "", False
    for line in lines:
        if line.lstrip().startswith("```"):
            in_code = not in_code
        elif not in_code and line.startswith("#"):
            current = line.lstrip("#").strip()
        result.append(current)
    return result


def chunk_document(doc: Document, max_chars: int | None = None, overlap: int = OVERLAP_LINES) -> list[Chunk]:
    max_chars = max_chars or chunk_chars()
    lines = doc.text.splitlines()
    is_markdown = doc.path.lower().endswith(".md")
    headings = _headings(lines) if is_markdown else [""] * len(lines)
    chunks = []
    start = 0
    while start < len(lines):
        # 1. Avanzar mientras quepan líneas (siempre al menos una, aunque sea larguísima).
        end, size = start, 0
        while end < len(lines) and (end == start or size + len(lines[end]) + 1 <= max_chars):
            size += len(lines[end]) + 1
            end += 1
        # 2. Si queda texto, retroceder al mejor corte de la segunda mitad.
        if end < len(lines):
            middle = start + (end - start) // 2 + 1
            end = max(range(middle, end + 1), key=lambda i: (_cut_quality(lines[i], is_markdown), i))
        text = "\n".join(lines[start:end])
        if text.strip():
            chunks.append(Chunk(doc.path, start + 1, end, headings[start], text))
        if end >= len(lines):
            break
        # 3. Solapar, pero avanzando siempre para no entrar en un bucle infinito.
        start = max(end - overlap, start + 1)
    return chunks


def chunk_documents(docs: list[Document]) -> list[Chunk]:
    return [chunk for doc in docs for chunk in chunk_document(doc)]
