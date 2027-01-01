## Context

El RAG propio tiene fragmentos de 400 caracteres, búsqueda híbrida en PostgreSQL, reranker y `ministral-3:3b`. Punto de partida, con 24 preguntas `dev`:

| Correctas | Citas correctas | Invenciones | Segundos del LLM |
|---|---|---|---|
| 19 | 13 de 14 | 0 | 14 |

La documentación actual de LangChain enseña RAG sobre todo con agentes. Aquí se usa su variante de dos pasos (buscar y después responder), que es la equivalente a la propia. Los agentes llegan en la fase 5.

## Goals / Non-Goals

**Goals:**

- Entender las piezas de LangChain relacionándolas con las ya escritas.
- Comparar de forma justa: mismas preguntas, modelo, prompt y cantidad de texto.

**Non-Goals:**

- Mejorar las respuestas o sustituir el RAG propio.

## Decisions

### 1. Dos versiones, porque responden a preguntas distintas

| `--pipeline` | Trocear y buscar | Responder | Qué enseña |
|---|---|---|---|
| `native` (predeterminada) | Propio | Propio | Referencia |
| `langchain` | Propio, adaptado a LangChain | LangChain | Cuánto cuesta el framework en sí |
| `langchain-basic` | LangChain | LangChain | Qué aportaron las fases 1 y 2 |

Con una sola versión no se sabría si una diferencia viene del framework o de una búsqueda distinta.

### 2. Equivalencias

| Propio | LangChain |
|---|---|
| `Chunk` | `Document` con archivo y líneas en los metadatos |
| `E5Embedder` | clase que cumple `Embeddings` |
| `retrieve()` + `fit_budget()` | `BaseRetriever` |
| `build_prompt()` y `SYSTEM` | `ChatPromptTemplate` |
| `OllamaLLM` | `ChatOllama` |
| `ask()` | cadena unida con el operador `\|` |
| `split_lines` / `chunker.py` | `RecursiveCharacterTextSplitter` |
| `VectorIndex` | `InMemoryVectorStore` |

El texto que recibe el modelo debe ser idéntico al propio, y se comprueba con un test. Las plantillas de LangChain interpretan las llaves `{}`, muy frecuentes en C++: los fragmentos se pasan como variables, nunca como parte de la plantilla.

La comprobación de citas y la detección de respuestas vacías reutilizan las funciones propias. LangChain no las ofrece.

### 3. Versión básica

Usa el troceador de LangChain con 400 caracteres y separadores por lenguaje (C++ y Markdown), el mismo modelo de embeddings y solo búsqueda por significado, sin reranker. El almacén en memoria se reconstruye en cada ejecución: guardar sus vectores en disco no aporta nada a la comparación, y tarda alrededor de un minuto.

El troceador trabaja con caracteres, no con líneas. Para citar `archivo:inicio-fin` se pide la posición inicial de cada trozo y se calculan las líneas.

### 4. LangSmith bloqueado

`langchain-core` instala `langsmith`, que envía preguntas, fragmentos y respuestas a la nube si `LANGSMITH_TRACING` está activada. El corpus es privado, así que el módulo desactiva el envío al arrancar, también con los nombres antiguos de la variable (`LANGCHAIN_TRACING_V2`), y un test comprueba con un servidor local que no llega ninguna petición.

Para ver los pasos intermedios se usará un registro propio en la consola con `--debug`.

### 5. Comparación

Se mide con `dev`: `eval` para la búsqueda y `answers` para las respuestas. No se escriben preguntas `test` nuevas porque no se va a elegir una configuración ni a cambiar la predeterminada; por eso los resultados solo describen estas 24 preguntas.

La versión y los números de versión de LangChain se añaden a la clave de los resultados, salvo en `native`: así se siguen usando las evaluaciones ya hechas.

También se cuentan las líneas de código que sustituye cada versión, los paquetes instalados y el tiempo de importación, que afecta a una herramienta de consola.

### 6. Criterios

1. `langchain` entrega los mismos fragmentos que `native` en las 24 preguntas y el mismo texto al modelo.
2. Sus respuestas correctas difieren en una como mucho.
3. El framework añade menos de 50 ms por pregunta, sin contar la búsqueda ni el modelo.

Si falla el 1, hay un error de adaptación que corregir. Si fallan el 2 o el 3, se investiga la causa y se documenta. A `langchain-basic` no se le exige nada: se publica lo que salga.

## Resultados en `dev`

Con 2400 caracteres de texto como máximo y `ministral-3:3b`:

| Versión | Búsqueda (30) | MRR | Correctas (24) | Citas correctas | Invenciones |
|---|---|---|---|---|---|
| `native` | 28 | 0,72 | 19 | 13 de 14 | 0 |
| `langchain` | 28 | 0,72 | 19 | 13 de 14 | 0 |
| `langchain-basic` | 22 | 0,50 | 15 | 7 de 10 | 0 |

Criterios: **1, cumplido** (mismos fragmentos y tokens leídos en las 24, y respuestas idénticas). **2, cumplido** (ninguna diferencia). **3, cumplido tras una corrección:** la primera versión creaba el cliente de Ollama en cada pregunta y añadía unos 530 ms; al reutilizarlo tarda 5 ms frente a 2 de la propia.

- Solo por significado, el troceador de LangChain encuentra 22 y el propio 20: la ventaja de `native` viene de la búsqueda por palabras y el reranker, no de trocear mejor. Dos preguntas de 30 no son concluyentes.
- Importar LangChain lleva entre 1,4 y 2,4 s, frente a entre 0,3 y 0,5 de la herramienta sin él. Son 16 paquetes más.
- Líneas de código: responder, 47 propias y 55 con LangChain; trocear, 39 y 17; almacén en memoria, 33 y 23.
- Los tiempos del LLM no se comparan: el equipo fue más lento en estas ejecuciones y, en la básica, el control pasó de 10 a 22 s.
- El resumen automático daba 16 a la básica: aprobaba «3 *ticks*» por «3 segundos». Se corrigió la regla y se repuntuó todo; las demás no cambian.

## Risks / Trade-offs

- [LangChain cambia rápido] → Fijar la versión mayor (`>=1.9,<2`) y usar solo `langchain-core` y dos integraciones.
- [La versión básica puede parecer peor por culpa del framework] → Explicar que LangChain también permite búsqueda híbrida y reranker; lo que se compara es un punto de partida sencillo.
- [Ejemplos desactualizados en internet] → Comprobar cada pieza en la documentación oficial de la versión instalada.
- [Más dependencias, más superficie de fallo] → Son opcionales; sin ellas todo sigue funcionando.
- [Ollama podría recibir opciones distintas] → Un test compara la petición completa de las dos versiones: modelo, mensajes, temperatura y tamaño de contexto.

## Migration Plan

No hay migración. Para retirarlo basta con desinstalar los paquetes y borrar el módulo.
