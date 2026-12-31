"""Preparar texto para buscar por palabras. Se aplica igual a los fragmentos y a la pregunta."""
import re
import unicodedata


def words(text: str) -> str:
    """Solo palabras separadas por espacios: `stepBoss(p.pos)` -> `step Boss p pos`.

    Sin tildes, porque mucha gente (y mucho código) no las escribe. Al quitar los símbolos,
    PostgreSQL no toma `p.pos` por una dirección web ni la pregunta puede contener operadores.
    """
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", text))


def identifiers(text: str) -> list[str]:
    """Nombres propios del código (`WATER_Y`, `stepBoss`), enteros y en minúsculas.

    Se guardan aparte de las palabras para que una coincidencia exacta pese mucho más.
    """
    names = re.findall(r"[A-Za-z_]\w*", text)
    return sorted({n.lower() for n in names if "_" in n.strip("_") or re.search(r"[a-z][A-Z]", n)})
