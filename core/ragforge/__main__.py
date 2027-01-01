"""Línea de comandos: python -m ragforge index|search|ask|eval|answers"""
import argparse
import os
import sys
import time
from functools import partial
from pathlib import Path

from .answers import (SPLITS, FollowUp, answer_one, compare_memory, load_answer_cases, memory_id, read_results,
                      results_file, save_result, summary)
from .chunker import chunk_documents
from .embedder import E5Embedder
from .evaluate import evaluate, load_cases, report, split_valid
from .index import VectorIndex
from .llm import LLMError, OllamaLLM, make_llm
from .loader import load_documents
from .power import full_speed
from .rag import BUDGET, Turn, ask, fit_budget, is_empty_answer, remember
from .search import (MODES, RERANK_POOL, CrossEncoderReranker, open_store, retrieve,
                     retrieve_follow_up, store_name)

ROOT = Path(__file__).resolve().parents[2]
PIPELINES = ("native", "langchain", "langchain-basic", "agent")


def main() -> int:
    # En Windows la salida redirigida no usa UTF-8 y las tildes saldrían rotas.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    full_speed()

    parser = argparse.ArgumentParser(prog="ragforge", description="Pregunta a tu código y tus documentos")
    parser.add_argument("--data", type=Path, default=ROOT / "data", help="carpeta del índice en archivos")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("index", help="leer una carpeta y crear o actualizar el índice")
    p.add_argument("folder", type=Path)
    for name, text in (("search", "ver qué fragmentos encuentra, sin LLM"), ("ask", "responder con citas")):
        p = commands.add_parser(name, help=text)
        p.add_argument("question")
        p.add_argument("--mode", choices=MODES, help="por defecto, el mejor que admita el almacenamiento")
        p.add_argument("--rerank", action="store_true", help="releer los primeros con otro modelo: más preciso y lento")
        p.add_argument("--pool", type=int, default=RERANK_POOL, help="cuántos relee --rerank")
        # En ask manda el presupuesto; -k es solo un tope.
        p.add_argument("-k", type=int, default=6 if name == "search" else 20, help="cuántos fragmentos como mucho")
        if name == "ask":
            p.add_argument("--budget", type=int, default=BUDGET, help="caracteres de fragmentos para el LLM")
            p.add_argument("--debug", action="store_true", help="ver los pasos de LangChain o del agente")
            add_pipeline(p)
    p = commands.add_parser("eval", help="comparar la calidad de los modos de búsqueda")
    p.add_argument("file", type=Path, nargs="?", default=ROOT / "evals" / "busqueda.json")
    p.add_argument("--split", choices=("dev", "test"), default="dev", help="test: solo al cerrar una fase")
    p.add_argument("--mode", choices=MODES, help="medir un solo modo")
    p.add_argument("--rerank", action="store_true", help="medir también con el reranker")
    p.add_argument("--pool", type=int, default=RERANK_POOL, help="cuántos relee --rerank")
    p.add_argument("-k", type=int, default=6)
    p.add_argument("--budget", type=int, help="contar solo los fragmentos que caben en estos caracteres")
    add_pipeline(p)
    p = commands.add_parser("answers", help="evaluar las respuestas del LLM (lento, se puede reanudar)")
    p.add_argument("file", type=Path, nargs="?", default=ROOT / "evals" / "respuestas.json")
    p.add_argument("--split", choices=SPLITS, default="dev", help="test: solo al cerrar una fase")
    p.add_argument("--mode", choices=MODES)
    p.add_argument("--rerank", action="store_true")
    p.add_argument("--pool", type=int, default=RERANK_POOL)
    p.add_argument("-k", type=int, default=20)
    p.add_argument("--budget", type=int, default=BUDGET)
    add_pipeline(p)
    p = commands.add_parser("followups", help="comparar preguntas de seguimiento con y sin memoria (lento)")
    p.add_argument("file", type=Path, nargs="?", default=ROOT / "evals" / "conversaciones.json")
    p.add_argument("--split", choices=("dev", "test"), default="dev", help="test: solo al cerrar una fase")
    p.add_argument("--mode", choices=MODES)
    p.add_argument("--rerank", action="store_true")
    p.add_argument("--pool", type=int, default=RERANK_POOL)
    p.add_argument("-k", type=int, default=20)
    p.add_argument("--budget", type=int, default=BUDGET)
    for name, text in (("chat", "abrir el chat en el navegador (arranca todo lo necesario)"),
                       ("serve", "solo el servicio interno del chat, accesible desde este equipo")):
        p = commands.add_parser(name, help=text)
        p.add_argument("--port", type=int, default=8000, help="puerto del servicio interno")
        p.add_argument("--no-rerank", action="store_true", help="buscar más rápido y con menos RAM, pero peor")
        p.add_argument("--pool", type=int, default=48)
        if name == "chat":
            p.add_argument("--no-browser", action="store_true", help="no abrir el navegador")
    args = parser.parse_args()

    try:
        run(args)
    except (LLMError, OSError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


def add_pipeline(p: argparse.ArgumentParser) -> None:
    p.add_argument("--pipeline", choices=PIPELINES, default="native",
                   help="native: código propio; langchain: responde LangChain; langchain-basic: también busca; "
                        "agent: lo intenta otra vez si no lo encuentra")
    p.add_argument("--folder", type=Path, help="carpeta que lee langchain-basic, que no guarda índice")


def load_pipeline(name: str):
    """Solo se importa si se pide: es opcional y tarda."""
    try:
        if name == "agent":
            from . import agent as module
        else:
            from . import langchain_rag as module
    except ImportError as e:
        extra, library = ("agent", "LangGraph") if name == "agent" else ("langchain", "LangChain")
        raise ValueError(f'Falta {library}. Instálalo con: pip install -e "core[{extra}]"') from e
    return module


def run(args: argparse.Namespace) -> None:
    if args.command == "index":
        index(args)
        return
    if args.command in ("chat", "serve"):
        serve(args)
        return
    llm = make_llm() if args.command in ("ask", "answers", "followups") else None  # lo primero: si está mal configurado, avisa ya
    pipeline = getattr(args, "pipeline", "native")
    lc = load_pipeline(pipeline) if pipeline != "native" else None
    if getattr(args, "debug", False) and not lc:
        raise ValueError("--debug muestra los pasos de LangChain o del agente: añade --pipeline langchain o agent")
    if pipeline == "langchain-basic":
        if not args.folder:
            raise ValueError("langchain-basic no guarda índice: indica la carpeta con --folder")
        print("Troceando y calculando embeddings con LangChain...", file=sys.stderr, flush=True)
        store = lc.BasicStore(args.folder, E5Embedder())
    else:
        store = open_store(args.data)
    if args.command == "eval":
        compare(args, store, lc)
        return
    if args.command == "answers":
        evaluate_answers(args, store, llm, lc)
        return
    if args.command == "followups":
        evaluate_followups(args, store, llm)
        return

    mode = args.mode or store.modes[-1]
    reranker = CrossEncoderReranker() if args.rerank else None
    embedder = E5Embedder()

    def find(question: str) -> list:
        return retrieve(store, question, embedder, args.k, mode, reranker, args.pool)

    if args.command == "search":
        hits = find(args.question)
        for n, hit in enumerate(hits, start=1):
            preview = " ".join(hit.chunk.text.split())[:160]
            print(f"[{n}] {hit.score:.3f}  {hit.chunk.source}\n      {preview}")
        return
    if lc:
        answer = lc.run_rag(args.question, lambda q: fit_budget(find(q), args.budget), llm, args.debug)
    else:
        answer = ask(args.question, fit_budget(find(args.question), args.budget), llm)
    if is_empty_answer(answer.text):
        print("Aviso: el modelo no redactó una respuesta. Mira las fuentes o cambia la pregunta.")
    else:
        print(answer.text)
    if answer.cited:
        print("\nFuentes:")
        for n in answer.cited:
            print(f"  [{n}] {answer.hits[n - 1].chunk.source}")
    else:
        print("\nAviso: la respuesta no cita ninguna fuente.")
    if answer.invalid:
        print(f"Aviso: el modelo inventó estas citas: {answer.invalid}")


def index(args: argparse.Namespace) -> None:
    docs = load_documents(args.folder)
    begin = time.perf_counter()
    if store_name() == "postgres":
        from .postgres import PostgresStore

        store = PostgresStore()
        print(f"{len(docs)} archivos. Actualizando PostgreSQL...", flush=True)
        stats = store.sync(docs, E5Embedder())
        print(f"{stats.updated} archivos actualizados ({stats.embedded} fragmentos), "
              f"{stats.unchanged} sin cambios, {stats.removed} retirados")
    else:
        chunks = chunk_documents(docs)
        print(f"{len(docs)} archivos, {len(chunks)} fragmentos. Calculando embeddings...", flush=True)
        VectorIndex.build(chunks, E5Embedder()).save(args.data)
    print(f"Listo en {time.perf_counter() - begin:.1f} s")


def compare(args: argparse.Namespace, store, lc=None) -> None:
    cases, impossible = split_valid(load_cases(args.file, args.split), store.has)
    for case in impossible:
        print(f"Mal definida, no se cuenta: «{case.question}» (ningún fragmento de {case.path} "
              f"contiene «{case.contains}»)")
    if not cases:
        raise ValueError("Ninguna pregunta corresponde al corpus indexado")
    embedder = E5Embedder()
    embedder.query("calentar")  # la primera llamada es más lenta y falsearía el tiempo
    modes = [args.mode] if args.mode else list(store.modes)
    variants = [(mode, mode, None) for mode in modes]
    if args.rerank:
        reranker = CrossEncoderReranker()
        variants.append((f"{modes[-1]}+rerank", modes[-1], reranker))

    def search(question: str, mode: str, reranker) -> list:
        def find(q: str) -> list:
            return retrieve(store, q, embedder, args.k, mode, reranker, args.pool)

        hits = lc.search(question, find) if lc else find(question)
        return hits if args.budget is None else fit_budget(hits, args.budget)

    results = [evaluate(name, cases, lambda q: search(q, mode, reranker)) for name, mode, reranker in variants]
    print(f"Conjunto «{args.split}», {len(cases)} preguntas\n\n{report(cases, results, args.k)}")


def evaluate_answers(args: argparse.Namespace, store, llm, lc=None) -> None:
    cases = load_answer_cases(args.file, args.split)
    mode = args.mode or store.modes[-1]

    def measure(question: str, hits: list) -> dict:
        if isinstance(llm, OllamaLLM):
            llm.unload()  # entre preguntas, no entre una respuesta y su reintento
        return answer_one(question, hits, llm, lc.ask if lc else ask)

    settings = {"llm": type(llm).__name__, "model": llm.model, "corpus": store.fingerprint(), "mode": mode,
                "rerank": args.pool if args.rerank else 0, "k": args.k, "budget": args.budget}
    if lc:  # en native no se añade nada, para seguir usando las evaluaciones ya guardadas
        settings |= {"pipeline": args.pipeline, "langchain": lc.VERSION}
    file = results_file(args.data / "respuestas", settings)
    done = read_results(file)
    pending = [c for c in cases if c.question not in done]
    print(f"{len(cases) - len(pending)} respuestas ya hechas, {len(pending)} pendientes. Se guardan en {file}")
    if pending:
        # Primero todas las búsquedas y luego el LLM, para no tener los tres modelos en la RAM.
        embedder = E5Embedder()
        reranker = CrossEncoderReranker() if args.rerank else None
        found = [fit_budget(retrieve(store, c.question, embedder, args.k, mode, reranker, args.pool), args.budget)
                 for c in pending]
        del embedder, reranker
        for n, (case, hits) in enumerate(zip(pending, found), start=1):
            row = measure(case.question, hits)
            save_result(file, row)
            seconds = f"{row['usage']['read_seconds'] + row['usage']['write_seconds']:.0f} s" if row["usage"] else ""
            print(f"[{n}/{len(pending)}] {seconds:>6}  {case.question}", flush=True)
            if n == 1:
                first = row
        if first["usage"] and len(pending) > 1:  # ¿ha cambiado la velocidad del equipo durante la prueba?
            again = measure(pending[0].question, found[0])["usage"]
            print(f"Control: leer la primera pregunta tardó {first['usage']['read_seconds']:.0f} s al empezar "
                  f"y {again['read_seconds']:.0f} s al terminar")
    print("\n" + summary(cases, read_results(file)))


def evaluate_followups(args: argparse.Namespace, store, llm) -> None:
    cases = load_answer_cases(args.file, args.split, FollowUp)
    mode = args.mode or store.modes[-1]
    settings = {"llm": type(llm).__name__, "model": llm.model, "corpus": store.fingerprint(), "mode": mode,
                "rerank": args.pool if args.rerank else 0, "k": args.k, "budget": args.budget}
    folder = args.data / "respuestas"
    files = {"": results_file(folder, settings | {"followups": "sin memoria"}),
             "memoria": results_file(folder, settings | {"followups": memory_id(), "search": "alterna"})}
    pending = [(c, name) for c in cases for name, file in files.items() if c.question not in read_results(file)]
    print(f"{len(cases)} parejas, {len(pending)} respuestas pendientes")
    if pending:
        embedder = E5Embedder()
        reranker = CrossEncoderReranker() if args.rerank else None

        def find(question: str) -> list:
            return retrieve(store, question, embedder, args.k, mode, reranker, args.pool)

        found = [fit_budget(retrieve_follow_up(find, c.question, c.before if name else ""), args.budget)
                 for c, name in pending]
        embedder = reranker = None  # `find` aún los nombra: así se libera la RAM antes de usar el LLM
        for n, ((case, name), hits) in enumerate(zip(pending, found), start=1):
            memory = remember([Turn(case.before, case.reply)]) if name else ""
            if isinstance(llm, OllamaLLM):
                llm.unload()
            save_result(files[name], answer_one(case.question, hits, llm, partial(ask, memory=memory)))
            print(f"[{n}/{len(pending)}] {name or 'sin memoria':11} {case.question}", flush=True)
    print("\n" + compare_memory(cases, *(read_results(f) for f in files.values())))


def serve(args: argparse.Namespace) -> None:
    from . import launcher
    from .server import Engine, Server

    chat = args.command == "chat"
    if chat:
        os.environ["RAG_STORE"] = "postgres"  # las conversaciones ya lo necesitan, y busca mejor
        dll = launcher.prepare(ROOT)
    llm = make_llm()
    print("Cargando los modelos...", flush=True)
    embedder = E5Embedder()
    reranker = None if args.no_rerank else CrossEncoderReranker()
    embedder.query("calentar")
    api = None
    with Server(Engine(args.data, llm, embedder, reranker, args.pool), args.port) as server:
        try:
            if chat:
                api = launcher.start_api(ROOT, dll, args.port)
            print(f"Listo en {launcher.URL if chat else f'http://127.0.0.1:{args.port}'}. Ctrl+C para detenerlo.", flush=True)
            if chat and not args.no_browser:
                launcher.open_browser()
            server.serve_forever()
        except KeyboardInterrupt:
            print("Detenido")
        finally:
            if api:
                launcher.stop(api)


if __name__ == "__main__":
    sys.exit(main())
