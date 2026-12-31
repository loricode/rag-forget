"""Paso 3: convertir texto en vectores. Textos de significado parecido -> vectores cercanos.

Usa multilingual-e5-small en tu CPU (ONNX, sin PyTorch): entiende español, no cuesta nada
y tu código no sale del PC. La primera vez descarga unos 500 MB.
"""
from pathlib import Path
from typing import Protocol

import numpy as np

from .chunker import Chunk

MODEL = "intfloat/multilingual-e5-small"


class Embedder(Protocol):
    name: str

    def passages(self, chunks: list[Chunk]) -> np.ndarray: ...
    def query(self, text: str) -> np.ndarray: ...


def normalize(vectors: np.ndarray) -> np.ndarray:
    """Deja cada vector con longitud 1. Entonces el coseno es un simple producto punto."""
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.maximum(norms, 1e-12)


class E5Embedder:
    name = MODEL

    def __init__(self) -> None:
        # Import aquí dentro: tarda, y los tests no lo necesitan.
        from fastembed import TextEmbedding
        from fastembed.common.model_description import ModelSource, PoolingType

        if MODEL not in {m["model"] for m in TextEmbedding.list_supported_models()}:
            TextEmbedding.add_custom_model(
                model=MODEL, pooling=PoolingType.MEAN, normalization=True,
                sources=ModelSource(hf=MODEL), dim=384, model_file="onnx/model.onnx",
            )
        # Por defecto fastembed usa la carpeta temporal, y Windows la limpia: habría que descargarlo otra vez.
        self._model = TextEmbedding(MODEL, cache_dir=str(Path.home() / ".cache" / "ragforge"))

    def _embed(self, texts: list[str]) -> np.ndarray:
        # Lotes pequeños: cada lote se rellena hasta su texto más largo y eso gasta mucha RAM.
        return normalize(np.array(list(self._model.embed(texts, batch_size=16)), dtype=np.float32))

    # E5 se entrenó con estos prefijos; sin ellos busca peor. Olvidarlos es un error muy común.
    def passages(self, chunks: list[Chunk]) -> np.ndarray:
        # La ruta y el título dan contexto que el fragmento suelto no tiene.
        return self._embed([f"passage: {c.path} {c.heading}\n{c.text}" for c in chunks])

    def query(self, text: str) -> np.ndarray:
        return self._embed([f"query: {text}"])[0]
