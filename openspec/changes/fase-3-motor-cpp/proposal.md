## Why

> **Aplazada el 31-12-2026 por decisión del autor.** El producto no la necesita con el índice actual y ninguna otra fase depende de ella. La propuesta queda lista para retomarla como aprendizaje.

La fase 3 construye desde cero la pieza que hasta ahora hacían NumPy y pgvector: encontrar los vectores más parecidos. El objetivo es entender y poder demostrar cómo funciona un motor vectorial: instrucciones SIMD, búsqueda aproximada con HNSW y conexión de C++ con Python.

No hará que las respuestas lleguen antes. Con el índice actual (2116 fragmentos), NumPy tarda 0,16 ms en comparar todos los vectores, y redactar la respuesta, unos 14 segundos. La ventaja de HNSW aparece con muchos más fragmentos: NumPy necesita 1 ms con 20 000 y 15 ms con 200 000, y ese tiempo crece al ritmo del índice.

## What Changes

- Crear `engine/`, un módulo de C++17 que se instala aparte y se usa desde Python con pybind11.
- Añadir búsqueda exacta con AVX2 y una versión sin SIMD para otros procesadores.
- Añadir búsqueda aproximada con HNSW, que se guarda en disco junto al índice en archivos.
- Permitir elegir el motor con `RAG_ENGINE`. NumPy sigue siendo el predeterminado y el proyecto funciona sin compilar nada.
- Añadir una medición reproducible de velocidad y aciertos frente a NumPy, y publicar el resultado, sea bueno o malo.

Fuera de alcance: búsqueda por palabras y reranker en C++; borrar o actualizar vectores sueltos (el índice en archivos ya se reconstruye entero); varios hilos, vectores comprimidos y GPU; paquetes compilados para otros sistemas; sustituir a PostgreSQL. LangChain llega en la fase 4, el agente en la 5 y la API en la 6.

## Capabilities

### New Capabilities

- `vector-engine`: motor de búsqueda vectorial en C++, exacto y aproximado, intercambiable con NumPy.

### Modified Capabilities

Ninguna.

## Impact

- Código: carpeta nueva `engine/`, `index.py` y la línea de comandos.
- Dependencias: pybind11 y scikit-build-core, solo para compilar. Hacen falta CMake, Ninja y un compilador de C++17; los tres ya están en el equipo con MSYS2.
- Datos: un archivo más en `data/` si se usa HNSW. No hay que volver a calcular embeddings.
- Uso: nada cambia si no se define `RAG_ENGINE`.
