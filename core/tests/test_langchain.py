"""La versión con LangChain frente a la propia, con un Ollama simulado en un servidor local."""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from test_ragforge import CHUNKS, FakeEmbedder

import ragforge.__main__ as cli
from ragforge import rag
from ragforge.chunker import Chunk
from ragforge.index import Hit, VectorIndex
from ragforge.llm import LLMError, OllamaLLM

pytest.importorskip("langchain_ollama", reason='falta LangChain: pip install -e "core[langchain]"')
from ragforge import langchain_rag as lc  # noqa: E402
from ragforge.loader import Document  # noqa: E402

HITS = [Hit(c, 0.5) for c in CHUNKS]


class FakeOllama:
    """Responde en orden lo que hay en `replies` y guarda cada petición."""

    def __init__(self, *replies, status=200):
        self.replies, self.status, self.requests = list(replies), status, []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                body = raw if fake.status == 202 else json.loads(raw)  # LangSmith no envía JSON simple
                fake.requests.append(body)
                data = {"error": "no está"} if fake.status != 200 else {
                    "model": body["model"], "created_at": "2026-01-01T00:00:00Z", "done": True, "done_reason": "stop",
                    "message": fake.message(fake.replies.pop(0)),
                    "prompt_eval_count": 10, "prompt_eval_duration": 2_000_000_000,
                    "eval_count": 5, "eval_duration": 1_000_000_000}
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(data).encode() + b"\n")

            do_GET = do_PATCH = do_POST

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    @staticmethod
    def message(reply):
        """Un texto o, si es una tupla, la petición de una herramienta: (nombre, argumentos)."""
        if isinstance(reply, str):
            return {"role": "assistant", "content": reply}
        name, arguments = reply
        return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": arguments}}]}

    def llm(self):
        return OllamaLLM("m", httpx.Client(base_url=self.url))

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def fake():
    servers = []

    def make(*replies, **options):
        servers.append(FakeOllama(*replies, **options))
        return servers[-1]
    yield make
    for server in servers:
        server.close()


# --- equivalencia ---

def test_same_request_and_answer_as_native(fake):
    braces = Hit(Chunk("a.cpp", 1, 3, "", 'int f() { return {x}; } // {question} "{{"'), 1.0)
    server = fake("La red usa UDP [2]. Y esto no [9].", "La red usa UDP [2]. Y esto no [9].")
    native = rag.ask("¿qué usa la {red}?", [braces, *HITS], server.llm())
    chain = lc.ask("¿qué usa la {red}?", [braces, *HITS], server.llm())
    assert chain == native and chain.invalid == [9]
    url = str(server.llm().client.base_url)
    assert lc._chat_model("m", url) is lc._chat_model("m", url)  # crear uno por pregunta añadía 0,5 s
    ours, theirs = server.requests
    assert (theirs["model"], theirs["options"]) == (ours["model"], ours["options"])
    assert [(m["role"], m["content"]) for m in theirs["messages"]] == [(m["role"], m["content"]) for m in ours["messages"]]


def test_empty_answer_is_retried_once_like_native(fake):
    server = fake("[1]", "[2].", "[1]", "[2].")
    assert lc.ask("?", HITS, server.llm()) == rag.ask("?", HITS, server.llm())
    assert len(server.requests) == 4
    assert server.requests[1]["messages"][1]["content"] == server.requests[3]["messages"][1]["content"]


def test_provider_errors_are_understandable(fake):
    with pytest.raises(LLMError, match="ollama pull m"):
        lc.ask("?", HITS, fake(status=404).llm())
    with pytest.raises(LLMError, match="No puedo conectar"):
        lc.ask("?", HITS, OllamaLLM("m", httpx.Client(base_url="http://127.0.0.1:9")))

    class Other:
        model = "x"
    with pytest.raises(LLMError, match="solo está preparada para Ollama"):
        lc.ask("?", HITS, Other())


# --- privacidad ---

ASK = """
import sys, httpx
{extra}
from ragforge.index import Hit
from ragforge.chunker import Chunk
from ragforge.llm import OllamaLLM
from ragforge import langchain_rag as lc
{after}
lc.ask("?", [Hit(Chunk("a", 1, 1, "", "secreto"), 1.0)], OllamaLLM("m", httpx.Client(base_url=sys.argv[1])))
from langchain_core.tracers.langchain import wait_for_all_tracers
wait_for_all_tracers()
"""


@pytest.mark.parametrize("extra, after, sent", [
    ("", "", False),
    ("import langchain_core.tracers.langchain", "", False),  # LangChain ya estaba importado
    ("", "try: from ragforge import agent as lc\nexcept ImportError: pass", False),
    # Control: si se quita el bloqueo, las trazas SÍ llegan. Sin esto el test no probaría nada.
    ("", "import langsmith; langsmith.configure(enabled=True)", True),
])
def test_nothing_is_sent_to_langsmith(fake, extra, after, sent):
    cloud, server = fake(status=202), fake("Sí [1]")  # cloud acepta cualquier cosa y la cuenta
    env = {**os.environ, "LANGSMITH_TRACING": "true", "LANGCHAIN_TRACING_V2": "true", "LANGSMITH_API_KEY": "x",
           "LANGSMITH_ENDPOINT": cloud.url, "LANGCHAIN_ENDPOINT": cloud.url}
    done = subprocess.run([sys.executable, "-c", ASK.format(extra=extra, after=after), server.url], env=env,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert bool(cloud.requests) is sent


def test_native_does_not_import_langchain():
    code = "import sys, ragforge.__main__; print([m for m in sys.modules if m.startswith('lang')])"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip() == "[]"


# --- versión básica ---

def test_basic_chunks_point_to_their_lines(monkeypatch):
    monkeypatch.setenv("RAG_CHUNK_CHARS", "120")
    text = "\n".join(f"int f{i}() {{\n    return {i};\n}}\n" for i in range(40))
    lines = text.split("\n")
    chunks = lc.split_file(Document("a.cpp", text))
    assert len(chunks) > 5 and all(len(c.text) <= 120 for c in chunks)
    for c in chunks:
        assert c.text in "\n".join(lines[c.start - 1:c.end])
        assert c.text.split("\n")[0].strip() in lines[c.start - 1]


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "proyecto"
    folder.mkdir()
    (folder / "a.md").write_text("# Uno\n\nel salto mide 6 m\n", encoding="utf-8")
    (folder / "b.ps1").write_text('la red usa UDP\n$password = "clave-real"\n', encoding="utf-8")
    return folder


def test_basic_store_searches_and_keeps_secrets_masked(project):
    store = lc.BasicStore(project, FakeEmbedder())
    hit, = store.search("¿salto?", FakeEmbedder(), k=1)
    assert hit.chunk.path == "a.md" and "6 m" in hit.chunk.text and hit.score == pytest.approx(1)
    assert store.has("b.ps1", "UDP") and not any("clave-real" in c.text for c in store.chunks)
    assert len(store.search("¿red?", FakeEmbedder(), k=50)) == len(store.chunks)


# --- línea de comandos ---

@pytest.fixture
def run(tmp_path, monkeypatch):
    VectorIndex.build(CHUNKS, FakeEmbedder()).save(tmp_path)
    monkeypatch.delenv("RAG_STORE", raising=False)
    monkeypatch.setattr(cli, "E5Embedder", FakeEmbedder)

    def go(llm, *argv):
        monkeypatch.setattr(cli, "make_llm", lambda: llm)
        monkeypatch.setattr("sys.argv", ["ragforge", "--data", str(tmp_path), *map(str, argv)])
        return cli.main()
    return go


def test_ask_with_debug(run, fake, capsys):
    assert run(fake("Usa UDP [1]").llm(), "ask", "¿red?", "--pipeline", "langchain", "--debug") == 0
    shown = capsys.readouterr()
    assert "Usa UDP [1]" in shown.out and "b.md:5-9" in shown.out
    for step in ("buscar", "mensaje system", "generar", "comprobar citas"):
        assert step in shown.err


def test_basic_needs_folder(run, fake, project, capsys):
    assert run(fake().llm(), "ask", "¿red?", "--pipeline", "langchain-basic") == 1
    assert "--folder" in capsys.readouterr().err
    assert run(fake("Usa UDP [1]").llm(), "ask", "¿red?", "--pipeline", "langchain-basic", "--folder", project) == 0
    assert "b.ps1:1-2" in capsys.readouterr().out


def test_missing_langchain_is_explained(run, fake, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "ragforge.langchain_rag", None)  # como si no estuviera instalado
    monkeypatch.delattr("ragforge.langchain_rag")
    assert run(fake().llm(), "ask", "¿red?", "--pipeline", "langchain") == 1
    assert 'pip install -e "core[langchain]"' in capsys.readouterr().err


def test_each_pipeline_keeps_its_own_results(run, fake, tmp_path, capsys):
    questions = tmp_path / "q.json"
    questions.write_text(json.dumps([{"question": "¿red?", "kind": "answerable", "expect": [["UDP"]],
                                      "evidence": ["UDP"], "split": "dev"}]), encoding="utf-8")
    for pipeline in ("native", "langchain", "native", "langchain"):
        # La primera petición de cada evaluación descarga el modelo.
        assert run(fake("", "UDP [1]").llm(), "answers", questions, "--pipeline", pipeline) == 0
    out = capsys.readouterr().out
    assert out.count("0 respuestas ya hechas, 1 pendientes") == 2 and out.count("1 respuestas ya hechas, 0 pendientes") == 2
    assert out.count("Correctas: 1 de 1") == 4
    settings = [json.loads(f.read_text(encoding="utf-8").splitlines()[0])["settings"]
                for f in (tmp_path / "respuestas").glob("*.jsonl")]
    assert sorted("pipeline" in s for s in settings) == [False, True]
