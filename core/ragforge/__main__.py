"""Línea de comandos: python -m ragforge index|search|ask|eval"""
import argparse
import sys
import time
from pathlib import Path

from .chunker import chunk_documents
from .embedder import E5Embedder
from .evaluate import evaluate, load_cases, mrr, recall
from .index import VectorIndex
from .llm import LLMError, make_llm
from .loader import load_documents
from .rag import ask

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    # En Windows la salida redirigida no usa UTF-8 y las tildes saldrían rotas.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(prog="ragforge", description="Pregunta a tu código y tus documentos")
    parser.add_argument("--data", type=Path, default=ROOT / "data", help="carpeta del índice")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("index", help="leer una carpeta y crear el índice")
    p.add_argument("folder", type=Path)
    for name, text in (("search", "ver qué fragmentos encuentra, sin LLM"), ("ask", "responder con citas")):
        p = commands.add_parser(name, help=text)
        p.add_argument("question")
        p.add_argument("-k", type=int, default=6, help="cuántos fragmentos usar")
    p = commands.add_parser("eval", help="medir la calidad de la búsqueda")
    p.add_argument("file", type=Path, nargs="?", default=ROOT / "evals" / "fase1.json")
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
        docs = load_documents(args.folder)
        chunks = chunk_documents(docs)
        print(f"{len(docs)} archivos, {len(chunks)} fragmentos. Calculando embeddings...", flush=True)
        embedder = E5Embedder()
        begin = time.perf_counter()
        VectorIndex.build(chunks, embedder).save(args.data)
        print(f"Listo en {time.perf_counter() - begin:.1f} s. Índice en {args.data}")
        return

    index = VectorIndex.load(args.data)
    if args.command == "search":
        for n, hit in enumerate(index.search(args.question, E5Embedder(), args.k), start=1):
            preview = " ".join(hit.chunk.text.split())[:160]
            print(f"[{n}] {hit.score:.3f}  {hit.chunk.source}\n      {preview}")
    elif args.command == "ask":
        llm = make_llm()  # antes que el embedder: si la configuración está mal, avisa ya
        answer = ask(args.question, index, E5Embedder(), llm, args.k)
        print(answer.text)
        if answer.cited:
            print("\nFuentes:")
            for n in answer.cited:
                print(f"  [{n}] {answer.hits[n - 1].chunk.source}")
        else:
            print("\nAviso: la respuesta no cita ninguna fuente.")
        if answer.invalid:
            print(f"Aviso: el modelo inventó estas citas: {answer.invalid}")
    elif args.command == "eval":
        cases = load_cases(args.file)
        ranks = evaluate(cases, index, E5Embedder(), args.k)
        for case, rank in zip(cases, ranks):
            print(f"{f'puesto {rank}' if rank else 'NO ESTÁ':9} {case.question}")
        print(f"\nrecall@{args.k} = {recall(ranks):.2f}   MRR = {mrr(ranks):.2f}   ({len(cases)} preguntas)")


if __name__ == "__main__":
    sys.exit(main())
