## 1. Preparar la evaluación

- [x] 1.1 Añadir al resumen los aciertos claros y el tiempo máximo, con tests; volver a puntuar las evaluaciones guardadas de `native`
- [x] 1.2 Escribir 12 preguntas `test` nuevas (4 con respuesta, 4 ausentes y 4 con premisa falsa), pasar las 12 anteriores a otro grupo y comprobarlas contra el corpus
- [x] 1.3 El autor revisa y aprueba las 12 preguntas

## 2. Agente básico

- [x] 2.1 Añadir las dependencias opcionales `core[agent]` e instalarlas; los tests actuales siguen pasando
- [x] 2.2 Ejercicio del autor: escribir `next_step()` en `core/ejercicios/` (enunciado y tests preparados), la función que decide el siguiente paso según la respuesta, los intentos y el tiempo
- [x] 2.3 Construir el grafo `agent` y conectarlo a `ask` y `answers`, con tests de búsqueda obligatoria, segundo intento y límites con un modelo simulado
- [x] 2.4 Mostrar el recorrido con `--debug`, y ampliar el test de LangSmith al agente

## 3. Medir el agente básico

- [x] 3.1 Evaluar `agent` en `dev` con una redacción del segundo intento y, si hace falta, una segunda como máximo
- [x] 3.2 Revisar a mano todas las respuestas cambiadas y aplicar los criterios del diseño

## 4. Variante con herramientas

- [x] 4.1 Añadir `buscar` y `leer_archivo`, con tests de archivo no indexado, contraseña enmascarada y petición mal formada
- [ ] 4.2 Evaluar `agent-tools` en `dev` y conservarla o retirarla según el diseño

## 5. Decidir y cerrar

- [x] 5.1 Medir `test` una vez con `native` y con la variante elegida; si ninguna cumple en `dev`, no gastar las preguntas y anotarlo
- [x] 5.2 Decidir la versión predeterminada con los criterios y documentar en el README el resultado, mejore o no
- [x] 5.3 Pasar todos los tests, con y sin LangGraph instalado, y `openspec validate --all --strict`
