"""Tests rápidos: sin red, sin modelo real y sin LLM."""
import json

import httpx
import numpy as np
import pytest

from ragforge.chunker import Chunk, chunk_document
from ragforge.embedder import normalize
from ragforge.evaluate import Case, mrr, rank_of, recall
from ragforge.index import Hit, VectorIndex
from ragforge.llm import LLMError, OllamaLLM, make_llm
from ragforge.loader import Document, load_documents, mask_secrets
from ragforge.rag import ask, check_citations


class FakeEmbedder:
    """Cuenta palabras de un vocabulario fijo: predecible y fácil de razonar."""
    name = "fake"
    words = ("salto", "red", "sonido")

    def _vector(self, text):
        return [text.lower().count(w) + 0.01 for w in self.words]

    def passages(self, chunks):
        return normalize(np.array([self._vector(c.text) for c in chunks], dtype=np.float32))

    def query(self, text):
        return normalize(np.array(self._vector(text), dtype=np.float32))


class FakeLLM:
    def __init__(self, reply):
        self.reply = reply

    def generate(self, system, prompt):
        self.prompt = prompt
        return self.reply


CHUNKS = [Chunk("a.md", 1, 2, "", "el salto mide 6 m"), Chunk("b.md", 5, 9, "", "la red usa UDP"),
          Chunk("c.md", 1, 1, "", "el sonido se sintetiza")]


@pytest.fixture
def index():
    return VectorIndex.build(CHUNKS, FakeEmbedder())


# --- loader ---

def test_loader_skips_generated_folders_and_secrets(tmp_path):
    for name in ("README.md", "src/main.cpp", "build/x.md", "build-android/y.md", "node_modules/z.js",
                 ".git/w.txt", ".env", "clave.keystore"):
        file = tmp_path / name
        file.parent.mkdir(exist_ok=True)
        file.write_text("contenido", encoding="utf-8")
    assert [d.path for d in load_documents(tmp_path)] == ["README.md", "src/main.cpp"]


def test_loader_rejects_missing_folder(tmp_path):
    with pytest.raises(NotADirectoryError):
        load_documents(tmp_path / "nada")


@pytest.mark.parametrize("text, expected", [
    ("keytool -storepass abc123 -alias x", "keytool -storepass *** -alias x"),
    ("apksigner --ks-pass pass:abc123 --out y", "apksigner --ks-pass pass:*** --out y"),
    ('DB_PASSWORD = "abc 123"', "DB_PASSWORD = ***"),
    ("{'api_key': 'abc123'}", "{'api_key': ***}"),
    ("password = read_password()", "password = read_password()"),  # código normal: no se toca
])
def test_loader_masks_hardcoded_secrets(text, expected):
    assert mask_secrets(text) == expected


# --- chunker ---

def test_chunks_cover_every_line_and_cite_the_right_ones():
    lines = [f"línea {i} " + "x" * (i % 40) for i in range(300)]
    chunks = chunk_document(Document("a.txt", "\n".join(lines)), max_chars=400)
    covered = set()
    for c in chunks:
        assert c.text == "\n".join(lines[c.start - 1:c.end])
        assert len(c.text) <= 400
        covered.update(range(c.start, c.end + 1))
    assert covered == set(range(1, 301))
    assert all(b.start <= a.end for a, b in zip(chunks, chunks[1:]))  # hay solape


@pytest.mark.parametrize("overlap", [0, 3, 50])
def test_chunker_always_finishes(overlap):
    text = "\n".join(["y" * 900] * 5 + [""] * 5 + ["z"] * 5)
    chunks = chunk_document(Document("a.txt", text), max_chars=300, overlap=overlap)
    assert chunks[-1].end == 15


def test_markdown_prefers_headings_and_ignores_comments_in_code():
    text = "# Uno\n" + "a\n" * 30 + "```\n# comentario\n```\n## Dos\n" + "b\n" * 30
    chunks = chunk_document(Document("a.md", text), max_chars=100, overlap=0)
    assert any(c.text.startswith("## Dos") and c.heading == "Dos" for c in chunks)
    assert {c.heading for c in chunks} == {"Uno", "Dos"}


# --- index ---

def test_search_orders_by_similarity(index):
    hits = index.search("¿cómo va la red?", FakeEmbedder(), k=2)
    assert hits[0].chunk.path == "b.md"
    assert len(hits) == 2 and hits[0].score > hits[1].score


def test_index_survives_save_and_load(index, tmp_path):
    index.save(tmp_path)
    loaded = VectorIndex.load(tmp_path)
    assert loaded.chunks == index.chunks
    assert np.array_equal(loaded.vectors, index.vectors)


def test_index_rejects_another_model(index):
    other = FakeEmbedder()
    other.name = "otro"
    with pytest.raises(ValueError, match="vuelve a indexar"):
        index.search("red", other)


def test_empty_index_is_an_error():
    with pytest.raises(ValueError):
        VectorIndex.build([], FakeEmbedder())


# --- rag ---

@pytest.mark.parametrize("text, valid, invalid", [
    ("Mide 6 m [1].", [1], []),
    ("Sí [2][1], y [1, 3].", [1, 2, 3], []),
    ("Inventado [9] [0].", [], [0, 9]),
    ("Sin citas, usa sounds[i].", [], []),
])
def test_citations(text, valid, invalid):
    assert check_citations(text, total=3) == (valid, invalid)


def test_ask_sends_fragments_and_returns_sources(index):
    llm = FakeLLM("Usa UDP [1]. Y algo falso [7].")
    answer = ask("¿qué usa la red?", index, FakeEmbedder(), llm, k=2)
    assert "[1] b.md:5-9\nla red usa UDP" in llm.prompt
    assert llm.prompt.endswith("Pregunta: ¿qué usa la red?")
    assert (answer.cited, answer.invalid) == ([1], [7])


# --- evaluate ---

def test_metrics():
    hits = [Hit(c, 1.0) for c in CHUNKS]
    assert rank_of(Case("", "b.md", "UDP"), hits) == 2
    assert rank_of(Case("", "b.md", "TCP"), hits) is None
    assert recall([1, 2, None, None]) == 0.5
    assert mrr([1, 2, None, None]) == 0.375


# --- llm ---

def ollama(handler):
    return OllamaLLM("m", httpx.Client(base_url="http://test", transport=httpx.MockTransport(handler)))


def test_ollama_request_and_reply():
    def handler(request):
        body = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert [m["role"] for m in body["messages"]] == ["system", "user"]
        return httpx.Response(200, json={"message": {"content": "hola"}})
    assert ollama(handler).generate("s", "p") == "hola"


def test_ollama_errors_are_readable():
    with pytest.raises(LLMError, match="ollama pull m"):
        ollama(lambda r: httpx.Response(404)).generate("s", "p")

    def refuse(request):
        raise httpx.ConnectError("no")
    with pytest.raises(LLMError, match="No puedo conectar"):
        ollama(refuse).generate("s", "p")


def test_unknown_provider(monkeypatch):
    monkeypatch.setenv("RAG_LLM", "otro")
    with pytest.raises(LLMError, match="Opciones"):
        make_llm()
