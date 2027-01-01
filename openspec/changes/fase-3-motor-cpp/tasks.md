## 1. Preparar la compilación

- [ ] 1.1 Crear `engine/` con CMake, pybind11 y scikit-build-core; `pip install ./engine` deja un módulo que Python puede importar con MSYS2 fuera del PATH
- [ ] 1.2 Validar la entrada desde Python (dimensión, `NaN`, vacío, `k`), con tests de los tres escenarios de la spec
- [ ] 1.3 Omitir los tests del motor con un aviso si no está instalado, y comprobar que los actuales siguen pasando sin él

## 2. Búsqueda exacta

- [ ] 2.1 Producto punto sin SIMD y con AVX2, con elección según la CPU; tests con dimensiones de 1 a 400 y con AVX2 desactivado
- [ ] 2.2 Seleccionar los `k` mejores sin ordenar todos, con tests contra NumPy, empates incluidos
- [ ] 2.3 Conectar `RAG_ENGINE` con `VectorIndex`, con tests de motor ausente y desconocido

## 3. HNSW

- [ ] 3.1 Ejercicio del autor: escribir `greedy_search()` en `core/ejercicios/` (enunciado y tests preparados), el paso de HNSW que avanza al vecino más parecido hasta que ninguno mejora
- [ ] 3.2 Construir el grafo por capas y buscar en él, con tests de los cuatro escenarios de la spec
- [ ] 3.3 Guardar y cargar el grafo con validación completa, con tests de archivo cortado, enlace fuera de rango e interrupción
- [ ] 3.4 Pasar las pruebas con comprobaciones de límites y, si `clang++` lo permite, con *sanitizers*; anotar cuáles se han podido usar

## 4. Medir y decidir

- [ ] 4.1 Escribir la orden de medición con control de estabilidad, con un test sobre un conjunto pequeño
- [ ] 4.2 Calcular una vez los embeddings de 20 000 fragmentos de la biblioteca estándar de Python y guardarlos en `data/`
- [ ] 4.3 Medir NumPy, `exact` y `hnsw` con varios `ef`, y comparar con los cuatro criterios del diseño
- [ ] 4.4 Comprobar con las preguntas `dev` que `hnsw` encuentra lo mismo que NumPy

## 5. Cierre

- [ ] 5.1 Documentar en el README la instalación, los resultados y cuándo compensa cada motor, se cumplan o no los criterios
- [ ] 5.2 Pasar todos los tests, con y sin el motor instalado, y `openspec validate --all --strict`
