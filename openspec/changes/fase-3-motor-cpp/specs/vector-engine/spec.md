## ADDED Requirements

### Requirement: Motor seleccionable
El sistema MUST permitir elegir con `RAG_ENGINE` el motor de búsqueda del índice en archivos: `numpy`, `exact` o `hnsw`. MUST usar `numpy` si no se indica ninguno y MUST funcionar sin el módulo de C++ en ese caso.

#### Scenario: Sin configurar
- **WHEN** no se define `RAG_ENGINE` y el módulo de C++ no está instalado
- **THEN** la búsqueda funciona con NumPy

#### Scenario: Módulo no instalado
- **WHEN** se elige `hnsw` y el módulo de C++ no está instalado
- **THEN** el sistema muestra la orden para instalarlo y no usa otro motor en silencio

#### Scenario: Motor desconocido
- **WHEN** `RAG_ENGINE` contiene un valor no admitido
- **THEN** el sistema muestra las opciones válidas

### Requirement: Búsqueda exacta
El motor `exact` MUST devolver los `k` vectores con mayor producto punto, de mayor a menor. Los empates MUST resolverse por el índice menor.

#### Scenario: Mismo resultado que NumPy
- **WHEN** se hace la misma búsqueda con `numpy` y con `exact`
- **THEN** devuelven los mismos fragmentos, salvo empates, con puntuaciones que difieren como mucho en 1e-5

#### Scenario: Con y sin SIMD
- **WHEN** se calcula el producto punto de vectores de 1 a 400 dimensiones con las dos versiones
- **THEN** los resultados difieren como mucho en 1e-5, también si la dimensión no es múltiplo de 8

#### Scenario: Procesador sin AVX2
- **WHEN** la CPU no admite AVX2
- **THEN** el motor usa la versión sin SIMD y no falla

#### Scenario: Más resultados que vectores
- **WHEN** se piden 10 resultados y hay 3 vectores
- **THEN** devuelve los 3

### Requirement: Búsqueda aproximada
El motor `hnsw` MUST buscar en un grafo HNSW con parámetros `M`, `ef_construction` y `ef` configurables. Con los mismos vectores, orden, parámetros y semilla MUST construir el mismo grafo.

#### Scenario: Aciertos frente a la búsqueda exacta
- **WHEN** se buscan los 10 primeros en un conjunto de prueba fijo de 2000 vectores
- **THEN** al menos el 95 % coincide con los de la búsqueda exacta

#### Scenario: Construcción repetible
- **WHEN** se construye dos veces con los mismos datos y semilla
- **THEN** las dos búsquedas devuelven lo mismo

#### Scenario: Vectores repetidos
- **WHEN** varios vectores son idénticos
- **THEN** la construcción termina y la búsqueda no devuelve dos veces el mismo índice

#### Scenario: Un solo vector
- **WHEN** el índice contiene un vector
- **THEN** la búsqueda lo devuelve

### Requirement: Entradas no válidas
El motor MUST comprobar los datos que recibe de Python antes de usarlos y MUST informar de los errores como excepciones de Python, sin cerrar el proceso.

#### Scenario: Dimensión distinta
- **WHEN** la pregunta tiene una dimensión diferente de la del índice
- **THEN** se lanza `ValueError` con las dos dimensiones

#### Scenario: Valores no numéricos
- **WHEN** algún vector contiene `NaN` o infinito
- **THEN** se lanza `ValueError`

#### Scenario: Índice vacío o k no válido
- **WHEN** se construye sin vectores o se busca con `k` menor que 1
- **THEN** se lanza `ValueError`

### Requirement: Grafo guardado
El sistema MUST guardar el grafo HNSW junto al índice en archivos y reutilizarlo mientras corresponda a los mismos vectores y parámetros.

#### Scenario: Reutilización
- **WHEN** se busca dos veces sin volver a indexar
- **THEN** el grafo solo se construye la primera vez

#### Scenario: Índice modificado
- **WHEN** se vuelve a indexar y cambian los vectores
- **THEN** el grafo anterior no se usa: se reconstruye y se avisa

#### Scenario: Archivo dañado
- **WHEN** el archivo del grafo está incompleto o contiene un enlace a un nodo que no existe
- **THEN** se rechaza con un error que indica qué archivo borrar, y el proceso no se cierra

#### Scenario: Interrupción al guardar
- **WHEN** el proceso se interrumpe mientras guarda el grafo
- **THEN** no queda un archivo a medias con el nombre definitivo

### Requirement: Medición reproducible
El sistema MUST incluir una orden que compare los motores con los mismos vectores y preguntas, e informe de la mediana, el percentil 95, los aciertos respecto a la búsqueda exacta y el tiempo de construcción.

#### Scenario: Comparación
- **WHEN** se ejecuta la medición con un conjunto pequeño
- **THEN** muestra una fila por motor y, para `hnsw`, una por cada valor de `ef`

#### Scenario: Equipo ocupado
- **WHEN** el control del principio y el del final difieren más de un 20 %
- **THEN** la medición avisa de que los tiempos no son fiables
