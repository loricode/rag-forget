"""El agente, con un modelo simulado."""
import sys

import pytest
from test_ragforge import CHUNKS, FakeEmbedder

import ragforge.__main__ as cli
from ragforge.chunker import Chunk, chunk_documents
from ragforge.index import Hit, VectorIndex
from ragforge.llm import LLMError
from ragforge.loader import load_documents

pytest.importorskip("langgraph", reason='falta LangGraph: pip install -e "core[agent]"')
from test_langchain import fake  # noqa: E402, F401

from ragforge import agent  # noqa: E402

HITS = [Hit(c, 0.5) for c in CHUNKS]
NO = "No lo encuentro en los documentos."


def prompts(server):
    return [r["messages"][1]["content"] for r in server.requests]


def test_first_answer_with_data_needs_one_call(fake):
    server = fake("Usa UDP [2]")
    answer = agent.ask("¿red?", HITS, server.llm())
    assert (answer.text, answer.cited, answer.attempts) == ("Usa UDP [2]", [2], ("Usa UDP [2]",))
    assert len(server.requests) == 1 and "la red usa UDP" in prompts(server)[0]  # la búsqueda va siempre delante


def test_second_attempt_recovers_the_data_with_less_text(fake):
    server = fake(NO, "No hay cables: usa UDP [2]")
    answer = agent.ask("¿qué cable usa la red?", HITS, server.llm())
    assert answer.text == agent.PREFIX + "No hay cables: usa UDP [2]" and answer.attempts[0] == NO
    assert answer.hits[answer.cited[0] - 1].chunk.source == "b.md:5-9"  # el 2 es el mismo fragmento 2
    first, second = prompts(server)
    assert "[3] c.md" in first and "[2] b.md" in second and "[3] c.md" not in second
    assert answer.usage.read_seconds == 4  # 2 + 2


@pytest.mark.parametrize("second", [
    NO,
    "Usa UDP",                                  # sin cita
    "Usa UDP [3]",                              # el 3 no se entregó en el segundo intento
    "No lo encuentro, pero mencionan UDP [2]",  # sigue negando
])
def test_doubtful_second_attempt_is_discarded(fake, second):
    server = fake(NO, second)
    answer = agent.ask("¿red?", HITS, server.llm())
    assert answer.text == NO and answer.cited == [] and len(server.requests) == 2


def test_no_second_attempt_after_the_time_limit(fake, monkeypatch):
    monkeypatch.setattr(agent, "TIME_LIMIT", -1)
    server = fake(NO)
    assert agent.ask("¿red?", HITS, server.llm()).text == NO and len(server.requests) == 1


@pytest.mark.parametrize("tries, denies, seconds, step", [
    (1, False, 0, "terminar"), (1, True, 0, "segundo intento"), (1, True, 61, "terminar"),
    (2, True, 0, "terminar"), (2, False, 0, "terminar"),
])
def test_next_step(tries, denies, seconds, step):
    assert agent.next_step(tries, denies, seconds)[0] == step


def test_model_failure_in_second_attempt_is_reported(fake):
    server = fake(NO)
    find_calls = []

    def find(question):
        find_calls.append(question)
        return HITS
    original = agent.lc.ask

    def ask(question, hits, llm):
        if len(hits) == agent.TOP:
            server.status = 500
        return original(question, hits, llm)
    agent.lc.ask = ask
    try:
        with pytest.raises(LLMError, match="500"):
            agent.run_rag("¿red?", find, server.llm())
    finally:
        agent.lc.ask = original
    assert find_calls == ["¿red?"]


def test_cli_debug_shows_both_attempts_and_the_reason(fake, tmp_path, monkeypatch, capsys):
    VectorIndex.build(CHUNKS, FakeEmbedder()).save(tmp_path)
    monkeypatch.delenv("RAG_STORE", raising=False)
    monkeypatch.setattr(cli, "E5Embedder", FakeEmbedder)
    monkeypatch.setattr(cli, "make_llm", lambda: fake(NO, "Usa UDP [1]").llm())
    monkeypatch.setattr("sys.argv", ["ragforge", "--data", str(tmp_path), "ask", "¿red?", "--pipeline", "agent", "--debug"])
    assert cli.main() == 0
    shown = capsys.readouterr()
    assert "Usa UDP [1]" in shown.out and "b.md:5-9" in shown.out
    for text in (f"intento 1: {NO}", "intento 2: Lo más cercano en los documentos: Usa UDP [1]", "dice que no lo encuentra", "se elige el intento 2"):
        assert text in shown.err


def test_missing_langgraph_is_explained(tmp_path, monkeypatch, capsys):
    import ragforge
    monkeypatch.setitem(sys.modules, "ragforge.agent", None)
    monkeypatch.delattr(ragforge, "agent")
    monkeypatch.setattr(cli, "make_llm", lambda: None)
    monkeypatch.setattr("sys.argv", ["ragforge", "--data", str(tmp_path), "ask", "¿red?", "--pipeline", "agent"])
    assert cli.main() == 1
    assert 'pip install -e "core[agent]"' in capsys.readouterr().err


# --- herramientas ---

NEW = Chunk("src/main.cpp", 10, 14, "", "el juego usa raylib")


def tools_for(searches=None, chunks=(*CHUNKS, NEW)):
    def find(query):
        if searches is not None:
            searches.append(query)
        return [Hit(NEW, 1.0)]
    return agent.make_tools(find, VectorIndex(list(chunks), [0] * len(chunks), "m").file)


def test_tool_is_used_once_and_its_fragments_are_cited(fake):
    searches = []
    server = fake(NO, NO, ("buscar", {"consulta": "raylib"}), "Usa raylib [1]")
    answer = agent.ask("¿motor?", HITS, server.llm(), tools_for(searches))
    assert (answer.text, answer.attempts) == ("Usa raylib [1]", (NO, NO, "Usa raylib [1]"))
    assert answer.hits[0].chunk == NEW and searches == ["raylib"]  # la cita apunta a lo que trajo la herramienta
    assert len(server.requests) == 4 and answer.usage.read_seconds == 8  # también se cuenta elegir la herramienta
    assert {t["function"]["name"] for t in server.requests[2]["tools"]} == {"buscar", "leer_archivo"}


def test_no_fourth_attempt_and_the_first_answer_stays(fake):
    server = fake("No lo encuentro en los documentos. Falta el motor.", NO, ("buscar", {"consulta": "x"}), NO)
    answer = agent.ask("¿motor?", HITS, server.llm(), tools_for())
    assert answer.text.endswith("Falta el motor.") and answer.hits == HITS and len(server.requests) == 4


def test_tool_is_not_offered_if_the_second_attempt_works(fake):
    server = fake(NO, "Usa UDP [2]")
    assert agent.ask("¿red?", HITS, server.llm(), tools_for()).cited == [2] and len(server.requests) == 2


@pytest.mark.parametrize("request_", [
    "No hace falta buscar: es Overwatch [1]",            # contesta en vez de pedir
    ("borrar_archivo", {"ruta": "a.md"}),                # no existe
    ("buscar", {}),                                      # falta un argumento
    ("buscar", {"consulta": "  "}),
    ("leer_archivo", {"ruta": "a.md", "linea": "diez"}),
    ("leer_archivo", {"ruta": "../../.ssh/id_rsa"}),
    ("leer_archivo", {"ruta": "a.md"}),                  # ya lo había visto
])
def test_bad_tool_request_keeps_the_best_answer(fake, request_):
    server = fake(NO, NO, request_)
    answer = agent.ask("¿motor?", HITS, server.llm(), tools_for())
    assert answer.text == NO and len(server.requests) == 3


def test_read_file_uses_the_index_and_never_the_disk(tmp_path, monkeypatch):
    (tmp_path / "config.py").write_text('host = "a"\npassword = "Secreta-123"\n', encoding="utf-8")
    chunks = chunk_documents(load_documents(tmp_path))
    read = tools_for(chunks=chunks)["leer_archivo"]
    (tmp_path / "config.py").write_text("cambiado", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    text = "\n".join(h.chunk.text for h in read.invoke({"ruta": "config.py"}))
    assert 'host = "a"' in text and "Secreta-123" not in text and "cambiado" not in text
    assert read.invoke({"ruta": str(tmp_path / "config.py")}) == []


def test_read_file_starts_at_the_line_and_respects_the_budget():
    long = [Chunk("x.md", n, n + 9, "", "a" * 1000) for n in (1, 11, 21, 31, 41)]
    read = tools_for(chunks=long)["leer_archivo"]
    assert [h.chunk.start for h in read.invoke({"ruta": "x.md", "linea": 15})] == [11, 21]


def test_time_limit_also_stops_the_tool():
    assert agent.next_step(2, True, 61, "disponible")[0] == "terminar"
    assert agent.next_step(2, True, 61, "con resultado")[0] == "terminar"
    assert agent.next_step(2, True, 5, "sin resultado")[0] == "terminar"
