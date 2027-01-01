"""Tests con PostgreSQL real: python -m pytest core/tests -m postgres

Usan la base `ragforge_test`, nunca la de tu índice.
"""
import os

import numpy as np
import psycopg
import pytest

from ragforge.chunker import chunk_document, chunk_documents
from ragforge.embedder import normalize
from ragforge.index import VectorIndex
from ragforge.loader import Document
from ragforge.postgres import PostgresStore, connect

pytestmark = pytest.mark.postgres

DOCS = [
    Document("README.md", "# Juego\nPueden participar varios jugadores a la vez."),
    Document("src/level.h", "constexpr float WATER_Y = -2.5f; // tocar esta altura es caer"),
    Document("src/net.h", "void send(); // l'eau \\ comillas \" y & | ! <-> :*"),
    Document("agua.txt", "agua agua agua"),
]


class HashEmbedder:
    """Vectores al azar pero siempre iguales para el mismo texto. Apunta cuántos calcula."""

    def __init__(self, name="fake"):
        self.name, self.count = name, 0

    def _vector(self, text):
        seed = int.from_bytes(text.encode()[-8:].rjust(8, b"0"), "big")
        return np.random.default_rng(seed).normal(size=384)

    def passages(self, chunks):
        self.count += len(chunks)
        return normalize(np.array([self._vector(c.text) for c in chunks], dtype=np.float32))

    def query(self, text):
        return normalize(self._vector(text).astype(np.float32))


@pytest.fixture(scope="session", autouse=True)
def database():
    with connect("postgres") as db:
        db.execute("DROP DATABASE IF EXISTS ragforge_test WITH (FORCE)")
        db.execute("CREATE DATABASE ragforge_test")


@pytest.fixture
def store():
    s = PostgresStore("ragforge_test")
    s.db.execute("TRUNCATE files CASCADE")
    yield s
    s.db.close()


def paths(hits):
    return [h.chunk.path for h in hits]


def test_vector_search_matches_numpy(store):
    docs = [Document(f"{i}.txt", f"documento número {i * 7919}") for i in range(200)]
    embedder = HashEmbedder()
    store.sync(docs, embedder)
    index = VectorIndex.build(chunk_documents(docs), embedder)
    for question in ("uno", "otra pregunta", "¿y esta?"):
        a, b = store.search(question, embedder, 10), index.search(question, embedder, 10)
        assert paths(a) == paths(b)
        assert [h.score for h in a] == pytest.approx([h.score for h in b], abs=1e-5)


def test_second_sync_computes_nothing(store):
    embedder = HashEmbedder()
    assert store.sync(DOCS, embedder).updated == 4
    before = embedder.count
    stats = store.sync(DOCS, embedder)
    assert (stats.unchanged, stats.updated, embedder.count) == (4, 0, before)


def test_only_changed_files_are_computed(store):
    embedder = HashEmbedder()
    store.sync(DOCS, embedder)
    before = embedder.count
    stats = store.sync([Document("agua.txt", "lava"), *DOCS[:3]], embedder)
    assert (stats.updated, stats.unchanged, embedder.count - before) == (1, 3, 1)
    assert store.has("agua.txt", "lava") and not store.has("agua.txt", "agua")


def test_deleted_files_disappear(store):
    store.sync(DOCS, HashEmbedder())
    assert store.sync(DOCS[:3], HashEmbedder()).removed == 1
    assert "agua.txt" not in paths(store.search("agua", HashEmbedder(), 10))


def test_empty_folder_keeps_the_index(store):
    store.sync(DOCS, HashEmbedder())
    with pytest.raises(ValueError):
        store.sync([], HashEmbedder())
    assert store.has("agua.txt", "agua")


def test_new_model_or_chunking_recomputes_everything(store, monkeypatch):
    store.sync(DOCS, HashEmbedder())
    with pytest.raises(ValueError, match="vuelve a indexar"):
        store.search("agua", HashEmbedder("otro"), 5)
    assert store.sync(DOCS, HashEmbedder("otro")).updated == 4
    before = store.fingerprint()
    monkeypatch.setenv("RAG_CHUNK_CHARS", "500")
    assert store.sync(DOCS, HashEmbedder("otro")).updated == 4
    assert store.fingerprint() != before
    before = store.fingerprint()
    monkeypatch.setenv("RAG_CHUNK_CHARS", "0")
    with pytest.raises(ValueError):
        store.sync(DOCS, HashEmbedder("otro"))
    assert store.fingerprint() == before


def test_interrupted_update_keeps_the_old_version(store, monkeypatch):
    long = Document("a.txt", "\n".join(f"línea vieja {i}" for i in range(300)))
    store.sync([long], HashEmbedder())
    new = Document("a.txt", long.text.replace("vieja", "nueva"))
    insert, calls = store._insert, []

    def fail_on_second(chunk, vector):
        calls.append(chunk)
        if len(calls) == 2:
            raise KeyboardInterrupt
        insert(chunk, vector)

    monkeypatch.setattr(store, "_insert", fail_on_second)
    with pytest.raises(KeyboardInterrupt):
        store.sync([new], HashEmbedder())
    assert store.has("a.txt", "línea vieja 299") and not store.has("a.txt", "nueva")
    monkeypatch.undo()
    assert store.sync([new], HashEmbedder()).updated == 1
    assert store.has("a.txt", "línea nueva 299") and not store.has("a.txt", "vieja")


def test_file_gives_its_fragments_in_order(store):
    doc = Document("a.txt", "\n".join(f"línea {n}" for n in range(300)))
    store.sync([doc, *DOCS], HashEmbedder())
    chunks = store.file("a.txt")
    assert chunks == chunk_document(doc) and len(chunks) > 2
    assert store.file("../a.txt") == []


def test_text_search_finds_identifiers_and_plurals(store):
    store.sync(DOCS, HashEmbedder())
    assert paths(store.search("¿Qué valor tiene WATER_Y?", HashEmbedder(), 5, "text"))[0] == "src/level.h"
    assert "README.md" in paths(store.search("jugador", HashEmbedder(), 5, "text"))


@pytest.mark.parametrize("question", ["'", "l'eau & | ! \\", "a <-> b:*", "'; DROP TABLE files; --", "¿?", "de la"])
def test_text_search_survives_special_characters(store, question):
    store.sync(DOCS, HashEmbedder())
    store.search(question, HashEmbedder(), 5, "text")
    assert len(store.search(question, HashEmbedder(), 4, "hybrid")) == 4


def test_hybrid_without_matching_words_keeps_vector_order(store):
    store.sync(DOCS, HashEmbedder())
    assert store.search("xyzzy", HashEmbedder(), 5, "text") == []
    assert paths(store.search("xyzzy", HashEmbedder(), 4, "hybrid")) == paths(store.search("xyzzy", HashEmbedder(), 4))


def test_empty_database_is_explained(store):
    with pytest.raises(ValueError, match="ragforge index"):
        store.search("agua", HashEmbedder(), 5)


def test_password_is_required():
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(host="127.0.0.1", port=os.environ.get("RAG_DB_PORT", "5433"), user="ragforge",
                        password="mala", connect_timeout=3)
