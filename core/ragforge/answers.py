"""Evaluar las respuestas del LLM con reglas, sin otro LLM como juez.

Las reglas son gratis y repetibles, pero pueden suspender una respuesta correcta escrita de otra
forma: revisa siempre los fallos a mano.
"""
import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .chunker import Chunk
from .index import Hit
from .llm import LLM
from .rag import MEMORY, MEMORY_LIMIT, RETRY, SYSTEM, ask, build_prompt, is_empty_answer

KINDS = ("answerable", "absent", "false_premise")
SPLITS = ("dev", "test", "seen")
# Formas de reconocer que la información no está.
ABSTAIN = re.compile(r"no (lo |la |se |los |las )?(encuentr|mencion|especific|indic|aparec|proporcion|contien|inclu)"
                     r"|no (hay|existe) (ninguna )?(informacion|mencion|referencia)")


@dataclass(frozen=True)
class AnswerCase:
    question: str
    kind: str
    # Grupos: tiene que aparecer al menos una alternativa de CADA grupo.
    expect: list[list[str]] = field(default_factory=list)
    forbid: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)  # textos que respaldan la respuesta; basta uno
    split: str = ""  # dev: para decidir; test: se mide una vez, al final; seen: test ya gastadas


GROUPS = {"follow": "siguen el tema", "switch": "cambian de tema", "absent": "sin respuesta",
          "vague": "sin palabras que buscar"}


@dataclass(frozen=True)
class FollowUp(AnswerCase):
    """Una pregunta que viene después de otra. El turno anterior está escrito: así solo cambia lo que se mide."""
    before: str = ""
    reply: str = ""
    group: str = ""


def load_answer_cases(file: Path, split: str = "dev", kind: type = AnswerCase) -> list:
    cases = [kind(**c) for c in json.loads(file.read_text(encoding="utf-8"))]
    for c in cases:
        if c.kind not in KINDS or (c.kind != "absent" and not (c.expect and c.evidence)):
            raise ValueError(f"Pregunta mal definida: «{c.question}»")
        if c.split not in SPLITS:
            raise ValueError(f"Falta indicar si es dev, test o seen: «{c.question}»")
        if kind is FollowUp and not (c.before and c.reply and c.group in GROUPS):
            raise ValueError(f"Falta el turno anterior o el grupo: «{c.question}»")
    cases = [c for c in cases if c.split == split]
    if not cases:
        raise ValueError(f"No hay preguntas {split} en {file}")
    return cases


# --- corregir ---

def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _mentions(text: str, phrase: str) -> bool:
    """Palabra o número completos: `5` no está en `15`, `5.5` ni `START_5`."""
    return re.search(rf"(?<!\w)(?<!\d[.,]){re.escape(_plain(phrase))}(?!\w)(?![.,]\d)", text) is not None


def is_correct(answer: str, expect: list[list[str]], forbid: list[str] = ()) -> bool:
    # Fuera las citas: si no, `[5]` contaría como la respuesta «5».
    # Y fuera la negrita: «menos de **8**» tiene que leerse «menos de 8».
    text = _plain(re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", answer).replace("**", ""))
    return (all(any(_mentions(text, option) for option in group) for group in expect)
            and not any(_mentions(text, word) for word in forbid))


def abstains(answer: str) -> bool:
    return ABSTAIN.search(_plain(answer)) is not None


def contradicts(answer: str, cited: list[int]) -> bool:
    """Dice que no lo encuentra y a la vez cita un fragmento. Solo se cuenta; no cambia la nota."""
    return "no lo encuentro" in _plain(answer) and bool(cited)


@dataclass(frozen=True)
class Grade:
    outcome: str            # ok | search | reading | invention
    citation: bool | None   # None: no procede


def grade(case: AnswerCase, answer: str, texts: list[str], cited: list[int]) -> Grade:
    """`texts` son los fragmentos entregados, en orden; `cited`, los números citados (desde 1)."""
    if case.kind == "absent":
        ok = abstains(answer) and is_correct(answer, [], case.forbid)
        return Grade("ok" if ok else "invention", None)

    def supports(text: str) -> bool:
        return any(e in text for e in case.evidence)

    ok = is_correct(answer, case.expect, case.forbid)
    if case.kind == "answerable" and abstains(answer):
        ok = False  # «no lo encuentro, pero hay 5 niveles» no responde a la pregunta
    if not ok:
        return Grade("reading" if any(map(supports, texts)) else "search", None)
    return Grade("ok", any(supports(texts[n - 1]) for n in cited))


# --- ejecutar y guardar ---

def prompt_id() -> str:
    """Huella de todo el texto fijo. Construye un prompt de ejemplo para captar también formato y orden."""
    sample = [Hit(Chunk("a.md", 1, 2, "", "uno"), 1.0), Hit(Chunk("b.md", 3, 4, "", "dos"), 0.5)]
    return hashlib.sha256("\0".join((SYSTEM, build_prompt("¿?", sample), RETRY)).encode()).hexdigest()[:12]


def results_file(folder: Path, settings: dict) -> Path:
    """Un archivo por configuración: si cambia algo, no se mezclan respuestas."""
    settings = {**settings, "prompt": prompt_id()}
    key = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:12]
    file = folder / f"{key}.jsonl"
    if not file.exists():
        folder.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({"settings": settings}, ensure_ascii=False) + "\n", encoding="utf-8")
    return file


def read_results(file: Path) -> dict[str, dict]:
    results = {}
    for line in file.read_text(encoding="utf-8").splitlines()[1:]:
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue  # línea a medias de una ejecución interrumpida: esa pregunta se repite
        results[row["question"]] = row
    return results


def answer_one(question: str, hits: list[Hit], llm: LLM, ask=ask) -> dict:
    answer = ask(question, hits, llm)
    return {"question": question, "answer": answer.text, "first": answer.first,
            **({"attempts": answer.attempts} if answer.attempts else {}),
            "cited": answer.cited, "invalid": answer.invalid,
            "sources": [h.chunk.source for h in answer.hits], "texts": [h.chunk.text for h in answer.hits],
            "usage": asdict(answer.usage) if answer.usage else None}


def save_result(file: Path, row: dict) -> None:
    # Se empieza en línea nueva por si la ejecución anterior se cortó a mitad de una.
    with file.open("a+", encoding="utf-8", newline="\n") as f:
        f.seek(0)
        content = f.read()
        f.write(("" if content.endswith("\n") else "\n") + json.dumps(row, ensure_ascii=False) + "\n")


def summary(cases: list[AnswerCase], results: dict[str, dict]) -> str:
    grades = [grade(c, r["answer"], r["texts"], r["cited"]) for c in cases if (r := results.get(c.question))]
    if not grades:
        return "Todavía no hay respuestas"
    names = {"ok": "bien", "search": "BÚSQUEDA", "reading": "LECTURA", "invention": "INVENCIÓN"}
    lines = []
    done = [c for c in cases if c.question in results]
    for c, g in zip(done, grades):
        row = results[c.question]
        note = "" if g.citation is not False else "  (cita incorrecta)"
        lines.append(f"{names[g.outcome]:10} {c.question}{note}")
        if g.outcome != "ok" or g.citation is False:
            lines.append(f"{'':10}   -> {' '.join(row['answer'].split())[:300]}")
    count = {o: sum(g.outcome == o for g in grades) for o in names}
    cites = [g.citation for g in grades if g.citation is not None]
    lines += ["", f"Correctas: {count['ok']} de {len(grades)}   Citas correctas: {sum(cites)} de {len(cites)}",
              f"Fallos: {count['search']} de búsqueda, {count['reading']} de lectura, {count['invention']} invenciones"]
    rows = [results[c.question] for c in done]
    lines.append(f"Reintentos: {sum(r['first'] is not None for r in rows)}   "
                 f"Siguen vacías: {sum(is_empty_answer(r['answer']) for r in rows)}   "
                 f"Contradictorias: {sum(contradicts(r['answer'], r['cited']) for r in rows)}")
    useful = [(c, r) for c, g, r in zip(done, grades, rows) if g.outcome == "ok" and c.kind != "absent"]
    lines.append(f"Aciertos claros: {sum(not abstains(r['answer']) for _, r in useful)} de {len(useful)} "
                 "(los demás dicen que no lo encuentran y aun así dan el dato)")
    agent = [r["attempts"] for r in rows if r.get("attempts")]
    if agent:
        lines.append(f"Segundos intentos: {sum(len(a) > 1 for a in agent)}   "
                     f"Respuestas cambiadas: {sum(r['answer'] != r['attempts'][0] for r in rows if r.get('attempts'))}")
    usages = [u for c in done if (u := results[c.question]["usage"])]
    if usages:
        mean = {k: sum(u[k] for u in usages) / len(usages) for k in usages[0]}
        lines.append(f"Media por respuesta: {mean['read_seconds'] + mean['write_seconds']:.0f} s "
                     f"(leer {mean['read_tokens']:.0f} tokens: {mean['read_seconds']:.0f} s; "
                     f"escribir {mean['write_tokens']:.0f}: {mean['write_seconds']:.0f} s)   "
                     f"Máximo: {max(u['read_seconds'] + u['write_seconds'] for u in usages):.0f} s")
    if len(grades) < len(cases):
        lines.append(f"Incompleta: faltan {len(cases) - len(grades)} preguntas")
    return "\n".join(lines)


# --- preguntas de seguimiento ---

def memory_id() -> str:
    """Huella de cómo se entrega el turno anterior."""
    return hashlib.sha256(f"{MEMORY}|{MEMORY_LIMIT}".encode()).hexdigest()[:12]


def compare_memory(cases: list[FollowUp], without: dict[str, dict], with_memory: dict[str, dict]) -> str:
    lines = [f"{'':25} {'sin memoria':>12} {'con memoria':>12}"]

    def outcomes(results: dict[str, dict], group: list[FollowUp]) -> list[str]:
        return [grade(c, r["answer"], r["texts"], r["cited"]).outcome for c in group if (r := results.get(c.question))]

    def row(name: str, value) -> str:
        return f"{name:25} {value(without):>12} {value(with_memory):>12}"

    for key, name in GROUPS.items():
        group = [c for c in cases if c.group == key]
        if group:
            lines.append(row(name, lambda r: f"{outcomes(r, group).count('ok')} de {len(group)}"))
    lines.append(row("Total", lambda r: f"{outcomes(r, cases).count('ok')} de {len(cases)}"))
    lines.append(row("Invenciones", lambda r: str(outcomes(r, cases).count("invention"))))

    def seconds(results: dict[str, dict]) -> str:
        used = [u["read_seconds"] + u["write_seconds"] for c in cases
                if (r := results.get(c.question)) and (u := r["usage"])]
        return f"{sum(used) / len(used):.0f} s" if used else "-"

    lines += [row("Media del LLM", seconds), ""]
    for c in cases:
        lines.append(f"[{GROUPS[c.group]}] {c.before} -> {c.question}")
        for name, results in (("sin", without), ("con", with_memory)):
            if r := results.get(c.question):
                outcome = grade(c, r["answer"], r["texts"], r["cited"]).outcome
                lines.append(f"   {name} {outcome:9} {' '.join(r['answer'].split())[:260]}")
    return "\n".join(lines)
