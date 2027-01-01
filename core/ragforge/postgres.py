"""El índice en PostgreSQL: vectores con pgvector y búsqueda por palabras, en la misma base.

Arrancar la base de datos: docker compose up -d --wait
"""
import hashlib
import os
from dataclasses import dataclass

import numpy as np
import psycopg

from .chunker import OVERLAP_LINES, Chunk, chunk_chars, chunk_document
from .embedder import Embedder
from .index import Hit
from .lexical import identifiers, words
from .loader import Document
from .search import rrf

POOL = 50  # cuántos resultados de cada lista entran en la fusión

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS files (
    path   text PRIMARY KEY,
    model  text NOT NULL,
    digest text NOT NULL  -- cambia si cambian el texto, el modelo o el troceado
);
CREATE TABLE IF NOT EXISTS chunks (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    path       text NOT NULL REFERENCES files ON DELETE CASCADE,
    start_line int  NOT NULL,
    end_line   int  NOT NULL,
    heading    text NOT NULL,
    body       text NOT NULL,
    embedding  vector(384) NOT NULL,
    terms      tsvector NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_path ON chunks (path);
"""

# 'spanish' deja la raíz de cada palabra (jugadores -> jugador) y quita las vacías (de, la, que).
# Los identificadores se añaden enteros.
TERMS = "to_tsvector('spanish', %s) || array_to_tsvector(%s::text[])"

# <=> es la distancia coseno. Sin índice HNSW compara con todos: exacto, y rápido a este tamaño.
VECTOR_SQL = """
SELECT id, 1 - (embedding <=> %(vector)s::vector) FROM chunks
ORDER BY embedding <=> %(vector)s::vector, id LIMIT %(limit)s
"""

# BM25: puntúa más las palabras raras (idf), repetirlas suma cada vez menos y los fragmentos largos
# no tienen ventaja. ts_rank, lo que trae PostgreSQL, no distingue palabras raras de comunes.
# Longitud = palabras distintas del fragmento, una aproximación suficiente.
TEXT_SQL = f"""
WITH query AS (SELECT unnest(tsvector_to_array({TERMS})) AS term),
     stats AS (SELECT count(*)::float AS n, avg(length(terms))::float AS avg_len FROM chunks),
     matches AS (
        SELECT c.id, t.lexeme, coalesce(cardinality(t.positions), 1)::float AS tf, length(c.terms) AS len
        FROM chunks c, unnest(c.terms) t
        WHERE t.lexeme IN (SELECT term FROM query)
     ),
     weights AS (
        SELECT lexeme, ln(1 + (max(n) - count(*) + 0.5) / (count(*) + 0.5)) AS idf
        FROM matches, stats GROUP BY lexeme
     )
SELECT id, sum(idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len / avg_len))) AS score
FROM matches JOIN weights USING (lexeme), stats
GROUP BY id ORDER BY score DESC, id LIMIT %s
"""


@dataclass
class SyncStats:
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    embedded: int = 0  # fragmentos cuyo vector se ha calculado


def connect(dbname: str = "ragforge") -> psycopg.Connection:
    port = os.environ.get("RAG_DB_PORT", "5433")
    try:
        # autocommit: cada orden suelta se confirma sola; las que van juntas usan transaction().
        return psycopg.connect(host="127.0.0.1", port=port, user="ragforge", dbname=dbname,
                               password=os.environ.get("RAG_DB_PASSWORD", "ragforge"),
                               connect_timeout=5, autocommit=True)
    except psycopg.OperationalError as e:
        raise ConnectionError(
            f"No puedo conectar con PostgreSQL en 127.0.0.1:{port}. "
            f"Arráncalo con: docker compose up -d --wait\n({str(e).strip()})") from e


def to_pgvector(vector: np.ndarray) -> str:
    return "[" + ",".join(f"{x:.9g}" for x in vector) + "]"  # 9 cifras: float32 sin pérdida


class PostgresStore:
    modes = ("vector", "text", "hybrid")

    def __init__(self, dbname: str = "ragforge") -> None:
        self.db = connect(dbname)
        self.db.execute(SCHEMA)

    # --- indexar ---

    def sync(self, docs: list[Document], embedder: Embedder) -> SyncStats:
        """Deja la base igual que `docs`, recalculando solo lo que ha cambiado."""
        if not docs:
            raise ValueError("No hay nada que indexar: revisa la carpeta y las extensiones admitidas")
        settings = f"{embedder.name}|{chunk_chars()}|{OVERLAP_LINES}|v1|"
        stats = SyncStats()
        known = dict(self.db.execute("SELECT path, digest FROM files").fetchall())
        for doc in docs:
            digest = hashlib.sha256((settings + doc.text).encode()).hexdigest()
            if known.pop(doc.path, None) == digest:
                stats.unchanged += 1
                continue
            # Lo lento, fuera de la transacción. Dentro, todo o nada: si el proceso cae a mitad,
            # queda la versión anterior del archivo y la próxima vez se repite.
            chunks = chunk_document(doc)
            vectors = embedder.passages(chunks)
            with self.db.transaction():
                self.db.execute("DELETE FROM files WHERE path = %s", [doc.path])  # y sus fragmentos
                self.db.execute("INSERT INTO files VALUES (%s, %s, %s)", [doc.path, embedder.name, digest])
                for chunk, vector in zip(chunks, vectors, strict=True):
                    self._insert(chunk, vector)
            stats.updated += 1
            stats.embedded += len(chunks)
        # Lo que queda en `known` estaba en la base y ya no está en la carpeta.
        self.db.execute("DELETE FROM files WHERE path = ANY(%s)", [list(known)])
        stats.removed = len(known)
        return stats

    def _insert(self, chunk: Chunk, vector: np.ndarray) -> None:
        text = f"{chunk.path} {chunk.heading}\n{chunk.text}"
        self.db.execute(
            "INSERT INTO chunks (path, start_line, end_line, heading, body, embedding, terms) "
            f"VALUES (%s, %s, %s, %s, %s, %s::vector, {TERMS})",
            [chunk.path, chunk.start, chunk.end, chunk.heading, chunk.text, to_pgvector(vector),
             words(text), identifiers(text)])

    # --- buscar ---

    def search(self, question: str, embedder: Embedder, k: int, mode: str = "vector") -> list[Hit]:
        self._check(embedder)
        if mode == "text":
            return self._load(self._by_text(question, k))
        if mode == "vector":
            return self._load(self._by_vector(question, embedder, k))
        by_vector = [i for i, _ in self._by_vector(question, embedder, max(k, POOL))]
        by_text = [i for i, _ in self._by_text(question, max(k, POOL))]
        fused = rrf([by_vector, by_text])[:k]
        # Se muestra el inverso del puesto: la puntuación de RRF no dice nada por sí sola.
        return self._load([(i, 1 / n) for n, i in enumerate(fused, start=1)])

    def has(self, path: str, contains: str) -> bool:
        row = self.db.execute("SELECT EXISTS (SELECT FROM chunks WHERE path = %s AND strpos(body, %s) > 0)",
                              [path, contains]).fetchone()
        return row[0]

    def file(self, path: str) -> list[Chunk]:
        """Los fragmentos de un archivo, en orden. Vacío si no está indexado."""
        rows = self.db.execute("SELECT path, start_line, end_line, heading, body FROM chunks WHERE path = %s "
                               "ORDER BY start_line, id", [path]).fetchall()
        return [Chunk(*row) for row in rows]

    def fingerprint(self) -> str:
        """Cambia si cambian los archivos, el modelo o el troceado."""
        return self.db.execute("SELECT md5(coalesce(string_agg(path || digest, '|' ORDER BY path), '')) "
                               "FROM files").fetchone()[0]

    def _check(self, embedder: Embedder) -> None:
        models = [m for m, in self.db.execute("SELECT DISTINCT model FROM files")]
        if not models:
            raise ValueError("La base está vacía. Ejecuta: python -m ragforge index <carpeta>")
        if models != [embedder.name]:
            raise ValueError(f"El índice usa {', '.join(models)}, no {embedder.name}: vuelve a indexar")

    def _by_vector(self, question: str, embedder: Embedder, limit: int) -> list[tuple[int, float]]:
        params = {"vector": to_pgvector(embedder.query(question)), "limit": limit}
        return self.db.execute(VECTOR_SQL, params).fetchall()

    def _by_text(self, question: str, limit: int) -> list[tuple[int, float]]:
        return self.db.execute(TEXT_SQL, [words(question), identifiers(question), limit]).fetchall()

    def _load(self, scored: list[tuple[int, float]]) -> list[Hit]:
        rows = self.db.execute(
            "SELECT id, path, start_line, end_line, heading, body FROM chunks WHERE id = ANY(%s)",
            [[i for i, _ in scored]]).fetchall()
        chunks = {row[0]: Chunk(*row[1:]) for row in rows}
        return [Hit(chunks[i], float(score)) for i, score in scored]
