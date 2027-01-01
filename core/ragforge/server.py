"""El RAG por HTTP, para la API en C#. Mantiene los modelos cargados y no guarda nada.

    GET  /health   qué falta para poder responder
    POST /answer   {"question": "...", "previous": {"question": "...", "answer": "..."} | null}

/answer contesta con eventos (SSE): sources -> token, token... -> done. También restart (la respuesta estaba vacía:
hay que borrar lo escrito) y error. Un evento es texto: «event: nombre», «data: json» y una línea en blanco.
"""
import json
import select
import socket
import sys
import threading
import time
import traceback
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .llm import Cancel, Cancelled, LLMError
from .rag import BUDGET, Answer, Turn, ask_stream, fit_budget, is_empty_answer, remember
from .search import open_store, retrieve, retrieve_follow_up

MAX_QUESTION = 2000   # caracteres
MAX_BODY = 200_000    # bytes: cabe de sobra una respuesta anterior larga
Event = tuple[str, dict]


class Engine:
    """Busca y responde. Los modelos se cargan una vez; la base se abre en cada pregunta, por si se reinicia."""

    def __init__(self, data: Path, llm, embedder, reranker=None, pool: int = 48, k: int = 20, budget: int = BUDGET,
                 open_store: Callable = open_store) -> None:
        self.data, self.llm, self.embedder, self.reranker = data, llm, embedder, reranker
        self.pool, self.k, self.budget, self.open_store = pool, k, budget, open_store
        self.busy = threading.Lock()  # dos respuestas a la vez irían a la mitad de velocidad

    def search(self, question: str, before: str) -> list:
        store = self.open_store(self.data)
        try:
            def find(text: str) -> list:
                return retrieve(store, text, self.embedder, self.k, store.modes[-1], self.reranker, self.pool)

            return fit_budget(retrieve_follow_up(find, question, before), self.budget)
        finally:
            _close(store)

    def answer(self, question: str, previous: Turn | None, cancel: Cancel) -> Iterator[Event]:
        begin = time.perf_counter()
        try:
            hits = self.search(question, previous.question if previous else "")
            searched = time.perf_counter() - begin
            cancel.check()
            yield "sources", {"sources": [
                {"n": n, "path": h.chunk.path, "start": h.chunk.start, "end": h.chunk.end, "text": h.chunk.text}
                for n, h in enumerate(hits, start=1)]}
            for item in ask_stream(question, hits, self.llm, remember([previous] if previous else []), cancel):
                if isinstance(item, Answer):
                    yield "done", {"text": item.text, "cited": item.cited, "invalid": item.invalid,
                                   "empty": is_empty_answer(item.text), "search_seconds": round(searched, 1),
                                   "seconds": round(time.perf_counter() - begin, 1)}
                else:
                    yield ("restart", {}) if item is None else ("token", {"text": item})
        except Cancelled:
            return  # ya no hay nadie escuchando
        except Exception as e:
            yield "error", {"message": explain(e)}

    def health(self) -> dict:
        """Cada comprobación dice qué hacer si falla."""
        def index() -> None:
            store = self.open_store(self.data)
            try:
                store.search("prueba", self.embedder, 1, "vector")
            finally:
                _close(store)

        checks = []
        for name, check in (("index", index), ("model", self.llm.check)):
            try:
                check()
                checks.append({"name": name, "ok": True, "help": ""})
            except Exception as e:
                checks.append({"name": name, "ok": False, "help": explain(e)})
        return {"ready": all(c["ok"] for c in checks), "busy": self.busy.locked(), "checks": checks}


def _close(store) -> None:
    if db := getattr(store, "db", None):
        db.close()


def explain(error: Exception) -> str:
    """Un mensaje para el usuario. Los detalles (rutas, conexión) se quedan en la consola del servidor."""
    if isinstance(error, (LLMError, ConnectionError, FileNotFoundError, ValueError)) and not isinstance(error, UnicodeError):
        first = str(error).splitlines()[0] if str(error) else ""
        if first and not getattr(error, "errno", None):  # con errno es del sistema y suele llevar rutas
            return first
    traceback.print_exception(error, file=sys.stderr)
    return "Error interno del servicio. Mira la consola donde se ejecuta."


def parse_request(body: bytes) -> tuple[str, Turn | None]:
    try:
        data = json.loads(body)
    except ValueError as e:  # incluye el texto que no es UTF-8
        raise ValueError("El cuerpo no es JSON válido") from e
    question = data.get("question") if isinstance(data, dict) else None
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Escribe una pregunta")
    if len(question) > MAX_QUESTION:
        raise ValueError(f"La pregunta no puede pasar de {MAX_QUESTION} caracteres")
    previous = data.get("previous")
    if previous is None:
        return question.strip(), None
    if not isinstance(previous, dict) or not all(isinstance(previous.get(k), str) for k in ("question", "answer")):
        raise ValueError("El turno anterior necesita «question» y «answer»")
    return question.strip(), Turn(previous["question"], previous["answer"])


class Handler(BaseHTTPRequestHandler):
    server: "Server"
    timeout = 30  # segundos para recibir la petición

    def do_GET(self) -> None:
        if not self.allowed():
            return
        if self.path != "/health":
            self.reply(404, {"message": "No existe"})
            return
        self.reply(200, self.server.engine.health())

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = -1
        # Se lee antes de cualquier rechazo: si queda algo sin leer, Windows puede cortar la conexión y el mensaje no
        # llega. Con un tope, para no leer sin fin.
        body = self.rfile.read(max(0, min(length, 10 * MAX_BODY)))
        if not self.allowed():
            return
        if self.path != "/answer":
            self.reply(404, {"message": "No existe"})
            return
        if self.headers.get_content_type() != "application/json":
            self.reply(415, {"message": "Se espera application/json"})
            return
        if not 0 <= length <= MAX_BODY:
            self.reply(413, {"message": "Petición demasiado grande o sin tamaño"})
            return
        try:
            question, previous = parse_request(body)
        except ValueError as e:
            self.reply(400, {"message": str(e)})
            return
        engine = self.server.engine
        if not engine.busy.acquire(blocking=False):
            self.reply(429, {"message": "Ya se está escribiendo otra respuesta. Espera a que termine o detenla."})
            return
        try:
            self.stream(engine.answer(question, previous, cancel := Cancel()), cancel)
        finally:
            engine.busy.release()

    def stream(self, events: Iterator[Event], cancel: Cancel) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        finished = threading.Event()
        watcher = threading.Thread(target=self.watch, args=(cancel, finished), daemon=True)
        watcher.start()
        try:
            for name, data in events:
                self.wfile.write(f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
        except OSError:
            cancel.cancel()  # el cliente se fue mientras se escribía
        finally:
            events.close()
            finished.set()
            watcher.join()

    def watch(self, cancel: Cancel, finished: threading.Event) -> None:
        """Mientras el modelo lee los fragmentos no se escribe nada: hay que mirar si el cliente sigue ahí."""
        while not finished.wait(0.2):
            try:
                readable, _, _ = select.select([self.connection], [], [], 0)
                gone = bool(readable) and not self.connection.recv(1, socket.MSG_PEEK)
            except (OSError, ValueError):
                gone = True
            if gone:
                cancel.cancel()
                return

    def allowed(self) -> bool:
        """Solo la API. Un navegador siempre envía Origin en un POST ajeno, y un dominio engañoso cambia el Host."""
        port = self.server.server_port
        if self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}") and "Origin" not in self.headers:
            return True
        self.reply(403, {"message": "Acceso no permitido"})
        return False

    def reply(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass  # las preguntas son privadas y no aportan nada en la consola


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, con True dos servidores podrían compartir el puerto sin avisar.
    allow_reuse_address = False

    def __init__(self, engine: Engine, port: int = 8000) -> None:
        super().__init__(("127.0.0.1", port), Handler)  # nunca 0.0.0.0: solo este equipo
        self.engine = engine
