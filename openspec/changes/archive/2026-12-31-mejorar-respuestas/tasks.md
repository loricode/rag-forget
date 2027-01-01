## 1. Ampliar la evaluación

- [x] 1.1 Añadir `split` a las preguntas y `--split` a `answers`, con tests de los dos escenarios de la spec
- [x] 1.2 Escribir 8 preguntas `dev` y 12 `test` con el reparto del diseño, y comprobar cada una contra el corpus
- [x] 1.3 El autor revisa y aprueba las 12 preguntas `test`
- [x] 1.4 Calcular la clave de los resultados con el prompt completo, con un test que cambie solo el formato
- [x] 1.5 Añadir al resumen las respuestas vacías y las contradictorias, con tests
- [x] 1.6 Medir la base en `dev`, revisar a mano los fallos y anotar el resultado

## 2. Respuestas vacías

- [x] 2.1 Ejercicio del autor: escribir `is_empty_answer()` en `core/ejercicios/` (enunciado y tests preparados), que distinga «5 [3]» de «[5][1].». Resuelto por Claude a petición del autor
- [x] 2.2 Añadir el reintento y el aviso a `ask`, con tests de los seis escenarios usando un LLM simulado
- [x] 2.3 Descargar el modelo de la memoria entre preguntas, pero no antes de un reintento, y comprobar con Ollama cuánto cuesta reintentar
- [x] 2.4 Medir la base con reintento en `dev` y anotar cuántas respuestas vacías quedan

## 3. Variantes del prompt

- [x] 3.1 Medir «frase primero» y conservarla o descartarla según el diseño
- [x] 3.2 Medir «premisas falsas» y conservarla o descartarla
- [x] 3.3 Medir «responder o negar» y conservarla o descartarla
- [x] 3.4 Medir el orden de los fragmentos y conservarlo o descartarlo
- [x] 3.5 Aplicar los cuatro criterios y dejar en `rag.py` el prompt que corresponda

## 4. Otro modelo (solo si quedan menos de 18 correctas de 24)

- [x] 4.1 Proponer un candidato con su tamaño y licencia, y pedir permiso al autor para descargarlo; si no hace falta, anotarlo y cerrar este grupo
- [x] 4.2 Medirlo en `dev` y aplicar los criterios; si no los cumple, proponer borrarlo

## 5. Cierre

- [x] 5.1 Medir `test` una vez con la configuración inicial y con la elegida, y anotar el resultado en el README, mejore o no
- [x] 5.2 Pasar todos los tests y `openspec validate --all --strict`
