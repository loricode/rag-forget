## 1. Medir mejor

- [x] 1.1 Escribir `evals/fase2.json` con 20 preguntas `dev` y 10 `test`, repartidas entre README, código y niveles; el autor redacta o revisa las 10 de `test`
- [x] 1.2 Añadir a `eval` la elección de conjunto y el aviso de preguntas mal definidas, con tests
- [x] 1.3 Medir la búsqueda de la fase 1 con `dev` y anotar la nueva línea base en el README

## 2. PostgreSQL y pgvector

- [x] 2.1 Crear `compose.yaml` con pgvector en `127.0.0.1:5433`, comprobación de salud y límite de memoria; verificar que arranca con una orden
- [x] 2.2 Crear el esquema de archivos y fragmentos con vector de 384 dimensiones y `tsvector` con palabras en `spanish` e identificadores enteros
- [x] 2.3 Separar la interfaz de almacenamiento y añadir la versión de PostgreSQL, elegida con `RAG_STORE`
- [x] 2.4 Probar con PostgreSQL real que la búsqueda vectorial devuelve lo mismo que NumPy; marcar estos tests para ejecutarlos aparte
- [x] 2.5 Probar el mensaje de error con la base de datos apagada

## 3. Indexación incremental

- [x] 3.1 Actualizar solo los archivos nuevos o modificados y retirar los eliminados, con tests que cuenten los embeddings calculados
- [x] 3.2 Sustituir cada archivo en una transacción y probar una interrupción a mitad de la escritura
- [x] 3.3 Rehacer el índice cuando cambien el modelo o el troceado, con su test

## 4. Búsqueda híbrida

- [x] 4.1 Añadir la búsqueda por palabras y probarla con `WATER_Y`, plurales y caracteres especiales
- [x] 4.2 Ejercicio del autor: escribir `rrf()` en `core/ejercicios/`, con tests ya preparados. Resuelto por Claude a petición del autor
- [x] 4.3 Integrar la fusión y la opción `--mode vector|text|hybrid` en `search`, `ask` y `eval`

## 5. Comparar y decidir

- [x] 5.1 Añadir la comparación de variantes con recall@k, MRR y tiempo medio
- [x] 5.2 Añadir el reranker opcional y comprobar que no se carga si está desactivado
- [x] 5.3 Elegir la configuración predeterminada usando solo `dev` y los umbrales del diseño
- [x] 5.4 Medir una vez con `test` y anotar el resultado en el README, mejore o no
- [x] 5.5 Actualizar en el README la instalación, el uso y los límites, y marcar la fase 2 como hecha
