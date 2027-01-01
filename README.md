# rag-forge

Un asistente que responde preguntas sobre tu código y tus documentos **citando archivo y líneas**.
Está hecho desde cero y por fases, para entender cada pieza antes de usar un framework.

| Fase | Qué se construye | Estado |
|---|---|---|
| 1 | RAG en Python puro | ✅ |
| 2 | PostgreSQL + pgvector, búsqueda híbrida, 30 preguntas de prueba | ✅ |
| 3 | Motor vectorial en C++ (SIMD, HNSW) con pybind11 | Aplazada |
| 4 | El mismo RAG con LangChain, comparado con el propio | ✅ |
| 5 | Agente con LangGraph, medido frente al propio | ✅ |
| 6 | API en ASP.NET Core y chat en React | ✅ |

## Instalar

Hace falta Python 3.11 o posterior. En PowerShell, desde la raíz del repositorio:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e "core[dev]"
```

## Usar

```powershell
python -m ragforge index C:\ruta\a\tu\proyecto   # la primera vez descarga el modelo (unos 500 MB)
python -m ragforge search "¿cómo se gana una vida?"   # fragmentos encontrados, sin LLM
python -m ragforge ask "¿cómo se gana una vida?"      # respuesta con citas
python -m ragforge eval                               # calidad de la búsqueda
```

`index` y `search` funcionan solos en tu CPU. `ask` necesita además un modelo que redacte:

- **Ollama** (por defecto, gratis y local): instálalo desde <https://ollama.com> y ejecuta
  `ollama pull ministral-3:3b` (3 GB, licencia Apache 2.0). Para usar otro: `$env:RAG_MODEL = "gemma3:4b"`.
- **Anthropic** (de pago; envía a la API la pregunta y los fragmentos encontrados):
  `pip install -e "core[anthropic]"`, `$env:RAG_LLM = "anthropic"` y credenciales con
  `ant auth login` (CLI: <https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart>)
  o `ANTHROPIC_API_KEY`.

`RAG_MODEL` cambia el modelo dentro de cada proveedor.

### Con PostgreSQL

Por defecto el índice se guarda en archivos (`data/`) y solo busca por significado. Con Docker puedes
usar PostgreSQL, que añade la búsqueda por palabras y solo recalcula los archivos que cambian:

```powershell
docker compose up -d --wait
$env:RAG_STORE = "postgres"
python -m ragforge index C:\ruta\a\tu\proyecto
python -m ragforge search "¿qué valor tiene WATER_Y?" --mode hybrid
```

`--mode` admite `vector` (significado), `text` (palabras) y `hybrid` (las dos; es el predeterminado
con PostgreSQL). `--rerank` relee los 24 primeros resultados con otro modelo
(la primera vez descarga unos 600 MB); `--pool 48`, la opción recomendada, acierta más y tarda unos 5 s.

La base solo acepta conexiones desde tu equipo, en el puerto 5433. `RAG_DB_PORT` y `RAG_DB_PASSWORD`
cambian el puerto y la contraseña; la contraseña debe definirse antes del primer arranque.
`docker compose down` la apaga y conserva los datos; con `-v` también los borra.

### El chat

![Una respuesta del chat sobre el código de rag-forge, con la fuente 1 abierta](docs/chat.png)

Necesita Docker, Ollama, el SDK de .NET 10, Node 24 y tu proyecto indexado en PostgreSQL (apartado anterior). La primera vez hay que compilar la parte web:

```powershell
cd web; npm install; npm run build; cd ..
python -m ragforge chat      # arranca la base de datos, los modelos y la API, y abre el navegador
```

Ctrl+C detiene el servicio y la API; la base de datos sigue en marcha. Las conversaciones se guardan en tu PostgreSQL.
Cada pregunta se responde por separado, salvo que marques **Sigue el tema anterior**: entonces se busca también con la
pregunta anterior y el modelo recibe su respuesta. Viene desmarcada porque, al medirla, ayudaba a seguir un tema pero
empeoraba al cambiar de él. En las 6 parejas `test` donde se usaría acierta 4 con ella y 3 sin ella: ayuda, pero son
pocas preguntas.

Solo funciona desde tu equipo y responde una pregunta a la vez. Conviene tener unos 5 GB de RAM libres antes de
abrirlo: el modelo ocupa entre 3 y 4 GB y el servicio, alrededor de 1,5.

```
navegador (React) ─> API en C# :5080 ─> servicio Python :8000 ─> Ollama
                         └─ conversaciones ─> PostgreSQL <─ índice ─┘
```

Para cambiar la parte web: `python -m ragforge chat` en una terminal y `npm run dev`, dentro de `web/`, en otra.

## Cómo funciona

```
index:  loader ─> chunker ─> embedder ─> index (data/)
ask:    pregunta ─> search (vectores + palabras) ─> prompt ─> llm ─> comprobar citas
```

Lee los archivos de `core/ragforge/` en este orden:

1. `loader.py`: qué archivos entran. Lista blanca de extensiones y sin carpetas generadas.
2. `chunker.py`: cómo se parte el texto sin perder los números de línea.
3. `embedder.py`: de texto a vector.
4. `index.py`: guardar y buscar por similitud coseno.
5. `llm.py`: modelos intercambiables.
6. `rag.py`: el prompt y la comprobación de citas.
7. `evaluate.py`: recall@k y MRR.

Y para la fase 2:

8. `lexical.py`: preparar el texto para buscar por palabras.
9. `postgres.py`: esquema, actualización incremental, pgvector y BM25 en SQL.
10. `search.py`: fusión de listas (RRF) y reranker.

## Practicar

Escribe tú las piezas clave en `core/ejercicios/ejercicios.py` y compruébalas:

```powershell
python -m pytest core/ejercicios   # 1 a 4, 9 y 10 son para ti y fallan hasta que los resuelvas; 5 a 8 traen solución
python -m pytest core/tests        # tests rápidos, sin Docker ni modelos
python -m pytest core/tests -m postgres   # con la base de datos en marcha
cd api; dotnet test                       # la API; con la base en marcha, además: dotnet test --explicit only
cd web; npm test                          # el chat
```

Después, experimenta: cambia `MAX_CHARS` en `chunker.py` o quita los prefijos `query:` y `passage:`
de `embedder.py`, vuelve a indexar y mira qué pasa con `eval`.

## Evaluar

`evals/busqueda.json` tiene 40 preguntas sobre el juego Islas Borojó, el primer corpus. Cada una indica en
qué archivo está la respuesta y qué texto debe contener el fragmento. Si indexas otro proyecto,
escribe las tuyas y pásalas con `python -m ragforge eval mis_preguntas.json`.

- **`dev`** (30): para ajustar y comparar. Es lo que usa `eval` por defecto.
- **`test`** (10): solo al cerrar una fase, con `--split test`. Si se miran antes, dejan de servir.

Resultados de la fase 2, con 46 archivos y 415 fragmentos (k = 6). Entonces `dev` tenía 20 preguntas y
`test`, otras 10 que después pasaron a `dev`:

| Modo | recall `dev` | MRR `dev` | recall `test` | MRR `test` |
|---|---|---|---|---|
| `vector` (fase 1) | 0,55 | 0,37 | 0,50 | 0,33 |
| `text` (BM25) | 0,65 | 0,50 | 0,70 | 0,45 |
| `hybrid` (predeterminado con PostgreSQL) | 0,65 | 0,46 | **0,80** | **0,50** |

Todos los modos tardan unas centésimas de segundo por pregunta. `test` se midió una sola vez, al cerrar
la fase 2.

El reranker (`--rerank`) es lo que más mejora. En aquel `dev`, con fragmentos de 1200 caracteres y según
cuántos relee:

| `--pool` | recall@6 | MRR | Segundos añadidos (i5-13420H, sin GPU) |
|---|---|---|---|
| sin reranker | 0,65 | 0,46 | 0 |
| 8 | 0,70 | 0,62 | 2,4 |
| 10 | 0,70 | 0,62 | 3,0 |
| 15 | 0,85 | 0,72 | 4,5 |
| 20 | 0,90 | 0,76 | 6,1 |

Con otros programas usando la CPU puede tardar varias veces más.

En `dev`, 0,05 es una sola pregunta; en `test`, 0,1. La búsqueda híbrida supera a la fase 1 en los dos
conjuntos, pero su ventaja sobre `text` es de una pregunta en `test` y ninguna en `dev`: no es concluyente.

### Evaluar las respuestas

Encontrar el fragmento no garantiza una buena respuesta. `evals/respuestas.json` tiene 24 preguntas `dev`
para decidir cambios y 12 `test` que se miden una sola vez, al final. Las hay con respuesta, sin respuesta en
los documentos y con una premisa falsa.

Si el modelo contesta solo con citas, sin texto, se le pide una vez una frase completa.

```powershell
python -m ragforge answers --rerank --pool 48
```

Corrige con reglas, sin otro LLM, y separa los fallos de búsqueda, de lectura y las invenciones. Guarda cada
respuesta en `data/respuestas/`; si se interrumpe, al repetir la orden continúa donde se quedó.

### Elegir el prompt y el modelo

Mismo prompt, mismos fragmentos y un i5-13420H sin GPU:

| Modelo | Correctas `dev` (24) | Citas `dev` | Invenciones `dev` | Correctas `test` (12) | Citas `test` | Segundos del LLM |
|---|---|---|---|---|---|---|
| `gemma3:4b` (anterior) | 15 | 11 de 11 | 1 | 8 | 6 de 6 | 14 |
| **`ministral-3:3b` (predeterminado)** | **19** | 13 de 14 | **0** | 8 | 6 de 6 | 14 |

`ministral-3:3b` se eligió por su resultado en `dev`, pero en `test` empatan y fallan las mismas preguntas: no
está demostrado que responda mejor a preguntas nuevas. Ninguno corrige las 3 premisas falsas de `test`; los dos
contestan que no lo encuentran, aunque recibieron el dato.

También se probaron cuatro cambios en el prompt con `gemma3:4b`. El mejor subió a 17 de 24, pero empeoró las
citas (10 de 13), así que se mantiene el original. Las 12 preguntas `test` ya se han visto: el próximo cambio
necesita otras.

### Tamaño de los fragmentos

Se compararon fragmentos de 400, 600, 800 y 1200 caracteres, siempre con reranker leyendo unos 16 000
caracteres. Las respuestas son de `gemma3:4b` en un i5-13420H sin GPU:

| Fragmento / texto para el LLM | Búsqueda `dev` (30) | Búsqueda `test` (10) | Respuestas (16) | Citas correctas | Segundos del LLM |
|---|---|---|---|---|---|
| 1200 / 7200 (anterior) | 25 | 9 | 11 | 7 de 9 | 33 |
| 600 / 3600 | 27 | no medido | 9 | 6 de 6 | 19 |
| **400 / 2400 (predeterminado)** | **28** | **10** | 11 | **8 de 8** | **13** |

Con 400 las respuestas correctas no aumentan, pero llegan en menos de la mitad de tiempo. De sus 5 fallos,
4 son de lectura (el texto llegó y el modelo no lo usó bien) y 1 es una invención: lo que falta por mejorar
ya no es la búsqueda, sino el prompt o el modelo.

`RAG_CHUNK_CHARS` cambia el tamaño de los fragmentos (obliga a volver a indexar) y `--budget`, los caracteres
que recibe el LLM como mucho. Las 10 preguntas `test` ya se han visto: el próximo cambio necesita otras.

### El mismo RAG con LangChain

```powershell
pip install -e "core[langchain]"
python -m ragforge ask "¿cómo se gana una vida?" --pipeline langchain --debug
python -m ragforge ask "¿cómo se gana una vida?" --pipeline langchain-basic --folder C:\ruta\a\tu\proyecto
```

`langchain` busca con el código propio y responde con una cadena de LangChain. `langchain-basic` también trocea
y busca con LangChain, solo por significado, como en un tutorial. Con las preguntas `dev` y `ministral-3:3b`:

| Versión | Búsqueda (30) | Respuestas (24) | Citas correctas |
|---|---|---|---|
| `native` (predeterminada) | 28 | 19 | 13 de 14 |
| `langchain` | 28 | 19 | 13 de 14 |
| `langchain-basic` | 22 | 15 | 7 de 10 |

- **El framework no cambia el resultado:** con el mismo prompt y los mismos fragmentos, las 24 respuestas son
  idénticas. Lo que mejora las respuestas es la búsqueda por palabras y el reranker, que LangChain también permite.
- **Ahorra código** al trocear (17 líneas en lugar de 39), pero no al responder (55 en lugar de 47): las citas,
  las respuestas vacías y los errores comprensibles hay que escribirlos igual.
- **Cuesta** 16 paquetes y entre 1 y 2 segundos más de arranque.
- **Compensa** para cambiar de proveedor o de almacén sin reescribir, o para pasar a agentes con LangGraph. Para un
  RAG pequeño como este, no hace falta.

LangChain instala LangSmith, que puede enviar tus preguntas y fragmentos a la nube. Aquí está bloqueado, aunque
`LANGSMITH_TRACING` esté activada en el equipo.

### Un agente con LangGraph

```powershell
pip install -e "core[agent]"
python -m ragforge ask "¿cuántas frutas necesito para ganar una vida?" --pipeline agent --debug
```

Si la primera respuesta es «No lo encuentro», `agent` vuelve a preguntar con los 2 mejores fragmentos y pide el dato
más cercano. Solo lo acepta si trae una cita válida, y lo presenta como «Lo más cercano en los documentos». Los pasos
los decide el código, no el modelo. También se probó `agent-tools`, donde el modelo podía además buscar otra cosa o
leer un archivo del índice. Con las 24 preguntas `dev` y `ministral-3:3b`:

| Versión | Correctas | Citas correctas | Invenciones | Segundos del LLM (media / máximo) |
|---|---|---|---|---|
| **`native` (predeterminada)** | 19 | 13 de 14 | 0 | 14 / 25 |
| `agent` | 21 | 15 de 16 | 0 | 16 / 36 |
| `agent-tools` (retirada) | 21 | 15 de 16 | 0 | 21 / 44 |

- **`agent` mejora dos respuestas**, pero el mínimo fijado antes de medir eran 22. Por eso es opcional y no se ha medido
  con preguntas `test`. Además, se diseñó mirando preguntas `dev`, así que con otras puede ayudar menos.
- **Las herramientas no aportan nada aquí:** las respuestas son las mismas y tarda más. El modelo repite la búsqueda con
  casi las mismas palabras. Se retiró; el código está en el commit `b3f0eb2`.

## Límites

- Comprueba que el fragmento citado existe, no que respalde lo que dice la respuesta.
- Con el índice en archivos, `index` lo recalcula todo cada vez.
- Guarda un solo proyecto a la vez: indexar otra carpeta sustituye a la anterior.
- Enmascara las contraseñas más evidentes (`-storepass`, `password = "..."`), pero no todas: revisa tu
  proyecto antes de usar una API externa.
