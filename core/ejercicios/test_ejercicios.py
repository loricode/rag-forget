import pytest
from ejercicios import Step, cosine, is_correct, is_empty_answer, next_step, recall_at_k, remember, rrf, split_lines, top_k


def test_1_cosine():
    assert cosine([1, 0], [5, 0]) == pytest.approx(1)  # la longitud no importa
    assert cosine([1, 0], [0, 3]) == pytest.approx(0)
    assert cosine([1, 2], [-1, -2]) == pytest.approx(-1)
    assert cosine([3, 4], [4, 3]) == pytest.approx(0.96)
    assert cosine([0, 0], [1, 1]) == 0


def test_2_top_k():
    vectors = [[0, 1], [1, 0], [1, 1], [2, 0]]
    assert top_k([1, 0], vectors, 3) == [1, 3, 2]
    assert top_k([1, 0], vectors, 10) == [1, 3, 2, 0]


def test_3_split_lines():
    assert split_lines(["x"] * 10, 4, 1) == [(1, 4), (4, 7), (7, 10)]
    assert split_lines(["x"] * 5, 4, 0) == [(1, 4), (5, 5)]
    assert split_lines(["x"] * 2, 4, 1) == [(1, 2)]
    assert split_lines([], 4, 1) == []
    with pytest.raises(ValueError):
        split_lines(["x"], 2, 2)


def test_4_recall_at_k():
    assert recall_at_k([1, 3, None, 7], 3) == 0.5
    assert recall_at_k([1, 3, None, 7], 1) == 0.25
    assert recall_at_k([], 5) == 0


def test_5_rrf():
    assert rrf([[1, 2], [2, 3]]) == [2, 1, 3]
    assert rrf([[7, 5, 6]]) == [7, 5, 6]
    assert rrf([[3, 1, 2], []]) == [3, 1, 2]
    assert rrf([]) == []
    assert rrf([[1, 2, 3], [4, 3]], k=60)[0] == 3
    assert rrf([[1, 2, 3], [4, 3]], k=0)[0] == 1  # con k=0, ser primero pesa muchísimo


def test_6_is_correct():
    assert is_correct("Empieza con Cinco vidas [3]", ["5", "cinco"])
    assert is_correct("Son 5.", ["5"])
    assert is_correct("5", ["5"])
    for wrong in ("Son 15", "Son 50", "Mide 5.5 m", "Mide 1.5 m", "Hay ocho [5]", "Hay ocho [2, 5]", "encinco"):
        assert not is_correct(wrong, ["5", "cinco"]), wrong


def test_7_is_empty_answer():
    for empty in ("", "  ", "[5]", "[5][1].", "[1, 2]", "**[3]**"):
        assert is_empty_answer(empty), empty
    for full in ("5 [3]", "Sí.", "Son cinco [5]", "No lo encuentro en los documentos."):
        assert not is_empty_answer(full), full


def test_8_step():
    clean = Step(str.strip)
    assert clean.invoke("  hola ") == "hola"
    chain = clean | str.upper | Step(len)
    assert chain.invoke("  hola ") == 4
    assert clean.invoke(" a ") == "a"  # unir pasos no cambia los originales
    double_then_add, add_then_double = Step(lambda x: x * 2) | (lambda x: x + 1), Step(lambda x: x + 1) | (lambda x: x * 2)
    assert (double_then_add.invoke(5), add_then_double.invoke(5)) == (11, 12)
    assert (Step(lambda x: x + 1) | (Step(lambda x: x * 2) | (lambda x: x - 3))).invoke(1) == 1


def test_9_next_step():
    assert next_step(1, True, 10) == "segundo intento"
    assert next_step(1, False, 10) == "terminar"  # ya hay respuesta
    assert next_step(2, True, 10) == "terminar"  # nunca un tercer intento
    assert next_step(5, True, 10) == "terminar"
    assert next_step(1, True, 61) == "terminar"  # sin tiempo
    assert next_step(1, True, 60) == "segundo intento"
    assert next_step(1, True, 10, limit=5) == "terminar"


def test_10_remember():
    turns = [("¿erizo?", "Gira [1][2, 3].", True), ("¿medusa?", "Sal", False)]
    assert remember(turns) == "Usuario: ¿erizo?\nAsistente: Gira."
    assert remember([]) == "" and remember([("a", "b", False)]) == ""
    assert remember([("a", "1", True), ("b", "2", True)]) == "Usuario: b\nAsistente: 2"
    long = remember([("¿q?", "palabra " * 200, True)], limit=100)
    assert len(long) <= 100 and long.startswith("Usuario: ¿q?") and long.endswith("…")
