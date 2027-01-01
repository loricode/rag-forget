## 1. Preparar

- [x] 1.1 Añadir las dependencias opcionales `core[langchain]` e instalarlas; los tests actuales siguen pasando
- [x] 1.2 Añadir `--pipeline` con error claro si falta LangChain, y un test que compruebe que `native` no lo importa
- [x] 1.3 Bloquear LangSmith, con un test que active las dos variables y use un servidor local para comprobar que no recibe nada

## 2. Responder con LangChain

- [x] 2.1 Ejercicio del autor: escribir `Step` en `core/ejercicios/` (enunciado y tests preparados), una clase mínima que une pasos con `|` y los ejecuta con `invoke()`, para entender las cadenas de LangChain. Resuelto por Claude a petición del autor
- [x] 2.2 Adaptar la búsqueda propia a `BaseRetriever` y construir la cadena con prompt, modelo y citas
- [x] 2.3 Comprobar con tests la misma petición a Ollama, los fragmentos con llaves, el reintento y los errores del proveedor
- [x] 2.4 Añadir `--debug` para ver en la consola los pasos de la cadena

## 3. Versión básica

- [x] 3.1 Trocear con LangChain conservando archivo y líneas, con tests de líneas y secretos
- [x] 3.2 Buscar con el almacén en memoria y los embeddings actuales, con un test sin descargar modelos

## 4. Comparar

- [x] 4.1 Añadir `--pipeline` a `eval` y `answers`, con tests de resultados separados y de reutilización de los de `native`
- [x] 4.2 Medir la búsqueda de las versiones con las preguntas `dev`
- [x] 4.3 Evaluar las respuestas de `langchain` y `langchain-basic`, y revisar los fallos a mano
- [x] 4.4 Medir el tiempo añadido, el de importación, las líneas de código y los paquetes, y aplicar los tres criterios

## 5. Cierre

- [x] 5.1 Documentar en el README la comparación y cuándo compensa usar LangChain
- [x] 5.2 Pasar todos los tests, con y sin LangChain instalado, y `openspec validate --all --strict`
