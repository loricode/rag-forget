"""Paso 5: el modelo que redacta. Se cambia con la variable RAG_LLM, sin tocar el resto.

RAG_LLM=ollama     (por defecto) gratis y en tu PC
RAG_LLM=anthropic  API de pago; los fragmentos encontrados salen de tu PC hacia la API
RAG_MODEL=...      para usar otro modelo del mismo proveedor
"""
import os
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


class LLM(Protocol):
    def generate(self, system: str, prompt: str) -> Reply: ...


class OllamaLLM:
    def __init__(self, model: str = "ministral-3:3b", client: httpx.Client | None = None) -> None:
        self.model = model
        # En CPU, leer los fragmentos y responder puede tardar minutos.
        self.client = client or httpx.Client(base_url="http://localhost:11434", timeout=600)

    def generate(self, system: str, prompt: str) -> Reply:
        data = self._post("/api/chat", {
            "model": self.model,
            "stream": False,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            # num_ctx: si el prompt no cabe, Ollama lo recorta SIN avisar y se pierden fragmentos.
            "options": {"temperature": 0, "num_ctx": 8192},
        })
        usage = Usage(data.get("prompt_eval_count", 0), data.get("prompt_eval_duration", 0) / 1e9,
                      data.get("eval_count", 0), data.get("eval_duration", 0) / 1e9)  # vienen en nanosegundos
        return Reply(data["message"]["content"], usage)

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
        if response.status_code == 404:
            raise LLMError(f"Falta el modelo. Descárgalo con: ollama pull {self.model}")
        if response.is_error:
            raise LLMError(f"Ollama respondió {response.status_code}: {response.text[:300]}")
        return response.json()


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


def make_llm() -> LLM:
    providers = {"ollama": OllamaLLM, "anthropic": AnthropicLLM}
    name = os.environ.get("RAG_LLM", "ollama").lower()
    if name not in providers:
        raise LLMError(f"RAG_LLM={name} no existe. Opciones: {', '.join(providers)}")
    model = os.environ.get("RAG_MODEL")
    return providers[name](model) if model else providers[name]()
