## Why

Con los fragmentos de 400 caracteres la búsqueda ya no falla en la evaluación de respuestas, pero `gemma3:4b` solo acierta 11 de 16. De los 5 fallos, 4 son de lectura (el fragmento correcto llegó y no se aprovechó) y 1 es una invención. Los problemas observados son:

- **Respuestas vacías:** solo citas, como «[5][1]». Hay una en cada una de las tres evaluaciones guardadas.
- **Respuestas contradictorias:** «No lo encuentro» seguido del dato correcto y su cita.
- **Premisas falsas sin corregir:** a «¿Unity o Unreal?» contesta que no lo encuentra, con raylib en el primer fragmento.
- **Confusión de temas:** ante una pregunta sobre descargas del juego, habla de la descarga de bibliotecas.

Con 16 preguntas ya vistas tampoco se puede distinguir una mejora pequeña del azar.

## What Changes

- Ampliar la evaluación: las 16 preguntas pasan a `dev`, que crece hasta 24, y se añaden 12 de comprobación (`test`) que aprueba el autor.
- Identificar los resultados guardados por el prompt completo. Ahora solo cuentan las instrucciones: un cambio en la forma de presentar los fragmentos reutilizaría respuestas antiguas.
- Detectar las respuestas vacías, pedir una sola vez una frase completa y avisar si sigue vacía.
- Contar en el resumen las respuestas vacías y las contradictorias.
- Comparar variantes del prompt, un cambio cada vez, y adoptar el resultado solo si cumple los criterios del diseño.
- Si el prompt no basta, comparar otro modelo local que quepa en el equipo. La descarga necesita el visto bueno del autor.

Fuera de alcance: verificar que cada cita respalda su frase y ampliar los fragmentos con sus vecinos (se valorarán con los resultados), motor en C++ (fase 3), corregir la respuesta en varios pasos con un agente (fase 5), respuestas en streaming y modelo siempre cargado (fase 6).

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `question-answering`: reintento y aviso ante respuestas vacías.
- `answer-evaluation`: preguntas `dev` y `test`, identificación por el prompt completo y recuento de respuestas vacías y contradictorias.

## Impact

- Código: `rag.py`, `answers.py`, `llm.py` y la línea de comandos. No cambia el índice ni hay que reindexar.
- Datos: `evals/respuestas.json` crece de 16 a 36 preguntas. Las evaluaciones guardadas dejan de reutilizarse.
- Tiempo: unos 5 minutos de LLM por variante (24 preguntas a unos 13 segundos), más la búsqueda.
- Disco: solo si se prueba otro modelo, unos 3 GB. Quedan 24 GB libres.
- Depende de `fragmentos-cortos-y-evaluar-respuestas`, que debe archivarse antes que este cambio porque crea `answer-evaluation`.
