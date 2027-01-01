"""Evaluación de respuestas, sin LLM real."""
import json
from pathlib import Path

import httpx
import pytest
from test_ragforge import CHUNKS, FakeEmbedder

import ragforge.__main__ as cli
from ragforge import answers
from ragforge.answers import (AnswerCase, FollowUp, abstains, compare_memory, contradicts, grade, is_correct,
                              load_answer_cases, prompt_id, summary)
from ragforge.chunker import Chunk
from ragforge.index import Hit, VectorIndex
from ragforge.llm import LLMError, OllamaLLM, Reply, Usage
from ragforge.rag import Turn, ask, build_prompt, is_empty_answer, remember
from ragforge.search import retrieve_follow_up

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
    for split, expected in (("dev", [14, 5, 5]), ("test", [4, 4, 4]), ("seen", [7, 2, 3])):
        cases = load_answer_cases(cli.ROOT / "evals" / "respuestas.json", split)
        assert [sum(c.kind == k for c in cases) for k in ("answerable", "absent", "false_premise")] == expected


@pytest.mark.parametrize("split", [{}, {"split": "otro"}])
def test_question_without_valid_split_is_rejected(tmp_path, split):
    file = tmp_path / "q.json"
    file.write_text(json.dumps([{"question": "¿precio?", "kind": "absent", **split}]), encoding="utf-8")
    with pytest.raises(ValueError, match="precio"):
        load_answer_cases(file)


@pytest.mark.parametrize("answer, cited, expected", [
    ("No lo encuentro en los documentos. Se necesitan 100 borojós [1]", [1], True),
    ("No lo encuentro en los documentos.", [], False),
    ("No usa Unity ni Unreal, sino raylib [1]", [1], False),
])
def test_contradicts(answer, cited, expected):
    assert contradicts(answer, cited) is expected


def test_prompt_id_changes_with_format_and_retry(monkeypatch):
    before = answers.prompt_id()
    assert answers.prompt_id() == before
    with monkeypatch.context() as m:
        m.setattr(answers, "build_prompt", lambda question, hits: "otro formato")
        assert answers.prompt_id() != before
    with monkeypatch.context() as m:
        m.setattr(answers, "RETRY", "otro reintento")
        assert answers.prompt_id() != before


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
                                      "evidence": ["UDP"], "split": "dev"} for i in range(4)]
                                    + [{"question": "¿test?", "kind": "absent", "split": "test"}]), encoding="utf-8")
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


def test_summary_separates_clear_answers_and_agent_attempts():
    def row(question, answer, seconds, attempts=()):
        return {"question": question, "answer": answer, "first": None, "cited": [1], "texts": ["raylib LIVES = 5"],
                "usage": {"read_tokens": 1, "read_seconds": seconds, "write_tokens": 1, "write_seconds": 0},
                **({"attempts": attempts} if attempts else {})}
    rows = [row(ENGINE.question, "No lo encuentro en los documentos. Usa raylib [1]", 10),
            row(LIVES.question, "Son 5 [1]", 30, ("No lo encuentro", "Son 5 [1]")),
            row(PRICE.question, "No lo encuentro", 20, ("No lo encuentro", "No lo encuentro"))]
    text = summary([ENGINE, LIVES, PRICE], {r["question"]: r for r in rows})
    assert "Correctas: 3 de 3" in text and "Aciertos claros: 1 de 2" in text
    assert "Segundos intentos: 2   Respuestas cambiadas: 1" in text and "Máximo: 30 s" in text


def test_split_test_only_on_request(run, capsys):
    run(FlakyLLM(), "--split", "test")
    assert "¿test?" in capsys.readouterr().out
    run(FlakyLLM())
    assert "¿test?" not in capsys.readouterr().out


class ScriptedLLM:
    """Da las respuestas de la lista en orden; una excepción se lanza."""
    model = "scripted"

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def generate(self, system, prompt):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return Reply(reply, Usage(10, 2.0, 5, 1.0))


HITS = [Hit(c, 1.0) for c in CHUNKS]


def test_empty_answer_is_retried_once_and_cost_adds_up():
    llm = ScriptedLLM("[2][1]", "Usa UDP [2]")
    answer = ask("¿red?", HITS, llm)
    assert (answer.text, answer.cited, answer.first) == ("Usa UDP [2]", [2], "[2][1]")
    assert answer.usage == Usage(20, 4.0, 10, 2.0)
    assert llm.prompts[1].startswith(llm.prompts[0]) and llm.prompts[1] != llm.prompts[0]


@pytest.mark.parametrize("text", ["5 [3]", "No lo encuentro en los documentos.", "Sí."])
def test_answers_with_content_are_not_retried(text):
    llm = ScriptedLLM(text)
    assert ask("?", HITS, llm).first is None and len(llm.prompts) == 1


@pytest.mark.parametrize("text, empty", [("", True), ("[5][1].", True), (" [1, 2] ", True), ("**", True),
                                         ("5 [3]", False), ("ñ", False)])
def test_is_empty_answer(text, empty):
    assert is_empty_answer(text) is empty


def ask_cli(tmp_path, monkeypatch, llm):
    VectorIndex.build(CHUNKS, FakeEmbedder()).save(tmp_path)
    monkeypatch.delenv("RAG_STORE", raising=False)
    monkeypatch.setattr(cli, "E5Embedder", FakeEmbedder)
    monkeypatch.setattr(cli, "make_llm", lambda: llm)
    monkeypatch.setattr("sys.argv", ["ragforge", "--data", str(tmp_path), "ask", "¿red?"])
    return cli.main()


def test_still_empty_warns_and_shows_sources(tmp_path, monkeypatch, capsys):
    llm = ScriptedLLM("[1]", "[1].")
    assert ask_cli(tmp_path, monkeypatch, llm) == 0
    out = capsys.readouterr().out
    assert "no redactó una respuesta" in out and "b.md:5-9" in out and len(llm.prompts) == 2


def test_error_in_retry_is_reported(tmp_path, monkeypatch, capsys):
    assert ask_cli(tmp_path, monkeypatch, ScriptedLLM("[1]", LLMError("se cayó"))) == 1
    shown = capsys.readouterr()
    assert "se cayó" in shown.err and "[1]" not in shown.out


def test_retries_are_graded_saved_and_counted(run, tmp_path, capsys):
    run(ScriptedLLM("[1]", *["La red usa UDP [1]"] * 9))
    assert "Correctas: 4 de 4" in (out := capsys.readouterr().out) and "Reintentos: 1   Siguen vacías: 0" in out
    file, = (tmp_path / "respuestas").glob("*.jsonl")
    assert json.loads(file.read_text(encoding="utf-8").splitlines()[1])["first"] == "[1]"


def test_ollama_unload_keeps_the_model_out_of_memory():
    seen = []
    client = httpx.Client(base_url="http://x", transport=httpx.MockTransport(
        lambda r: seen.append((r.url.path, json.loads(r.content))) or httpx.Response(200, json={"done": True})))
    OllamaLLM("m", client).unload()
    assert seen == [("/api/generate", {"model": "m", "keep_alive": 0})]


# --- memoria ---

def test_memory_is_the_last_complete_turn_without_citations():
    turns = [Turn("¿erizo?", "Gira [1][2, 3]."), Turn("¿medusa?", "Salta", complete=False)]
    assert remember(turns) == "Usuario: ¿erizo?\nAsistente: Gira."
    assert remember([]) == "" and remember(turns[1:]) == ""
    assert remember([Turn("a", "1"), Turn("b", "2")]) == "Usuario: b\nAsistente: 2"


def test_long_memory_is_cut_to_the_limit():
    text = remember([Turn("¿q?", "palabra " * 200)], limit=100)
    assert len(text) <= 100 and text.startswith("Usuario: ¿q?") and text.endswith("…")


def test_without_memory_the_prompt_does_not_change():
    hits = [Hit(Chunk("a.md", 1, 2, "", "uno"), 1.0)]
    assert build_prompt("¿q?", hits) == "<fragmentos>\n[1] a.md:1-2\nuno\n</fragmentos>\n\nPregunta: ¿q?"
    assert prompt_id() == "65a19e9177d1"  # si cambia, las evaluaciones guardadas dejan de valer
    with_memory = build_prompt("¿q?", hits, "Usuario: {x}")
    assert with_memory.startswith("<fragmentos>\n[1] a.md:1-2\nuno\n</fragmentos>")  # no quita fragmentos
    assert "Usuario: {x}" in with_memory and with_memory.endswith("Pregunta: ¿q?")


def test_follow_ups_need_a_previous_turn(tmp_path):
    file = tmp_path / "c.json"
    case = {"split": "dev", "kind": "absent", "question": "¿y?", "group": "absent", "before": "a", "reply": "b"}
    file.write_text(json.dumps([case]), encoding="utf-8")
    assert load_answer_cases(file, kind=FollowUp)[0].before == "a"
    for broken in ({"reply": ""}, {"group": "otro"}):
        file.write_text(json.dumps([case | broken]), encoding="utf-8")
        with pytest.raises(ValueError, match="turno anterior"):
            load_answer_cases(file, kind=FollowUp)


def test_memory_comparison_by_group():
    cases = [FollowUp("¿y al tiburón?", "answerable", [["no se vence"]], evidence=["x"], before="a", reply="b", group="follow"),
             FollowUp("¿precio?", "absent", before="a", reply="b", group="absent")]
    row = {"texts": ["x"], "cited": [1], "usage": None}
    no = {c.question: row | {"answer": "No lo encuentro."} for c in cases}
    yes = {"¿y al tiburón?": row | {"answer": "No se vence [1]"}, "¿precio?": row | {"answer": "5 euros [1]"}}
    table = compare_memory(cases, no, yes).splitlines()
    assert [line.split()[-6:] for line in table if line.startswith("siguen")] == [["0", "de", "1", "1", "de", "1"]]
    assert [line.split() for line in table if line.startswith("Invenciones")] == [["Invenciones", "0", "1"]]


def test_conversation_file_is_well_formed():
    file = Path(__file__).parents[2] / "evals" / "conversaciones.json"
    dev, test = (load_answer_cases(file, s, FollowUp) for s in ("dev", "test"))
    assert (len(dev), len(test)) == (12, 8)
    assert len({c.question for c in dev + test}) == 20


def test_bold_does_not_hide_a_forbidden_phrase():
    assert not is_correct("Corre a menos de **8 m/s**", [["8"]], ["menos de 8"])
    assert is_correct("Corre a **8 m/s**", [["8"]], ["menos de 8"])


def test_follow_up_alternates_both_searches_without_repeating():
    a, b, c, d = (Hit(Chunk(f"{n}.md", 1, 2, "", n), 1.0) for n in "abcd")
    asked = []

    def find(text):
        asked.append(text)
        return [a, b] if text == "¿y eso?" else [b, c, d]
    assert retrieve_follow_up(find, "¿y eso?", "¿arco?") == [a, b, c, d]
    assert asked == ["¿y eso?", "¿arco? ¿y eso?"]
    asked.clear()
    assert retrieve_follow_up(find, "¿y eso?") == [a, b] and asked == ["¿y eso?"]
