"""El mismo RAG con LangChain, para comparar (opcional: pip install -e "core[langchain]").

Equivalencias:
    Chunk             -> Document (texto + metadatos)
    E5Embedder        -> Embeddings
    retrieve()        -> BaseRetriever
    build_prompt()    -> ChatPromptTemplate
    OllamaLLM         -> ChatOllama
    ask()             -> una cadena: pasos unidos con |
    chunker.py        -> RecursiveCharacterTextSplitter
    VectorIndex       -> InMemoryVectorStore
"""
import hashlib
import os
import sys
import time
from collections.abc import Callable
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

# LangChain instala LangSmith, que sube preguntas, fragmentos y respuestas a la nube si estas variables
# están activadas. Se apaga ANTES de importar LangChain, y también con su interruptor global.
for _name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
    os.environ[_name] = "false"

import httpx
import langsmith
import ollama
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import Runnable, RunnableLambda, RunnableParallel, RunnablePassthrough
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_ollama import ChatOllama
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from .chunker import Chunk, chunk_chars
from .embedder import Embedder
from .index import Hit
from .llm import LLMError, OllamaLLM, Usage
from .loader import Document as SourceFile
from .loader import load_documents
from .rag import RETRY, SYSTEM, Answer, add_usage, check_citations, is_empty_answer

langsmith.configure(enabled=False)

VERSION = f"core {version('langchain-core')}, ollama {version('langchain-ollama')}"


# --- buscar con lo propio: un Retriever recibe la pregunta y devuelve Documents ---

def to_document(hit: Hit) -> Document:
    c = hit.chunk
    return Document(c.text, metadata={"path": c.path, "start": c.start, "end": c.end,
                                      "heading": c.heading, "score": hit.score})


def to_hit(doc: Document) -> Hit:
    m = doc.metadata
    return Hit(Chunk(m["path"], m["start"], m["end"], m["heading"], doc.page_content), m["score"])


class RagForgeRetriever(BaseRetriever):
    """Cualquier búsqueda propia, vista desde LangChain."""
    find: Callable[[str], list[Hit]]

    def _get_relevant_documents(self, query: str, *, run_manager=None) -> list[Document]:
        return [to_document(hit) for hit in self.find(query)]


def search(question: str, find: Callable[[str], list[Hit]]) -> list[Hit]:
    """La misma búsqueda pasando por LangChain: si se perdiera algo al convertir, se vería al medir."""
    return [to_hit(doc) for doc in RagForgeRetriever(find=find).invoke(question)]


# --- responder: la cadena ---

# {fragments} y {question} son huecos. El código C++ está lleno de llaves, así que nunca se escribe dentro
# de la plantilla: entra como valor, y los valores no se interpretan.
PROMPT = ChatPromptTemplate.from_messages([
    SystemMessage(SYSTEM),
    ("human", "<fragmentos>\n{fragments}\n</fragmentos>\n\nPregunta: {question}{retry}"),
])


def format_fragments(docs: list[Document]) -> str:
    return "\n\n".join(f"[{n}] {to_hit(d).chunk.source}\n{d.page_content}" for n, d in enumerate(docs, start=1))


def _usage(message: AIMessage) -> Usage:
    m = message.response_metadata
    return Usage(m.get("prompt_eval_count") or 0, (m.get("prompt_eval_duration") or 0) / 1e9,
                 m.get("eval_count") or 0, (m.get("eval_duration") or 0) / 1e9)


@lru_cache
def _chat_model(name: str, url: str) -> ChatOllama:
    # Crearlo cuesta medio segundo: se reutiliza entre preguntas.
    return ChatOllama(model=name, base_url=url, temperature=0, num_ctx=8192, client_kwargs={"timeout": 600})


def answer_chain(llm: OllamaLLM) -> Runnable:
    """Recibe {"question", "docs"} y devuelve un Answer, como ask()."""
    if not isinstance(llm, OllamaLLM):
        raise LLMError("La versión con LangChain solo está preparada para Ollama: quita RAG_LLM")
    # Cada | entrega la salida de un paso al siguiente.
    generate = (PROMPT | _chat_model(llm.model, str(llm.client.base_url))).with_config(run_name="generar")

    def retry_if_empty(state: dict) -> dict:
        reply = state["reply"]
        if not is_empty_answer(reply.text):
            return {**state, "usage": _usage(reply), "first": None}
        again = generate.invoke({**state, "retry": RETRY})
        return {**state, "reply": again, "first": reply.text.strip(), "usage": add_usage(_usage(reply), _usage(again))}

    def to_answer(state: dict) -> Answer:
        text, hits = state["reply"].text.strip(), [to_hit(d) for d in state["docs"]]
        return Answer(text, hits, *check_citations(text, len(hits)), state["usage"], state["first"])

    return (RunnablePassthrough.assign(fragments=lambda s: format_fragments(s["docs"]), retry=lambda s: "")
            | RunnablePassthrough.assign(reply=generate)
            | RunnableLambda(retry_if_empty).with_config(run_name="reintentar si está vacía")
            | RunnableLambda(to_answer).with_config(run_name="comprobar citas"))


def _invoke(chain: Runnable, value, llm: OllamaLLM, debug: bool = False):
    """Ejecuta la cadena y traduce los errores: los de LangChain no dicen al usuario qué hacer."""
    try:
        return chain.invoke(value, config={"callbacks": [StepLogger()] if debug else []})
    except ollama.ResponseError as e:
        if e.status_code == 404:
            raise LLMError(f"Falta el modelo. Descárgalo con: ollama pull {llm.model}") from e
        raise LLMError(f"Ollama respondió {e.status_code}: {e.error[:300]}") from e
    except httpx.TimeoutException as e:
        raise LLMError("Ollama tardó demasiado. Prueba un modelo más pequeño con RAG_MODEL.") from e
    except (ConnectionError, httpx.TransportError) as e:
        raise LLMError("No puedo conectar con Ollama. ¿Está instalado y abierto? https://ollama.com") from e


def ask(question: str, hits: list[Hit], llm: OllamaLLM) -> Answer:
    """Misma firma que rag.ask, para evaluar las dos versiones igual."""
    return _invoke(answer_chain(llm), {"question": question, "docs": [to_document(h) for h in hits]}, llm)


def run_rag(question: str, find: Callable[[str], list[Hit]], llm: OllamaLLM, debug: bool = False) -> Answer:
    """La cadena completa: la pregunta va a la vez al buscador y, sin cambios, al prompt."""
    retriever = RagForgeRetriever(find=find).with_config(run_name="buscar")
    chain = RunnableParallel(docs=retriever, question=RunnablePassthrough()) | answer_chain(llm)
    return _invoke(chain, question, llm, debug)


def debug(text: str) -> None:
    print(f"[debug] {text}", file=sys.stderr)


class StepLogger(BaseCallbackHandler):
    """--debug: LangChain avisa al empezar y al terminar cada paso. Se escribe en stderr y no sale del PC."""

    def __init__(self, steps=("buscar", "generar", "reintentar si está vacía", "comprobar citas"),
                 messages: bool = True) -> None:
        self.steps, self.messages, self.running = steps, messages, {}

    def _start(self, run_id, name) -> None:
        if name in self.steps:
            self.running[run_id] = (name, time.perf_counter())

    def _end(self, run_id, detail: str = "") -> None:
        if run_id in self.running:
            name, begin = self.running.pop(run_id)
            debug(f"{name}: {(time.perf_counter() - begin) * 1000:.0f} ms{detail}")

    def on_chain_start(self, serialized, inputs, *, run_id, name=None, **kwargs) -> None:
        self._start(run_id, name)

    def on_chain_end(self, outputs, *, run_id, **kwargs) -> None:
        self._end(run_id)

    def on_retriever_start(self, serialized, query, *, run_id, name=None, **kwargs) -> None:
        self._start(run_id, name)

    def on_retriever_end(self, documents, *, run_id, **kwargs) -> None:
        self._end(run_id, "".join(f"\n          [{n}] {to_hit(d).chunk.source}" for n, d in enumerate(documents, 1)))

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs) -> None:
        for message in messages[0] if self.messages else []:
            debug(f"mensaje {message.type}: {len(message.text)} caracteres")


# --- versión básica: también trocea y busca con LangChain ---

LANGUAGES = {".cpp": Language.CPP, ".h": Language.CPP, ".hpp": Language.CPP, ".c": Language.C,
             ".md": Language.MARKDOWN, ".py": Language.PYTHON, ".js": Language.JS, ".jsx": Language.JS,
             ".ts": Language.TS, ".tsx": Language.TS, ".cs": Language.CSHARP, ".java": Language.JAVA,
             ".html": Language.HTML}
OVERLAP = 80  # caracteres; el troceador propio repite 3 líneas


def split_file(file: SourceFile) -> list[Chunk]:
    """Corta por separadores (clases, funciones, párrafos...) y, si no caben, por otros más finos."""
    options = {"chunk_size": chunk_chars(), "chunk_overlap": min(OVERLAP, chunk_chars() // 5), "add_start_index": True}
    language = LANGUAGES.get(Path(file.path).suffix.lower())
    splitter = (RecursiveCharacterTextSplitter.from_language(language, **options) if language
                else RecursiveCharacterTextSplitter(**options))
    chunks = []
    for doc in splitter.create_documents([file.text]):
        # LangChain solo da la posición del primer carácter: las líneas hay que contarlas.
        begin = doc.metadata["start_index"]
        if begin < 0:
            raise ValueError(f"LangChain no sabe de qué líneas de {file.path} sale un fragmento")
        start = file.text.count("\n", 0, begin) + 1
        chunks.append(Chunk(file.path, start, start + doc.page_content.count("\n"), "", doc.page_content))
    return chunks


class E5Embeddings(Embeddings):
    def __init__(self, embedder: Embedder) -> None:
        self.embedder = embedder

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.embedder.passages([Chunk("", 0, 0, "", t) for t in texts]).tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.embedder.query(text).tolist()


class BasicStore:
    """Almacén en memoria de LangChain con la misma interfaz que VectorIndex. Se crea en cada ejecución."""
    modes = ("vector",)

    def __init__(self, folder: Path, embedder: Embedder) -> None:
        self.chunks = [c for file in load_documents(folder) for c in split_file(file)]
        if not self.chunks:
            raise ValueError("No hay nada que indexar: revisa la carpeta y las extensiones admitidas")
        self._model = embedder.name
        self._store = InMemoryVectorStore.from_documents([to_document(Hit(c, 0.0)) for c in self.chunks],
                                                         E5Embeddings(embedder))

    def search(self, question: str, embedder: Embedder, k: int = 6, mode: str = "vector") -> list[Hit]:
        found = self._store.similarity_search_with_score_by_vector(embedder.query(question).tolist(), k)
        return [Hit(to_hit(doc).chunk, float(score)) for doc, score in found]

    def has(self, path: str, contains: str) -> bool:
        return any(c.path == path and contains in c.text for c in self.chunks)

    def fingerprint(self) -> str:
        return hashlib.md5(repr((self._model, self.chunks)).encode()).hexdigest()
