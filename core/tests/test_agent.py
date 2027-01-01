"""El agente, con un modelo simulado."""
import sys

import pytest
from test_ragforge import CHUNKS, FakeEmbedder

import ragforge.__main__ as cli
from ragforge.index import Hit, VectorIndex
from ragforge.llm import LLMError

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
