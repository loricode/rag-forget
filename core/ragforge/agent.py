"""Un agente con LangGraph: revisa su respuesta antes de darla (opcional: pip install -e "core[agent]").

    buscar -> responder -> ¿dice que no está? -- no --> terminar
                                  |
                                  sí -> segundo intento, con menos texto -> terminar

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

from langgraph.graph import END, START, StateGraph

from . import langchain_rag as lc  # también apaga LangSmith
from .answers import abstains
from .index import Hit
from .llm import OllamaLLM
from .rag import Answer, add_usage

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

search = lc.search


class State(TypedDict, total=False):
    question: str
    began: float
    hits: list[Hit]
    # Con `operator.add`, lo que devuelve un nodo se añade a la lista en vez de sustituirla.
    tries: Annotated[list[Answer], operator.add]
    log: Annotated[list[str], operator.add]


def is_better(second: Answer) -> bool:
    """¿Sustituye a un «no lo encuentro»? Ante la duda, no: inventar es peor que no responder."""
    return bool(second.cited) and not second.invalid and not abstains(second.text)


def next_step(tries: int, denies: bool, seconds: float) -> tuple[str, str]:
    """El siguiente nodo y el motivo."""
    if not denies:
        return "terminar", "la respuesta da un dato"
    if seconds > TIME_LIMIT:
        return "terminar", f"han pasado más de {TIME_LIMIT} s"
    if tries == 1:
        return "segundo intento", "dice que no lo encuentra"
    return "terminar", "no quedan intentos"


STEPS = ("buscar", "responder", "segundo intento")


def build_graph(find: Callable[[str], list[Hit]], llm: OllamaLLM):
    def search_node(state: State) -> State:
        return {"hits": find(state["question"])}

    def answer_node(state: State) -> State:
        return {"tries": [lc.ask(state["question"], state["hits"], llm)]}

    def second_node(state: State) -> State:
        found = lc.ask(CLOSEST.format(question=state["question"]), state["hits"][:TOP], llm)
        # Se guardan todos los fragmentos de la búsqueda: los usados son los primeros, con igual número.
        return {"tries": [replace(found, hits=state["hits"],
                                  text=PREFIX + found.text if is_better(found) else found.text)]}

    def decide(state: State) -> State:
        tries = state["tries"]
        # La primera respuesta vale si no niega. A las siguientes se les exige además una cita.
        denies = abstains(tries[0].text) if len(tries) == 1 else not is_better(tries[-1])
        step, why = next_step(len(tries), denies, time.perf_counter() - state["began"])
        return {"log": [f"{step}: {why}"]}

    graph = StateGraph(State)
    for name, node in zip(STEPS, (search_node, answer_node, second_node)):
        graph.add_node(name, node)
    graph.add_node("decidir", decide)
    graph.add_edge(START, "buscar")  # siempre: el modelo no puede saltarse la búsqueda
    graph.add_edge("buscar", "responder")
    for name in STEPS[1:]:
        graph.add_edge(name, "decidir")
    graph.add_conditional_edges("decidir", lambda state: state["log"][-1].split(":")[0],
                                {"segundo intento": "segundo intento", "terminar": END})
    return graph.compile()


def choose(tries: list[Answer]) -> tuple[Answer, str]:
    """La respuesta final, con el coste de todos los intentos."""
    best, why = tries[0], "la primera respuesta"
    if len(tries) > 1:
        if is_better(tries[1]):
            best, why = tries[1], "el intento 2: da un dato con cita válida"
        else:
            why = "la primera respuesta: el segundo intento no aporta un dato citado"
    usage = tries[0].usage
    for other in tries[1:]:
        usage = add_usage(usage, other.usage)
    return replace(best, usage=usage, attempts=tuple(t.text for t in tries)), why


def run_rag(question: str, find: Callable[[str], list[Hit]], llm: OllamaLLM, debug: bool = False) -> Answer:
    logger = lc.StepLogger(STEPS, messages=False) if debug else None
    state = build_graph(find, llm).invoke(
        {"question": question, "began": time.perf_counter()},
        config={"recursion_limit": 12, "callbacks": [logger] if logger else []})
    answer, why = choose(state["tries"])
    if debug:
        for n, attempt in enumerate(state["tries"], start=1):
            lc.debug(f"intento {n}: {' '.join(attempt.text.split())}")
        for line in (*state["log"], f"se elige {why}"):
            lc.debug(line)
    return answer


def ask(question: str, hits: list[Hit], llm: OllamaLLM) -> Answer:
    """Misma firma que rag.ask, para evaluarlo igual: la primera búsqueda ya viene hecha."""
    return run_rag(question, lambda _: hits, llm)
