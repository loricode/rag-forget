"""Tests rápidos: sin red, sin modelo real y sin LLM."""
import json

import httpx
import numpy as np
import pytest

import ragforge.__main__ as cli
from ragforge.chunker import Chunk, chunk_chars, chunk_document
from ragforge.embedder import normalize
from ragforge.evaluate import Case, evaluate, load_cases, mrr, rank_of, recall, report, split_valid
from ragforge.index import Hit, VectorIndex
from ragforge.lexical import identifiers, words
from ragforge.llm import LLMError, OllamaLLM, Reply, make_llm
from ragforge.loader import Document, load_documents, mask_secrets
from ragforge.rag import ask, check_citations, fit_budget
from ragforge.search import open_store, retrieve, rrf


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
        return Reply(self.reply)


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


def test_chunk_size_is_configurable(monkeypatch):
    doc = Document("a.txt", "\n".join(["línea de prueba"] * 200))
    monkeypatch.setenv("RAG_CHUNK_CHARS", "600")
    assert 300 < max(len(c.text) for c in chunk_document(doc)) <= 600
    for bad in ("0", "-5", "mil", ""):
        monkeypatch.setenv("RAG_CHUNK_CHARS", bad)
        with pytest.raises(ValueError, match="entero positivo"):
            chunk_chars()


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
    answer = ask("¿qué usa la red?", index.search("¿qué usa la red?", FakeEmbedder(), k=2), llm)
    assert "[1] b.md:5-9\nla red usa UDP" in llm.prompt
    assert llm.prompt.endswith("Pregunta: ¿qué usa la red?")
    assert (answer.cited, answer.invalid) == ([1], [7])


def test_budget_keeps_whole_fragments_in_order():
    hits = [Hit(Chunk("a", i, i, "", "x" * 1000), 1.0) for i in range(1, 5)]
    assert fit_budget(hits, 2400) == hits[:2]
    assert fit_budget(hits, 2000) == hits[:2]
    assert fit_budget(hits, 10) == hits[:1]
    assert fit_budget(hits, 99999) == hits
    assert ask("?", fit_budget(hits, 2400), FakeLLM("Sí [3].")).invalid == [3]  # excluido = inventado
    with pytest.raises(ValueError):
        fit_budget(hits, 0)


# --- evaluate ---

def test_metrics():
    hits = [Hit(c, 1.0) for c in CHUNKS]
    assert rank_of(Case("", "b.md", "UDP"), hits) == 2
    assert rank_of(Case("", "b.md", "TCP"), hits) is None
    assert recall([1, 2, None, None]) == 0.5
    assert mrr([1, 2, None, None]) == 0.375


def test_test_questions_are_only_used_on_request(tmp_path):
    file = tmp_path / "e.json"
    base = {"path": "a.md", "contains": "x"}
    file.write_text(json.dumps([{"question": "1", "split": "dev", **base},
                                {"question": "2", "split": "test", **base}]), encoding="utf-8")
    assert [c.question for c in load_cases(file)] == ["1"]
    assert [c.question for c in load_cases(file, "test")] == ["2"]
    file.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError):
        load_cases(file)


def test_impossible_questions_are_set_apart(index):
    good, bad = Case("", "b.md", "UDP"), Case("", "b.md", "TCP")
    assert split_valid([good, bad], index.has) == ([good], [bad])


def test_report_has_a_column_per_variant():
    cases = [Case("¿red?", "b.md", "UDP")]
    hits = [Hit(c, 1.0) for c in CHUNKS]
    text = report(cases, [evaluate("uno", cases, lambda q: hits), evaluate("dos", cases, lambda q: [])], k=3)
    assert text.splitlines()[0].split()[:2] == ["uno", "dos"]
    assert text.splitlines()[1].split() == ["2", "-", "¿red?"]


# --- search ---

def test_words_and_identifiers():
    assert words("¿Cómo? stepBoss(p.pos) & WATER_Y | 'x'") == "Como step Boss p pos WATER Y x"
    assert identifiers("WATER_Y usa stepBoss y Level en _x") == ["stepboss", "water_y"]


def test_rrf():
    assert rrf([[1, 2, 3], [9, 2, 8]])[0] == 2     # en las dos listas gana a estar primero en una
    assert rrf([[3, 1, 2], []]) == [3, 1, 2]       # una lista vacía no cambia el orden
    assert sorted(rrf([[1, 2], [2, 1]])) == [1, 2]  # sin duplicados


class FakeReranker:
    def scores(self, question, texts):
        return [float("sonido" in t) for t in texts]


def test_reranker_reorders_the_pool_and_keeps_sources(index):
    assert retrieve(index, "red", FakeEmbedder(), k=1)[0].chunk.path == "b.md"
    hits = retrieve(index, "red", FakeEmbedder(), k=1, reranker=FakeReranker())
    assert [h.chunk.source for h in hits] == ["c.md:1-1"]


def test_pool_limits_what_the_reranker_reads(index):
    order = [h.chunk.path for h in index.search("red", FakeEmbedder(), k=3)]
    assert order[2] == "c.md"  # el que prefiere el reranker va tercero: con pool=2 no llega a leerlo
    hits = retrieve(index, "red", FakeEmbedder(), k=1, reranker=FakeReranker(), pool=2)
    assert hits[0].chunk.path == "b.md"


def test_reranker_is_only_loaded_on_request(index, tmp_path, monkeypatch, capsys):
    loaded = []

    def load():
        loaded.append(True)
        return FakeReranker()

    index.save(tmp_path)
    monkeypatch.delenv("RAG_STORE", raising=False)
    monkeypatch.setattr(cli, "E5Embedder", FakeEmbedder)
    monkeypatch.setattr(cli, "CrossEncoderReranker", load)
    command = ["ragforge", "--data", str(tmp_path), "search", "red", "-k", "1"]
    monkeypatch.setattr("sys.argv", command)
    assert cli.main() == 0 and not loaded
    monkeypatch.setattr("sys.argv", [*command, "--rerank"])
    assert cli.main() == 0 and loaded


def test_retrieve_rejects_bad_arguments(index):
    with pytest.raises(ValueError, match="PostgreSQL"):
        retrieve(index, "red", FakeEmbedder(), mode="hybrid")
    with pytest.raises(ValueError, match="deben ser"):
        retrieve(index, "red", FakeEmbedder(), k=0)


def test_postgres_off_is_explained_and_does_not_fall_back(index, tmp_path, monkeypatch):
    index.save(tmp_path)
    monkeypatch.setenv("RAG_STORE", "postgres")
    monkeypatch.setenv("RAG_DB_PORT", "1")
    with pytest.raises(ConnectionError, match="docker compose up"):
        open_store(tmp_path)


# --- llm ---

def ollama(handler):
    return OllamaLLM("m", httpx.Client(base_url="http://test", transport=httpx.MockTransport(handler)))


def test_ollama_request_and_reply():
    def handler(request):
        body = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert [m["role"] for m in body["messages"]] == ["system", "user"]
        return httpx.Response(200, json={"message": {"content": "hola"}, "prompt_eval_count": 30,
                                         "prompt_eval_duration": 2_000_000_000, "eval_count": 5, "eval_duration": 1})
    reply = ollama(handler).generate("s", "p")
    assert (reply.text, reply.usage.read_tokens, reply.usage.read_seconds) == ("hola", 30, 2.0)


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
