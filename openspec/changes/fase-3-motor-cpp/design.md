## Context

Mediciones en el equipo de referencia (i5-13420H, mediana de 30 repeticiones):

| Parte | Tiempo |
|---|---|
| Embedding de la pregunta | 4,8 ms |
| PostgreSQL, modo `vector` (incluye el embedding) | 17 ms |
| PostgreSQL, modo `hybrid` (incluye el embedding) | 40 ms |
| NumPy exacto, 2116 vectores | 0,16 ms |
| NumPy exacto, 20 000 vectores | 1,0 ms |
| NumPy exacto, 100 000 vectores | 6,9 ms |
| NumPy exacto, 200 000 vectores | 15 ms |
| LLM | unos 14 s |

Los tamaños a partir de 20 000 usan vectores aleatorios. NumPy ya aprovecha SIMD a través de OpenBLAS y puede usar varios hilos: es un rival serio, no un punto de partida fácil.

La CPU admite AVX2 y no AVX-512. Visual Studio está instalado, pero sin las herramientas de C++. El `g++` 16.2 de MSYS2 sí funciona: se ha compilado un módulo de prueba con pybind11 3.1.0 que carga en el Python 3.12 del proyecto, lee un array de NumPy, usa AVX2 y convierte una excepción de C++ en `ValueError`.

## Goals / Non-Goals

**Goals:**

- Un motor pequeño, legible y comprobado contra NumPy.
- Saber con datos a partir de qué tamaño compensa HNSW y cuántos aciertos cuesta.

**Non-Goals:**

- Superar a bibliotecas maduras como hnswlib o FAISS.
- Acelerar las respuestas con el índice actual.

## Decisions

### 1. Módulo aparte y opcional

`engine/` es un paquete propio, `ragforge-engine`, con su CMake. Si no está instalado, todo funciona como ahora con NumPy. Integrarlo en `core/` obligaría a tener un compilador a cualquiera que quiera probar el proyecto.

Se compila con g++, CMake y Ninja, y enlaza de forma estática las bibliotecas de MSYS2 para que Python no dependa de sus DLL. La instalación se hace con pip y scikit-build-core. Si esa combinación falla en Windows, se compilará directamente con CMake; por eso es lo primero que se comprueba.

### 2. Tres motores y una sola interfaz

`RAG_ENGINE` admite `numpy` (predeterminado), `exact` y `hnsw`. Solo afecta al índice en archivos: PostgreSQL hace su propia búsqueda. Si se pide un motor de C++ que no está instalado, se muestra un error con la orden para instalarlo, sin cambiar a NumPy en silencio.

### 3. Producto punto: primero sin SIMD y después con AVX2

Los vectores miden 1, así que el coseno es el producto punto. La versión sencilla sirve para entender, para comprobar la de AVX2 y para procesadores que no la admiten. La elección se hace al arrancar según la CPU, de modo que el módulo nunca ejecuta una instrucción no disponible.

Los resultados pueden diferir de NumPy en los últimos decimales porque se suma en otro orden. Las pruebas comparan las puntuaciones con una tolerancia de 1e-5, no bit a bit.

### 4. HNSW desde cero

Es un grafo por capas: se entra por arriba, donde hay pocos nodos, y se baja acercándose a la pregunta. Se parte de los valores habituales de hnswlib (`M = 16`, `ef_construction = 200`) y se mide con varios `ef` de búsqueda, que es lo que equilibra aciertos y velocidad.

La semilla es fija: con los mismos vectores, en el mismo orden, sale el mismo grafo y las mediciones se pueden repetir.

### 5. El grafo se guarda y se valida

Construirlo cuesta mucho más que buscar, así que se guarda junto al índice. El archivo lleva versión, dimensión, número de vectores y una huella de estos. Si no corresponde al índice actual, se reconstruye y se avisa. Si está dañado, se rechaza con un error: un enlace fuera de rango en C++ leería memoria ajena. Por eso todos los enlaces se comprueban al cargar.

### 6. Medir con vectores reales

Los vectores aleatorios son un mal examen para HNSW: todos quedan casi a la misma distancia y los aciertos no representan un caso real. Se usarán 20 000 fragmentos reales de la biblioteca estándar de Python, que ya está en el equipo, es pública y ocupa 12 MB. Sus embeddings se calculan una vez, en unos 10 minutos según lo que tarda el índice actual, y quedan en `data/`. Los aleatorios solo se usarán para medir la velocidad de la búsqueda exacta con 100 000.

Se comparan NumPy, `exact` y `hnsw`, todos con un hilo, con 200 preguntas que no están en el índice. NumPy se mide también con sus hilos normales, que es como se usa de verdad.

### 7. Criterios de aceptación

1. **Exacto:** devuelve los mismos 10 resultados que NumPy en las 200 preguntas, salvo empates.
2. **AVX2:** al menos 3 veces más rápido que la versión sin SIMD, con 20 000 vectores.
3. **HNSW:** con 20 000 vectores reales, al menos un 95 % de aciertos en los 10 primeros respecto a la búsqueda exacta y 5 veces más rápido que `exact`.
4. **Preguntas `dev`:** `hnsw` encuentra los mismos fragmentos correctos que NumPy en modo `vector`.

Si alguno no se cumple, se documenta con la causa. No se exige ganar a NumPy en la búsqueda exacta.

NumPy seguirá siendo el predeterminado aunque se cumplan todos: con 2116 fragmentos la diferencia no se nota y no requiere compilar.

## Risks / Trade-offs

- [Errores de memoria en C++] → Validar tamaños en la frontera con Python, y pasar las pruebas de C++ con comprobaciones de límites activadas. Los *sanitizers* de g++ no están disponibles en MSYS2; se intentará con el `clang++` instalado.
- [Scikit-build-core puede no llevarse bien con MSYS2] → Primera tarea, con una alternativa prevista.
- [Una medición de microsegundos es fácil de falsear] → Calentamiento, mediana y percentil 95, repetición de un control al principio y al final, y nada pesado a la vez.
- [El proyecto crece en complejidad] → Es opcional, y los tests rápidos del motor se omiten con un aviso si no está compilado.
- [Python espera mientras C++ trabaja] → El motor libera el GIL durante la búsqueda y la construcción.

## Migration Plan

No hay migración. Para volver atrás basta con quitar `RAG_ENGINE`; el archivo del grafo se puede borrar y se regenera.
