"""Un agente con LangGraph: revisa su respuesta antes de darla (opcional: pip install -e "core[agent]").

    buscar -> responder -> ¿dice que no está? -- no --> terminar
                                  |
                                  sí -> segundo intento, con menos texto -> terminar

La variante `agent-tools` añade un paso si el segundo intento tampoco encuentra nada: el modelo pide UNA
herramienta (buscar otra cosa o leer un archivo del índice) y se responde otra vez con lo que devuelva.

Un grafo son tres cosas: un ESTADO (lo que se sabe hasta ahora), NODOS (funciones que lo completan) y
DECISIONES (funciones que eligen el siguiente nodo). Aquí las decisiones las toma el código y no el modelo:
en las pruebas, cuando el modelo podía elegir, a veces no buscaba y se inventaba la respuesta.
"""
import hashlib
import operator
import time
from collections.abc import Callable
from dataclasses import replace
from importlib.metadata import version
from typing import Annotated, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import BaseTool, tool
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from . import langchain_rag as lc  # también apaga LangSmith
from .answers import abstains
from .chunker import Chunk
from .index import Hit
from .llm import OllamaLLM, Usage
from .rag import BUDGET, Answer, add_usage, fit_budget

TOP = 2          # fragmentos del segundo intento: con menos texto, el modelo lee mejor
TIME_LIMIT = 60  # segundos; pasados, no se empieza otro intento

# No repite la pregunta: pide el dato más cercano al tema. Así el modelo saca a la luz lo que la corrige («el juego
# entero es C++») o lo que usa otra palabra («100 borojós = una vida»). Si no hay nada parecido, lo sigue diciendo.
CLOSEST = ("¿Qué dato de los fragmentos tiene más relación con «{question}»? "
           "Escribe solo ese dato, en una frase y con su número.")
PREFIX = "Lo más cercano en los documentos: "  # no es la respuesta exacta, y el usuario debe saberlo

# Identifica la configuración del agente en los resultados guardados.
VERSION = (f"langgraph {version('langgraph')}, {lc.VERSION}, "
           f"agente {hashlib.sha256(f'{TOP}|{TIME_LIMIT}|{CLOSEST}|{PREFIX}'.encode()).hexdigest()[:12]}")

TOOL_PROMPT = ("Ayudas a encontrar información en los archivos del usuario. Los fragmentos ya vistos no bastan. "
               "Pide UNA herramienta para conseguir otros; no respondas tú a la pregunta.")
TOOLS_VERSION = hashlib.sha256(TOOL_PROMPT.encode()).hexdigest()[:12]

search = lc.search


# --- herramientas: solo leen, y solo lo que hay en el índice ---

def make_tools(find: Callable[[str], list[Hit]], read: Callable[[str], list[Chunk]],
               budget: int = BUDGET) -> dict[str, BaseTool]:
    """El modelo ve el nombre, los parámetros y el texto de cada función; nunca la ejecuta él."""

    @tool
    def buscar(consulta: str) -> list[Hit]:
        """Busca en el proyecto con otras palabras, por ejemplo un sinónimo o un nombre del código."""
        return find(consulta) if consulta.strip() else []

    @tool
    def leer_archivo(ruta: str, linea: int = 1) -> list[Hit]:
        """Lee un archivo del proyecto a partir de una línea."""
        # `read` consulta el índice, no el disco: no puede salir del proyecto y las contraseñas ya están tapadas.
        chunks = read(ruta.strip().replace("\\", "/"))
        return fit_budget([Hit(c, 0.0) for c in chunks if c.end >= linea], budget)

    return {t.name: t for t in (buscar, leer_archivo)}


def use_tool(question: str, seen: list[Hit], llm: OllamaLLM,
             tools: dict[str, BaseTool]) -> tuple[list[Hit], Usage, str]:
    """El modelo elige; el código comprueba la petición y la ejecuta. Devuelve fragmentos, coste y qué pasó."""
    sources = "\n".join(h.chunk.source for h in seen)
    model = lc._chat_model(llm.model, str(llm.client.base_url)).bind_tools(list(tools.values()))
    reply = lc._invoke(model, [SystemMessage(TOOL_PROMPT),
                               HumanMessage(f"Fragmentos ya vistos:\n{sources}\n\nPregunta: {question}")], llm)
    usage = lc._usage(reply)
    if not reply.tool_calls:
        return [], usage, "el modelo no pide ninguna herramienta válida"
    call = reply.tool_calls[0]  # una como mucho, aunque pida más
    asked = f"{call['name']}({', '.join(f'{k}={v!r}' for k, v in call['args'].items())})"
    if call["name"] not in tools:
        return [], usage, f"pide {asked}, que no existe"
    try:
        found = tools[call["name"]].invoke(call["args"])
    except ValidationError:
        return [], usage, f"pide {asked}, con argumentos no válidos"
    if not found:
        return [], usage, f"pide {asked}: no está en el índice"
    if all(h.chunk in [s.chunk for s in seen] for h in found):
        return [], usage, f"pide {asked}: nada que no hubiera visto"
    return found, usage, f"pide {asked}: {len(found)} fragmentos"


class State(TypedDict, total=False):
    question: str
    began: float
    hits: list[Hit]
    tool: str        # no | disponible | con resultado | sin resultado
    found: list[Hit]  # lo que devolvió la herramienta
    cost: list[Usage]
    # Con `operator.add`, lo que devuelve un nodo se añade a la lista en vez de sustituirla.
    tries: Annotated[list[Answer], operator.add]
    log: Annotated[list[str], operator.add]


def is_better(second: Answer) -> bool:
    """¿Sustituye a un «no lo encuentro»? Ante la duda, no: inventar es peor que no responder."""
    return bool(second.cited) and not second.invalid and not abstains(second.text)


def next_step(tries: int, denies: bool, seconds: float, tool: str = "no") -> tuple[str, str]:
    """El siguiente nodo y el motivo."""
    if not denies:
        return "terminar", "la respuesta da un dato"
    if seconds > TIME_LIMIT:
        return "terminar", f"han pasado más de {TIME_LIMIT} s"
    if tries == 1:
        return "segundo intento", "dice que no lo encuentra"
    if tries == 2 and tool == "disponible":
        return "herramienta", "el segundo intento no aporta un dato citado"
    if tries == 2 and tool == "con resultado":
        return "tercer intento", "la herramienta ha devuelto algo nuevo"
    return "terminar", "no quedan intentos"


STEPS = ("buscar", "responder", "segundo intento", "herramienta", "tercer intento")


def build_graph(find: Callable[[str], list[Hit]], llm: OllamaLLM, tools: dict[str, BaseTool] | None = None):
    def search_node(state: State) -> State:
        return {"hits": find(state["question"]), "tool": "disponible" if tools else "no"}

    def answer_node(state: State) -> State:
        return {"tries": [lc.ask(state["question"], state["hits"], llm)]}

    def second_node(state: State) -> State:
        found = lc.ask(CLOSEST.format(question=state["question"]), state["hits"][:TOP], llm)
        # Se guardan todos los fragmentos de la búsqueda: los usados son los primeros, con igual número.
        return {"tries": [replace(found, hits=state["hits"],
                                  text=PREFIX + found.text if is_better(found) else found.text)]}

    def tool_node(state: State) -> State:
        found, usage, what = use_tool(state["question"], state["hits"], llm, tools)
        return {"found": found, "cost": [usage], "tool": "con resultado" if found else "sin resultado", "log": [what]}

    def third_node(state: State) -> State:
        return {"tries": [lc.ask(state["question"], state["found"], llm)]}

    def decide(state: State) -> State:
        tries = state["tries"]
        # La primera respuesta vale si no niega. A las siguientes se les exige además una cita.
        denies = abstains(tries[0].text) if len(tries) == 1 else not is_better(tries[-1])
        step, why = next_step(len(tries), denies, time.perf_counter() - state["began"], state["tool"])
        return {"log": [f"{step}: {why}"]}

    graph = StateGraph(State)
    for name, node in zip(STEPS, (search_node, answer_node, second_node, tool_node, third_node)):
        graph.add_node(name, node)
    graph.add_node("decidir", decide)
    graph.add_edge(START, "buscar")  # siempre: el modelo no puede saltarse la búsqueda
    graph.add_edge("buscar", "responder")
    for name in STEPS[1:]:
        graph.add_edge(name, "decidir")
    graph.add_conditional_edges("decidir", lambda state: state["log"][-1].split(":")[0],
                                {**{name: name for name in STEPS[2:]}, "terminar": END})
    return graph.compile()


def choose(tries: list[Answer], cost: list[Usage] = ()) -> tuple[Answer, str]:
    """La respuesta final, con el coste de todo lo que se pidió al modelo."""
    best, why = tries[0], "la primera respuesta"
    for n, other in enumerate(tries[1:], start=2):
        if is_better(other):
            best, why = other, f"el intento {n}: da un dato con cita válida"
            break
    else:
        if len(tries) > 1:
            why = "la primera respuesta: los demás intentos no aportan un dato citado"
    usage = tries[0].usage
    for other in (*(t.usage for t in tries[1:]), *cost):
        usage = add_usage(usage, other)
    return replace(best, usage=usage, attempts=tuple(t.text for t in tries)), why


def run_rag(question: str, find: Callable[[str], list[Hit]], llm: OllamaLLM, debug: bool = False,
            tools: dict[str, BaseTool] | None = None) -> Answer:
    logger = lc.StepLogger(STEPS, messages=False) if debug else None
    state = build_graph(find, llm, tools).invoke(
        {"question": question, "began": time.perf_counter()},
        config={"recursion_limit": 12, "callbacks": [logger] if logger else []})
    answer, why = choose(state["tries"], state.get("cost", []))
    if debug:
        for n, attempt in enumerate(state["tries"], start=1):
            lc.debug(f"intento {n}: {' '.join(attempt.text.split())}")
        for line in (*state["log"], f"se elige {why}"):
            lc.debug(line)
    return answer


def ask(question: str, hits: list[Hit], llm: OllamaLLM, tools: dict[str, BaseTool] | None = None) -> Answer:
    """Misma firma que rag.ask, para evaluarlo igual: la primera búsqueda ya viene hecha."""
    return run_rag(question, lambda _: hits, llm, tools=tools)
