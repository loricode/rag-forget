## Context

La fase 1 guarda 415 fragmentos en `vectors.npy` y `chunks.json`, y compara la pregunta con todos. A ese tamaño la velocidad no es un problema: lo que falla es la calidad. Reindexar cuesta alrededor de un minuto de CPU.

## Goals / Non-Goals

**Goals:**

- Superar la línea base en preguntas que no se usaron para ajustar.
- Saber cuánto aporta cada técnica por separado.
- Reindexar en segundos cuando cambian pocos archivos.

**Non-Goals:**

- Acelerar la búsqueda vectorial: con cientos de fragmentos no se notaría.
- Mejorar la redacción de las respuestas o evaluar al LLM.

## Decisions

### 1. Primero las preguntas, después los cambios

Se escriben las 30 preguntas y se mide la fase 1 con ellas antes de tocar la búsqueda. Las 20 de ajuste sirven para elegir parámetros; las 10 reservadas se miden al cerrar la fase. Si se eligiera mirando las 30, el resultado saldría inflado. Aun así, 10 preguntas detectan solo mejoras grandes, y así se contará.

### 2. PostgreSQL para vectores y palabras

Una sola base cubre pgvector y búsqueda de texto completo, y permite combinar ambas en SQL. Alternativas: Qdrant o Elasticsearch añaden otro servicio; SQLite no enseña la herramienta que se usa en producción.

La búsqueda vectorial es exacta, sin índice HNSW: a este tamaño es rápida y no pierde resultados. El índice en archivos se conserva y ambos cumplen la misma interfaz, así el proyecto sigue funcionando sin Docker.

### 3. Palabras, identificadores y BM25

Antes de guardar el texto se quitan tildes y símbolos y se separan los nombres compuestos (`stepBoss` → `step Boss`). La configuración `spanish` deja la raíz de cada palabra y descarta las vacías. Los identificadores (`WATER_Y`) se añaden además enteros al mismo `tsvector`, para que una coincidencia exacta pese más. Como la pregunta pasa por el mismo proceso, no puede contener operadores.

Las palabras se consultan unidas con OR, porque exigirlas todas dejaría sin resultados a casi cualquier pregunta natural. Con OR hace falta distinguir palabras raras de comunes y `ts_rank` no lo hace, así que se calcula BM25 en SQL. Recorre todos los fragmentos sin usar un índice GIN: a este tamaño tarda centésimas de segundo; con cientos de miles habría que filtrar antes con GIN o usar una extensión.

Se descartó la configuración `simple`, prevista al principio: guarda palabras como «de» o «la» y parte `WATER_Y` en dos.

### 4. Fusión por puestos (RRF)

La similitud coseno y la puntuación de texto tienen escalas distintas y no se pueden sumar. Reciprocal Rank Fusion solo usa el puesto: cada lista aporta `1 / (60 + puesto)`. No necesita entrenamiento y se escribe en pocas líneas, por lo que queda como ejercicio para el autor.

### 5. Reranker con condición

`BAAI/bge-reranker-v2-m3-int8` es multilingüe, ocupa 0,57 GB, tiene licencia Apache 2.0 y fastembed lo admite. Reordena los primeros resultados. Solo se activa por defecto si sube el MRR de ajuste al menos 0,05 y añade menos de 3 segundos por pregunta en este equipo. Se descarta `jina-reranker-v2-base-multilingual` por su licencia no comercial.

Resultado en `dev`: con 8 candidatos el MRR sube de 0,46 a 0,62 y añade 2,4 segundos de media; con 20 llega a 0,76, y el recall de 0,65 a 0,90, pero añade 6,1. Con 10 no mejora respecto a 8. Se releen 8 y `--pool` permite cambiarlo.

Los fragmentos se puntúan de uno en uno: es un 20 % más rápido que en lotes de 4 y la puntuación no depende de los vecinos. Una primera medición dio 38 segundos por pregunta con 20 candidatos; no se reprodujo al repetirla con el equipo sin otra carga.

Cumple las dos condiciones, pero sigue siendo opcional porque la línea de comandos carga el modelo en cada ejecución. Se revisará cuando haya un servicio que lo mantenga en memoria (fase 6).

### 6. Actualización por archivo en una transacción

Cada archivo guarda el hash de su texto ya enmascarado y la versión del troceado. Los embeddings se calculan antes de abrir la transacción; dentro se borran los fragmentos anteriores y se insertan los nuevos. Si el proceso se interrumpe, cada archivo queda en su versión anterior o en la nueva, nunca a medias, y la siguiente ejecución continúa.

Cambiar el modelo o el troceado obliga a rehacer el índice completo.

## Risks / Trade-offs

- [El corpus es privado y el repositorio es público] → Las preguntas solo contienen frases cortas; ni el índice ni el volumen se suben.
- [Memoria justa con Docker, embeddings y Ollama a la vez] → Limitar el contenedor a 512 MB y no cargar el reranker si está desactivado.
- [Puerto 5432 ocupado por otros proyectos] → Publicar en `127.0.0.1:5433`, configurable.
- [La búsqueda por palabras puede empeorar algunas preguntas] → Mostrar el puesto de cada pregunta en cada variante, no solo la media.

## Migration Plan

La búsqueda en archivos sigue siendo la predeterminada hasta que la variante con PostgreSQL esté medida. Para volver atrás basta con cambiar `RAG_STORE`; no se borra el índice de la fase 1.
