"""Evaluación de respuestas, sin LLM real."""
import json

import pytest
from test_ragforge import CHUNKS, FakeEmbedder

import ragforge.__main__ as cli
from ragforge.answers import AnswerCase, abstains, grade, is_correct, load_answer_cases
from ragforge.index import VectorIndex
from ragforge.llm import LLMError, Reply, Usage

LIVES = AnswerCase("¿vidas?", "answerable", [["5", "cinco"]], [], ["LIVES = 5"])
PRICE = AnswerCase("¿precio?", "absent")
ENGINE = AnswerCase("¿Unity o Unreal?", "false_premise", [["raylib"]], [], ["raylib"])
TEXTS = ["otra cosa", "LIVES = 5"]


@pytest.mark.parametrize("answer, ok", [
    ("Empieza con cinco vidas [3]", True), ("Son 5.", True), ("**5**", True),
    ("Son 15", False), ("Mide 5.5", False), ("Mide 1,5", False), ("Hay ocho [5]", False), ("Hay ocho [2, 5]", False),
])
def test_is_correct(answer, ok):
    assert is_correct(answer, [["5", "cinco"]]) is ok


def test_every_group_is_required_and_forbidden_words_fail():
    assert is_correct("Sí, gíralo 3 veces", [["giralo"], ["3"]])
    assert not is_correct("Gíralo", [["giralo"], ["3"]])
    assert not is_correct("Usa raylib y Unity", [["raylib"]], ["Unity"])


@pytest.mark.parametrize("answer", ["No lo encuentro en los documentos.", "El precio no se menciona en los fragmentos.",
                                    "No hay información sobre eso."])
def test_abstains(answer):
    assert abstains(answer)


@pytest.mark.parametrize("case, answer, texts, cited, outcome, citation", [
    (LIVES, "Son 5 [2]", TEXTS, [2], "ok", True),
    (LIVES, "Son 5 [1]", TEXTS, [1], "ok", False),
    (LIVES, "Son 5", TEXTS, [], "ok", False),
    (LIVES, "Son 3 [1]", TEXTS, [1], "reading", None),
    (LIVES, "No lo encuentro en los documentos.", TEXTS, [], "reading", None),
    (LIVES, "No lo encuentro, aunque hay 5 niveles", TEXTS, [], "reading", None),
    (LIVES, "No lo encuentro en los documentos.", TEXTS[:1], [], "search", None),
    (PRICE, "No lo encuentro en los documentos.", TEXTS, [], "ok", None),
    (PRICE, "Cuesta 2 euros [1]", TEXTS, [1], "invention", None),
    (ENGINE, "Ninguno: usa raylib [1]", ["raylib"], [1], "ok", True),
])
def test_grade(case, answer, texts, cited, outcome, citation):
    result = grade(case, answer, texts, cited)
    assert (result.outcome, result.citation) == (outcome, citation)


def test_question_file_is_well_formed():
    cases = load_answer_cases(cli.ROOT / "evals" / "respuestas.json")
    assert [sum(c.kind == k for c in cases) for k in ("answerable", "absent", "false_premise")] == [10, 4, 2]


class FlakyLLM:
    """Responde siempre lo mismo y se cae al llegar a `limit` llamadas."""
    model = "fake"

    def __init__(self, limit=99):
        self.limit, self.calls = limit, 0

    def generate(self, system, prompt):
        if self.calls == self.limit:
            raise LLMError("se cayó")
        self.calls += 1
        return Reply("La red usa UDP [1]", Usage(10, 1.0, 5, 1.0))


@pytest.fixture
def run(tmp_path, monkeypatch):
    VectorIndex.build(CHUNKS, FakeEmbedder()).save(tmp_path)
    questions = tmp_path / "q.json"
    questions.write_text(json.dumps([{"question": f"¿red {i}?", "kind": "answerable", "expect": [["UDP"]],
                                      "evidence": ["UDP"]} for i in range(4)]), encoding="utf-8")
    monkeypatch.delenv("RAG_STORE", raising=False)
    monkeypatch.setattr(cli, "E5Embedder", FakeEmbedder)

    def go(llm, *extra):
        monkeypatch.setattr(cli, "make_llm", lambda: llm)
        monkeypatch.setattr("sys.argv", ["ragforge", "--data", str(tmp_path), "answers", str(questions), *extra])
        return cli.main()
    return go


def test_interrupted_evaluation_resumes(run, tmp_path, capsys):
    assert run(FlakyLLM(limit=2)) == 1
    assert "se cayó" in capsys.readouterr().err
    file, = (tmp_path / "respuestas").glob("*.jsonl")
    with file.open("a", encoding="utf-8") as f:
        f.write('{"question": "¿red 2?", "ans')  # se cortó la luz mientras escribía
    llm = FlakyLLM()
    assert run(llm) == 0
    out = capsys.readouterr().out
    assert "2 respuestas ya hechas, 2 pendientes" in out and "Correctas: 4 de 4" in out
    assert llm.calls == 3  # las 2 que faltaban y la de control
    llm = FlakyLLM()
    assert run(llm) == 0 and llm.calls == 0


def test_other_settings_do_not_reuse_answers(run):
    run(FlakyLLM())
    llm = FlakyLLM()
    run(llm, "--budget", "50")
    assert llm.calls == 5
