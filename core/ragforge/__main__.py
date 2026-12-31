"""Línea de comandos: python -m ragforge index|search|ask|eval"""
import argparse
import sys
import time
from pathlib import Path

from .chunker import chunk_documents
from .embedder import E5Embedder
from .evaluate import evaluate, load_cases, report, split_valid
from .index import VectorIndex
from .llm import LLMError, make_llm
from .loader import load_documents
from .rag import ask
from .search import (MODES, RERANK_POOL, CrossEncoderReranker, open_store, retrieve,
                     store_name)

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    # En Windows la salida redirigida no usa UTF-8 y las tildes saldrían rotas.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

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
        p.add_argument("-k", type=int, default=6, help="cuántos fragmentos usar")
    p = commands.add_parser("eval", help="comparar la calidad de los modos de búsqueda")
    p.add_argument("file", type=Path, nargs="?", default=ROOT / "evals" / "fase2.json")
    p.add_argument("--split", choices=("dev", "test"), default="dev", help="test: solo al cerrar una fase")
    p.add_argument("--mode", choices=MODES, help="medir un solo modo")
    p.add_argument("--rerank", action="store_true", help="medir también con el reranker")
    p.add_argument("--pool", type=int, default=RERANK_POOL, help="cuántos relee --rerank")
    p.add_argument("-k", type=int, default=6)
    args = parser.parse_args()

    try:
        run(args)
    except (LLMError, OSError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


def run(args: argparse.Namespace) -> None:
    if args.command == "index":
        index(args)
        return
    llm = make_llm() if args.command == "ask" else None  # lo primero: si está mal configurado, avisa ya
    store = open_store(args.data)
    if args.command == "eval":
        compare(args, store)
        return

    mode = args.mode or store.modes[-1]
    reranker = CrossEncoderReranker() if args.rerank else None
    hits = retrieve(store, args.question, E5Embedder(), args.k, mode, reranker, args.pool)
    if args.command == "search":
        for n, hit in enumerate(hits, start=1):
            preview = " ".join(hit.chunk.text.split())[:160]
            print(f"[{n}] {hit.score:.3f}  {hit.chunk.source}\n      {preview}")
        return
    answer = ask(args.question, hits, llm)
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


def compare(args: argparse.Namespace, store) -> None:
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
    results = [evaluate(name, cases, lambda q: retrieve(store, q, embedder, args.k, mode, reranker, args.pool))
               for name, mode, reranker in variants]
    print(f"Conjunto «{args.split}», {len(cases)} preguntas\n\n{report(cases, results, args.k)}")


if __name__ == "__main__":
    sys.exit(main())
