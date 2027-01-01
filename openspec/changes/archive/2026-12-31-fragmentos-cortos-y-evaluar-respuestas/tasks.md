## 1. Evaluar las respuestas

- [x] 1.1 Escribir `evals/respuestas.json` con 16 preguntas: 10 con respuesta, 4 ausentes y 2 con premisa falsa; comprobar cada una contra el corpus
- [x] 1.2 Ejercicio del autor: escribir `is_correct()` en `core/ejercicios/` (enunciado y tests ya preparados) que incluyan `5` frente a `15`. Resuelto por Claude a petición del autor
- [x] 1.3 Añadir la corrección con reglas y la clasificación de fallos, con tests sin LLM
- [x] 1.4 Obtener de Ollama los tokens y tiempos de lectura y escritura, sin reutilizar la lectura anterior
- [x] 1.5 Guardar cada respuesta en `data/`, reanudar una evaluación interrumpida y probarlo con un LLM simulado que falle a mitad
- [x] 1.6 Medir la configuración actual, revisar a mano los fallos y anotar la línea base en el README

## 2. Tamaño y presupuesto configurables

- [x] 2.1 Permitir configurar el tamaño de fragmento con `RAG_CHUNK_CHARS`, con tests de valores no válidos y de reindexación
- [x] 2.2 Limitar el texto entregado al LLM con `--budget`, con tests de los tres escenarios de la spec
- [x] 2.3 Añadir el presupuesto a `eval`

## 3. Comparar y decidir

- [x] 3.1 Escribir 10 preguntas de búsqueda de comprobación nuevas, retirar las de la fase 2 a `dev`; aprobadas por el autor
- [x] 3.2 Medir la búsqueda con fragmentos de 400, 600, 800 y 1200 y presupuestos de 2400, 3600 y 7200, con y sin reranker
- [x] 3.3 Evaluar las respuestas de las dos mejores combinaciones y compararlas con la línea base
- [x] 3.4 Aplicar los tres criterios del diseño y cambiar los valores predeterminados solo si se cumplen
- [x] 3.5 Medir una vez con las preguntas de comprobación nuevas y anotar el resultado en el README, mejore o no
