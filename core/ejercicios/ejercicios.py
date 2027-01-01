"""Escribe tú las piezas clave, sin mirar antes la solución de ragforge/.

Comprueba con:  python -m pytest core/ejercicios
Usa solo Python y `math`, sin NumPy: así ves qué hace por dentro.
"""
import re

CITATION = re.compile(r"\[\d+(?:\s*,\s*\d+)*\]")  # [5] o [2, 5]


def cosine(a: list[float], b: list[float]) -> float:
    """1. Similitud coseno: producto punto dividido entre el producto de las longitudes.

    Si algún vector es todo ceros, devuelve 0. Pista: math.sqrt y zip.
    """
    raise NotImplementedError


def top_k(query: list[float], vectors: list[list[float]], k: int) -> list[int]:
    """2. Índices de los k vectores más parecidos a query, del más al menos parecido.

    Empates: primero el índice menor. Usa tu cosine().
    """
    raise NotImplementedError


def split_lines(lines: list[str], size: int, overlap: int) -> list[tuple[int, int]]:
    """3. Parte las líneas en ventanas de `size` que comparten `overlap` líneas.

    Devuelve (inicio, fin) contando desde 1, con el fin incluido. La última puede ser más corta.
    10 líneas, size=4, overlap=1 -> [(1, 4), (4, 7), (7, 10)]
    Si overlap >= size nunca avanzaría: lanza ValueError.
    """
    raise NotImplementedError


def recall_at_k(ranks: list[int | None], k: int) -> float:
    """4. Fracción de preguntas cuyo fragmento correcto quedó en el puesto k o mejor.

    ranks: puesto desde 1, o None si no apareció. Lista vacía -> 0.
    """
    raise NotImplementedError


def rrf(rankings: list[list[int]], k: int = 60) -> list[int]:
    """5. (Fase 2) Reciprocal Rank Fusion: une varias listas ordenadas en una sola.

    Cada lista suma 1 / (k + puesto) a cada elemento, con el puesto contando desde 1.
    Devuelve los elementos sin repetir, de mayor a menor suma. En empate, primero el que apareció antes.
    [[1, 2], [2, 3]] -> [2, 1, 3], porque el 2 está en las dos listas.
    """
    scores = {}  # un dict recuerda el orden de llegada: así se resuelven los empates
    for ranking in rankings:
        for place, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0) + 1 / (k + place)
    return sorted(scores, key=scores.get, reverse=True)  # sorted no altera el orden de los empatados


def is_correct(answer: str, options: list[str]) -> bool:
    """6. (Evaluar respuestas) ¿Contiene la respuesta alguna de las opciones, como palabra completa?

    - Sin distinguir mayúsculas: «Cinco» vale por «cinco».
    - `5` no está en `15`, en `50` ni en `5.5`, pero sí en «Son 5.»
    - Las citas no cuentan: en «Hay ocho [5]» no aparece el 5.
    Pista: el módulo `re`, con (?<!...) y (?!...) para mirar qué hay antes y después.
    """
    text = CITATION.sub(" ", answer).lower()
    # Delante no puede haber letra, cifra ni «5.» o «5,»; detrás, lo mismo al revés.
    return any(re.search(rf"(?<!\w)(?<!\d[.,]){re.escape(option.lower())}(?!\w)(?![.,]\d)", text)
               for option in options)


def is_empty_answer(text: str) -> bool:
    """7. (Mejorar respuestas) ¿Se queda sin contenido la respuesta al quitarle las citas?

    - «[5][1].» y «[1, 2]» están vacías: solo hay citas y signos.
    - «5 [3]» no lo está: el 5 es la respuesta.
    Pista: quita las citas con re.sub y mira si queda algún carácter con str.isalnum().
    """
    return not any(c.isalnum() for c in CITATION.sub("", text))


class Step:
    """8. (Fase 4) Un paso de una cadena, como los Runnable de LangChain.

    - Step(f).invoke(x) devuelve f(x).
    - a | b es otro Step que entrega la salida de a a la entrada de b.
    - a | f también vale si f es una función normal.
    Ejemplo: (Step(str.strip) | str.upper | len).invoke("  hola ") -> 4
    Pista: Python llama a a.__or__(b) cuando escribes a | b.
    """

    def __init__(self, function):
        self.function = function

    def invoke(self, value):
        return self.function(value)

    def __or__(self, other):
        following = other if isinstance(other, Step) else Step(other)
        # Un paso nuevo que ejecuta los dos: así los originales no cambian.
        return Step(lambda value: following.invoke(self.invoke(value)))


def next_step(tries: int, denies: bool, seconds: float, limit: float = 60) -> str:
    """9. (Fase 5) La decisión del agente: ¿qué nodo viene después de una respuesta?

    - tries: respuestas pedidas hasta ahora (1 o más). denies: la última dice que no lo encuentra.
    - seconds: tiempo gastado. limit: pasado ese tiempo no se empieza otro intento (gastarlo justo aún vale).
    Devuelve "segundo intento" solo si la respuesta niega, es la primera y queda tiempo; si no, "terminar".
    Pista: piensa primero en todo lo que obliga a parar. Así el agente no puede quedarse dando vueltas.
    """
    raise NotImplementedError


def remember(turns: list[tuple[str, str, bool]], limit: int = 600) -> str:
    """10. (Fase 6) ¿Qué recuerda el chat para entender «¿y al tiburón?»?

    - Cada turno es (pregunta, respuesta, completa). Usa solo el ÚLTIMO con completa=True; si no hay, devuelve "".
    - Quita las citas de la respuesta, con el espacio de delante: «Gira [1].» -> «Gira.»
    - Formato: "Usuario: <pregunta>\\nAsistente: <respuesta>"
    - Si mide más de `limit` caracteres, recórtalo y termina en «…», sin pasar del límite contando el «…».
    Pista: reversed() para empezar por el final, y CITATION precedido de \\s* para las citas.
    """
    raise NotImplementedError
