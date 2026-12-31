## Why

La búsqueda de la fase 1 solo encuentra el fragmento correcto en 6 de 10 preguntas (recall@6 = 0,60; MRR = 0,42). Falla incluso con palabras que aparecen en el texto, como «vida» o «jugadores», porque solo compara significados. Además, 10 preguntas son pocas para saber si un cambio mejora algo, y cada indexación recalcula todo.

## What Changes

- Ampliar la evaluación a 30 preguntas: 20 para ajustar y 10 reservadas para comprobar el resultado final.
- Guardar fragmentos y vectores en PostgreSQL con pgvector, manteniendo el índice en archivos como alternativa sin Docker.
- Añadir búsqueda por palabras y combinarla con la vectorial (búsqueda híbrida).
- Probar un reranker local y activarlo por defecto solo si la mejora compensa la espera.
- Indexar solo los archivos nuevos o modificados y retirar los eliminados.
- Comparar todas las variantes con una sola orden.

Fuera de alcance: índice HNSW y motor propio en C++ (fase 3), LangChain (fase 4), agentes (fase 5), API, web y varios usuarios (fase 6).

## Capabilities

### New Capabilities

- `vector-storage`: persistencia del índice en PostgreSQL y actualización incremental.
- `hybrid-search`: búsqueda por palabras, fusión con la vectorial y reordenación opcional.

### Modified Capabilities

- `retrieval-evaluation`: conjuntos de ajuste y de comprobación, y comparación de variantes.

## Impact

- Código: `core/ragforge/` (almacenamiento, búsqueda, evaluación y línea de comandos).
- Dependencias nuevas: `psycopg` y la imagen Docker `pgvector/pgvector`.
- Recursos: un contenedor local y, si se prueba el reranker, un modelo de unos 0,6 GB.
- Datos: el texto del corpus pasa a estar también en un volumen local de Docker.
