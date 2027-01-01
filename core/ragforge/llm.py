"""Paso 5: el modelo que redacta. Se cambia con la variable RAG_LLM, sin tocar el resto.

RAG_LLM=ollama     (por defecto) gratis y en tu PC
RAG_LLM=anthropic  API de pago; los fragmentos encontrados salen de tu PC hacia la API
RAG_MODEL=...      para usar otro modelo del mismo proveedor
"""
import http.client
import json
import os
import socket
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

import httpx


class LLMError(RuntimeError):
    """Fallo del modelo con un mensaje que el usuario puede entender."""


@dataclass(frozen=True)
class Usage:
    read_tokens: int
    read_seconds: float
    write_tokens: int
    write_seconds: float


@dataclass(frozen=True)
class Reply:
    text: str
    usage: Usage | None = None  # None: el proveedor no separa los tiempos


class Cancelled(Exception):
    """El usuario ha detenido la respuesta."""


class Cancel:
    """Detiene desde otro hilo una respuesta en marcha: corta la conexión y Ollama deja de generar."""

    def __init__(self) -> None:
        self._lock, self._stopped, self._socket = threading.Lock(), False, None

    def cancel(self) -> None:
        with self._lock:
            self._stopped = True
            if self._socket:
                try:
                    self._socket.shutdown(socket.SHUT_RDWR)  # despierta al hilo que espera datos
                except OSError:
                    pass  # ya estaba cerrada

    def attach(self, connection: socket.socket | None) -> None:
        with self._lock:
            self._socket = connection
        self.check()

    def check(self) -> None:
        if self._stopped:
            raise Cancelled


class LLM(Protocol):
    def generate(self, system: str, prompt: str) -> Reply: ...

    def stream(self, system: str, prompt: str, cancel: Cancel) -> Iterator[str | Reply]:
        """Trozos de texto y, al final, un Reply con el texto completo."""

    def check(self) -> None:
        """LLMError si no está listo, con lo que hay que hacer."""


class OllamaLLM:
    def __init__(self, model: str = "ministral-3:3b", client: httpx.Client | None = None) -> None:
        self.model = model
        # En CPU, leer los fragmentos y responder puede tardar minutos.
        self.client = client or httpx.Client(base_url="http://localhost:11434", timeout=600)

    def generate(self, system: str, prompt: str) -> Reply:
        data = self._post("/api/chat", self._chat(system, prompt, stream=False))
        return Reply(data["message"]["content"], self._usage(data))

    def _chat(self, system: str, prompt: str, stream: bool) -> dict:
        return {
            "model": self.model,
            "stream": stream,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            # num_ctx: si el prompt no cabe, Ollama lo recorta SIN avisar y se pierden fragmentos.
            "options": {"temperature": 0, "num_ctx": 8192},
        }

    @staticmethod
    def _usage(data: dict) -> Usage:
        return Usage(data.get("prompt_eval_count", 0), data.get("prompt_eval_duration", 0) / 1e9,
                      data.get("eval_count", 0), data.get("eval_duration", 0) / 1e9)  # vienen en nanosegundos

    def stream(self, system: str, prompt: str, cancel: Cancel) -> Iterator[str | Reply]:
        # http.client en vez de httpx: da acceso a la conexión antes del primer trozo, que es cuando más se tarda
        # (el modelo está leyendo los fragmentos) y cuando más falta hace poder cortar.
        url = self.client.base_url
        host = "127.0.0.1" if url.host == "localhost" else url.host  # Windows pierde tiempo probando IPv6
        connection = http.client.HTTPConnection(host, url.port or 80, timeout=600)
        text = ""
        try:
            connection.connect()
            cancel.attach(connection.sock)
            connection.request("POST", "/api/chat", json.dumps(self._chat(system, prompt, stream=True)),
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                self._fail(response.status, response.read().decode(errors="replace"))
            for line in response:  # un JSON por línea
                data = json.loads(line)
                if "error" in data:
                    raise LLMError(f"Ollama falló mientras respondía: {data['error'][:300]}")
                if piece := data["message"]["content"]:
                    text += piece
                    yield piece
                if data.get("done"):
                    yield Reply(text, self._usage(data))
                    return
            cancel.check()
            raise LLMError("Ollama cortó la respuesta a mitad. Repite la pregunta.")
        except TimeoutError as e:
            raise LLMError("Ollama tardó demasiado. Prueba un modelo más pequeño con RAG_MODEL.") from e
        except (OSError, http.client.HTTPException, json.JSONDecodeError) as e:
            cancel.check()  # si lo cortó el usuario, no es un fallo
            if text:
                raise LLMError("Ollama cortó la respuesta a mitad. Repite la pregunta.") from e
            raise LLMError("No puedo conectar con Ollama. ¿Está instalado y abierto? https://ollama.com") from e
        finally:
            connection.close()

    def check(self) -> None:
        self._post("/api/show", {"model": self.model})

    def unload(self) -> None:
        """Quita el modelo de la RAM. Al evaluar evita que una pregunta aproveche lo leído en otra."""
        self._post("/api/generate", {"model": self.model, "keep_alive": 0})

    def _post(self, path: str, body: dict) -> dict:
        try:
            response = self.client.post(path, json=body)
        except httpx.TimeoutException as e:
            raise LLMError("Ollama tardó demasiado. Prueba un modelo más pequeño con RAG_MODEL.") from e
        except httpx.TransportError as e:
            raise LLMError("No puedo conectar con Ollama. ¿Está instalado y abierto? https://ollama.com") from e
        if response.is_error:
            self._fail(response.status_code, response.text)
        return response.json()

    def _fail(self, status: int, text: str) -> None:
        if status == 404:
            raise LLMError(f"Falta el modelo. Descárgalo con: ollama pull {self.model}")
        raise LLMError(f"Ollama respondió {status}: {text[:300]}")


class AnthropicLLM:
    def __init__(self, model: str = "claude-opus-5-6") -> None:
        try:
            import anthropic
        except ImportError as e:
            raise LLMError('Falta el SDK. Instálalo con: pip install -e "core[anthropic]"') from e
        self._sdk = anthropic
        self.model = model

    def generate(self, system: str, prompt: str) -> Reply:
        sdk = self._sdk
        try:
            # Sin argumentos: toma las credenciales del entorno. Nunca escribas la clave en el código.
            response = sdk.Anthropic().beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": "medium"},
                # Si un filtro de seguridad rechaza la petición, la API reintenta con otro modelo.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except sdk.AuthenticationError as e:
            raise LLMError("Credenciales de Anthropic no válidas: revisa ANTHROPIC_API_KEY.") from e
        except sdk.RateLimitError as e:
            raise LLMError("Límite de uso de la API alcanzado. Espera un poco.") from e
        except sdk.APIStatusError as e:
            raise LLMError(f"La API respondió {e.status_code}: {e.message}") from e
        except sdk.APIConnectionError as e:
            raise LLMError("No puedo conectar con la API de Anthropic.") from e
        except (sdk.AnthropicError, TypeError) as e:  # el SDK avisa así de que no hay credenciales
            raise LLMError(f"No se pudo llamar a Anthropic. ¿Falta ANTHROPIC_API_KEY? ({e})") from e
        if response.stop_reason == "refusal":
            raise LLMError("El modelo rechazó responder a esta pregunta.")
        return Reply("".join(block.text for block in response.content if block.type == "text"))

    def stream(self, system: str, prompt: str, cancel: Cancel) -> Iterator[str | Reply]:
        """De una vez, sin trozos: la API responde en pocos segundos y así no hay textos a medias que descartar."""
        reply = self.generate(system, prompt)
        cancel.check()
        yield reply.text
        yield reply

    def check(self) -> None:
        pass  # comprobar las credenciales costaría una llamada: se avisa al preguntar


def make_llm() -> LLM:
    providers = {"ollama": OllamaLLM, "anthropic": AnthropicLLM}
    name = os.environ.get("RAG_LLM", "ollama").lower()
    if name not in providers:
        raise LLMError(f"RAG_LLM={name} no existe. Opciones: {', '.join(providers)}")
    model = os.environ.get("RAG_MODEL")
    return providers[name](model) if model else providers[name]()
