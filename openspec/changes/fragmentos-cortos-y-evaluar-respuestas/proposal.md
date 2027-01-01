## Why

En la primera prueba con un LLM real (`gemma3:4b` en CPU, 6 fragmentos) el asistente acertó 5 de 6 preguntas, pero tardó entre 98 y 136 segundos en cada una (al repetirlo sin otra carga en el equipo fueron unos 33). En el fallo, la búsqueda había puesto primero el fragmento correcto: el modelo no vio «Erizo: solo girando» entre unos 3800 tokens, y con ese único fragmento sí respondió. Casi todo el tiempo se va en leer los fragmentos.

Además, solo medimos la búsqueda. Sin una evaluación fija de las respuestas no se puede saber si un cambio las mejora.

## What Changes

- Añadir una evaluación de respuestas con preguntas fijas: aciertos, citas correctas, reconocimiento de lo que no está en los documentos y tiempo.
- Medir con ella la situación actual antes de cambiar nada.
- Permitir configurar el tamaño de los fragmentos y comparar varios tamaños con la misma cantidad de texto entregada al LLM.
- Limitar por tamaño, y no solo por número, el texto que recibe el LLM.
- Adoptar otro tamaño predeterminado solo si cumple los criterios del diseño.
- Añadir preguntas de comprobación nuevas, porque las de la fase 2 ya se han visto.

Fuera de alcance: verificar que cada cita respalda la frase que la usa y ampliar el fragmento encontrado con sus vecinos (se valorarán con los resultados), respuestas en streaming y modelo siempre cargado (fase 6), motor en C++ (fase 3).

## Capabilities

### New Capabilities

- `answer-evaluation`: evaluación reproducible de las respuestas del LLM, sin usar otro LLM como juez.

### Modified Capabilities

- `corpus-indexing`: tamaño de fragmento configurable.
- `question-answering`: límite del texto entregado al LLM.
- `retrieval-evaluation`: comparación a igual cantidad de texto y nuevo conjunto de comprobación.

## Impact

- Código: `chunker.py`, `postgres.py`, `rag.py`, `llm.py`, un módulo nuevo de evaluación de respuestas y la línea de comandos.
- Datos: `evals/respuestas.json` y nuevas preguntas de búsqueda.
- Uso: si cambia el tamaño predeterminado, hay que volver a indexar una vez.
- Tiempo: evaluar las respuestas tardará varios minutos por variante en el equipo de referencia.
