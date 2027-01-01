"""El servicio para el chat, con un Ollama simulado que escribe por trozos."""
import http.client
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from test_ragforge import CHUNKS, FakeEmbedder

from ragforge import launcher
from ragforge.index import Hit, VectorIndex
from ragforge.llm import Cancel, Cancelled, LLMError, OllamaLLM, Reply
from ragforge.power import full_speed
from ragforge.rag import Answer, ask, ask_stream
from ragforge.server import MAX_QUESTION, Engine, Server

HITS = [Hit(c, 0.5) for c in CHUNKS]


class SlowOllama:
    """Cada respuesta es una lista de trozos. `gate` retiene la respuesta hasta que el test lo diga."""

    def __init__(self, *replies):
        self.replies, self.requests, self.status = list(replies), [], 200
        self.gate, self.gone = threading.Event(), threading.Event()
        self.gate.set()
        self.cut = False  # cerrar sin terminar
        fake = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append(body)
                if fake.status != 200:
                    self.send_response(fake.status)
                    self.end_headers()
                    return
                if self.path == "/api/show":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"{}")
                    return
                while not fake.gate.wait(0.02):  # «leyendo los fragmentos»: ¿sigue ahí el cliente?
                    self.connection.settimeout(0.01)
                    try:
                        if not self.connection.recv(1):
                            fake.gone.set()
                            return
                    except TimeoutError:
                        pass
                    except OSError:
                        fake.gone.set()
                        return
                pieces = fake.replies.pop(0)
                end = {"done": True, "prompt_eval_count": 10, "prompt_eval_duration": 2_000_000_000,
                       "eval_count": 5, "eval_duration": 1_000_000_000}
                self.send_response(200)
                self.end_headers()
                if not body["stream"]:
                    self.wfile.write(json.dumps({"message": {"content": "".join(pieces)}} | end).encode())
                    return
                for piece in pieces:
                    line = piece if isinstance(piece, dict) else {"message": {"content": piece}, "done": False}
                    self.wfile.write(json.dumps(line).encode() + b"\n")
                    self.wfile.flush()
                if not fake.cut:
                    self.wfile.write(json.dumps({"message": {"content": ""}} | end).encode() + b"\n")

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def llm(self):
        return OllamaLLM("m", httpx.Client(base_url=f"http://127.0.0.1:{self.server.server_port}"))


@pytest.fixture
def ollama():
    made = []

    def make(*replies):
        made.append(SlowOllama(*replies))
        return made[-1]
    yield make
    for fake in made:
        fake.gate.set()
        fake.server.shutdown()
        fake.server.server_close()


@pytest.fixture
def service(tmp_path):
    made = []

    def make(fake, **options):
        VectorIndex.build(CHUNKS, FakeEmbedder()).save(tmp_path)
        options.setdefault("open_store", VectorIndex.load)
        made.append(Server(Engine(tmp_path, fake.llm(), FakeEmbedder(), **options), port=0))
        threading.Thread(target=made[-1].serve_forever, args=(0.05,), daemon=True).start()
        return made[-1]
    yield make
    for server in made:
        server.shutdown()
        server.server_close()


def connect(server, body=None, headers=None, method="POST", path="/answer"):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    if body is not None and not isinstance(body, bytes):
        body = json.dumps(body).encode()
    connection.request(method, path, body, {"Content-Type": "application/json"} | (headers or {}))
    return connection


def post(server, body, headers=None, **options):
    response = connect(server, body, headers, **options).getresponse()
    return response.status, response.read().decode()


def events(text):
    found = []
    for block in text.strip().split("\n\n"):
        name, data = block.split("\n")
        found.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return found


# --- el modelo por trozos ---

def test_stream_gives_the_same_text_as_the_normal_call(ollama):
    fake = ollama(["Usa ", "UDP", " [2]"], ["Usa ", "UDP", " [2]"])
    normal = ask("¿red?", HITS, fake.llm())
    *pieces, final = ask_stream("¿red?", HITS, fake.llm())
    assert pieces == ["Usa ", "UDP", " [2]"] and final == normal
    first, second = fake.requests
    assert first | {"stream": True} == second  # mismo prompt y mismas opciones


def test_empty_answer_restarts_once(ollama):
    fake = ollama(["[1]", "[2]"], ["Usa UDP [2]"])
    *pieces, final = ask_stream("¿red?", HITS, fake.llm())
    assert pieces == ["[1]", "[2]", None, "Usa UDP [2]"]
    assert isinstance(final, Answer) and (final.text, final.first) == ("Usa UDP [2]", "[1][2]")
    assert final.usage.read_seconds == 4


@pytest.mark.parametrize("prepare, message", [
    (lambda f: setattr(f, "status", 404), "ollama pull m"),
    (lambda f: setattr(f, "status", 500), "500"),
    (lambda f: setattr(f, "cut", True), "a mitad"),
    (lambda f: f.replies.insert(0, ["Usa", {"error": "sin memoria"}]), "sin memoria"),
])
def test_stream_failures_are_explained(ollama, prepare, message):
    fake = ollama(["Usa"])
    prepare(fake)
    with pytest.raises(LLMError, match=message):
        list(fake.llm().stream("s", "p", Cancel()))


def test_stream_without_ollama():
    with pytest.raises(LLMError, match="No puedo conectar"):
        list(OllamaLLM("m", httpx.Client(base_url="http://127.0.0.1:9")).stream("s", "p", Cancel()))


def test_cancel_before_the_first_word_reaches_ollama(ollama):
    fake, cancel = ollama(["tarde"]), Cancel()
    fake.gate.clear()

    def cancel_when_it_is_reading():
        while not fake.requests:
            time.sleep(0.01)
        cancel.cancel()
    threading.Thread(target=cancel_when_it_is_reading, daemon=True).start()
    with pytest.raises(Cancelled):
        list(fake.llm().stream("s", "p", cancel))
    assert fake.gone.wait(5)  # Ollama ve el corte y deja de trabajar


# --- el servicio ---

def test_sources_then_text_then_checked_citations(ollama, service):
    status, text = post(service(ollama(["Usa ", "UDP [1]", "[9]"])), {"question": "¿red?"})
    got = events(text)
    assert status == 200 and [name for name, _ in got] == ["sources", "token", "token", "token", "done"]
    source = got[0][1]["sources"][0]
    assert source["n"] == 1 and {"path", "start", "end", "text"} <= source.keys()
    done = got[-1][1]
    assert (done["text"], done["cited"], done["invalid"], done["empty"]) == ("Usa UDP [1][9]", [1], [9], False)


def test_previous_turn_reaches_the_model_only_if_sent(ollama, service):
    fake = ollama(["a [1]"], ["b [1]"])
    server = service(fake)
    post(server, {"question": "¿y eso?"})
    post(server, {"question": "¿y eso?", "previous": {"question": "¿red?", "answer": "UDP [2]."}})
    alone, follow = (r["messages"][1]["content"] for r in fake.requests)
    assert "Turno anterior" not in alone and "Usuario: ¿red?\nAsistente: UDP.\n" in follow


@pytest.mark.parametrize("body, status", [
    (b"{", 400), (b"\xff", 400), ([], 400), ({}, 400), ({"question": "  "}, 400), ({"question": 5}, 400),
    ({"question": "a" * (MAX_QUESTION + 1)}, 400), ({"question": "a", "previous": {"question": "b"}}, 400),
    (b"x" * 200_001, 413),
])
def test_bad_requests_never_reach_the_model(ollama, service, body, status):
    fake = ollama()
    got, text = post(service(fake), body)
    assert got == status and json.loads(text)["message"] and fake.requests == []


@pytest.mark.parametrize("headers, status", [
    ({"Origin": "https://mala.example"}, 403), ({"Host": "mala.example"}, 403), ({"Content-Type": "text/plain"}, 415),
])
def test_other_web_pages_are_rejected(ollama, service, headers, status):
    fake = ollama()
    assert post(service(fake), {"question": "¿red?"}, headers)[0] == status and fake.requests == []


def test_only_one_answer_at_a_time(ollama, service):
    fake = ollama(["uno [1]"])
    fake.gate.clear()
    server = service(fake)
    first = connect(server, {"question": "¿red?"})
    response = first.getresponse()
    status, text = post(server, {"question": "¿otra?"})
    assert status == 429 and "Espera" in text
    fake.gate.set()
    assert events(response.read().decode())[-1][0] == "done"  # la primera termina con normalidad


def test_disconnecting_stops_the_model_and_frees_the_service(ollama, service):
    fake = ollama(["nunca"])
    fake.gate.clear()
    server = service(fake)
    connection = connect(server, {"question": "¿red?"})
    response = connection.getresponse()
    assert response.readline() == b"event: sources\n"
    response.close()
    connection.close()
    assert fake.gone.wait(5)
    limit = time.monotonic() + 5
    while server.engine.busy.locked() and time.monotonic() < limit:
        time.sleep(0.02)
    assert not server.engine.busy.locked()


def test_errors_do_not_reveal_internal_details(ollama, service, capsys):
    def broken(_):
        raise RuntimeError(r"C:\Users\alguien\secreto")
    server = service(ollama(), open_store=broken)
    (name, data), = events(post(server, {"question": "¿red?"})[1])
    assert name == "error" and "secreto" not in data["message"] and "secreto" in capsys.readouterr().err

    def no_database(_):
        raise ConnectionError("No puedo conectar con PostgreSQL. Arráncalo con: docker compose up\n(user=ragforge)")
    server.engine.open_store = no_database
    (name, data), = events(post(server, {"question": "¿red?"})[1])
    assert "docker compose up" in data["message"] and "user=" not in data["message"]


def test_failure_halfway_ends_with_an_error(ollama, service):
    fake = ollama(["Usa"])
    fake.cut = True
    got = events(post(service(fake), {"question": "¿red?"})[1])
    assert [name for name, _ in got] == ["sources", "token", "error"]


def test_health_says_what_is_missing(ollama, service):
    fake = ollama()
    server = service(fake)
    assert json.loads(post(server, None, method="GET", path="/health")[1])["ready"]
    fake.status = 404

    def empty(_):
        raise ValueError("La base está vacía. Ejecuta: python -m ragforge index <carpeta>")
    server.engine.open_store = empty
    health = json.loads(post(server, None, method="GET", path="/health")[1])
    assert not health["ready"]
    assert ["ragforge index" in health["checks"][0]["help"], "ollama pull" in health["checks"][1]["help"]] == [True, True]


def test_server_listens_only_on_this_computer(ollama, service):
    server = service(ollama())
    assert server.server_address[0] == "127.0.0.1"
    with pytest.raises(OSError):  # el puerto no se comparte
        Server(server.engine, server.server_port)


def test_reply_is_the_last_item(ollama):
    assert isinstance(list(ollama(["a", "b"]).llm().stream("s", "p", Cancel()))[-1], Reply)


def test_windows_accepts_leaving_the_efficiency_mode():
    assert full_speed() == (sys.platform == "win32")


def test_chat_explains_what_to_install(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="npm run build"):
        launcher.prepare(tmp_path)
    page = tmp_path / "api/RagForge.Api/wwwroot/index.html"
    page.parent.mkdir(parents=True)
    page.touch()
    monkeypatch.setattr(launcher.shutil, "which", lambda name: None)
    with pytest.raises(ValueError, match="SDK de .NET 10"):
        launcher.prepare(tmp_path)


def test_api_that_dies_is_reported(tmp_path, monkeypatch):
    (tmp_path / "api/RagForge.Api").mkdir(parents=True)
    original = launcher.subprocess.Popen
    monkeypatch.setattr(launcher.subprocess, "Popen", lambda _, **k: original([sys.executable, "-c", ""], **k))
    monkeypatch.setattr(launcher, "URL", "http://127.0.0.1:9")
    with pytest.raises(ValueError, match="La API no arrancó"):
        launcher.start_api(tmp_path, tmp_path / "x.dll", 1)
