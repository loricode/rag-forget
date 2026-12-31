# rag-forge

Un asistente que responde preguntas sobre tu código y tus documentos **citando archivo y líneas**.
Está hecho desde cero y por fases, para entender cada pieza antes de usar un framework.

| Fase | Qué se construye | Estado |
|---|---|---|
| 1 | RAG en Python puro | ✅ |
| 2 | PostgreSQL + pgvector, búsqueda híbrida, 30 preguntas de prueba | ✅ |
| 3 | Motor vectorial en C++ (SIMD, HNSW) con pybind11 | |
| 4 | El mismo RAG con LangChain | |
| 5 | Agente con LangGraph | |
| 6 | API en ASP.NET Core y chat en React | |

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
  `ollama pull gemma3:4b`.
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
con PostgreSQL). `--rerank` relee los 8 primeros resultados con otro modelo
(la primera vez descarga unos 600 MB); `--pool 20` hace que relea más.

La base solo acepta conexiones desde tu equipo, en el puerto 5433. `RAG_DB_PORT` y `RAG_DB_PASSWORD`
cambian el puerto y la contraseña; la contraseña debe definirse antes del primer arranque.
`docker compose down` la apaga y conserva los datos; con `-v` también los borra.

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
python -m pytest core/ejercicios   # falla hasta que los resuelvas
python -m pytest core/tests        # tests rápidos, sin Docker ni modelos
python -m pytest core/tests -m postgres   # con la base de datos en marcha
```

Después, experimenta: cambia `MAX_CHARS` en `chunker.py` o quita los prefijos `query:` y `passage:`
de `embedder.py`, vuelve a indexar y mira qué pasa con `eval`.

## Evaluar

`evals/fase2.json` tiene 30 preguntas sobre el juego Islas Borojó, el primer corpus. Cada una indica en
qué archivo está la respuesta y qué texto debe contener el fragmento. Si indexas otro proyecto,
escribe las tuyas y pásalas con `python -m ragforge eval mis_preguntas.json`.

- **`dev`** (20): para ajustar y comparar. Es lo que usa `eval` por defecto.
- **`test`** (10): solo al cerrar una fase, con `--split test`. Si se miran antes, dejan de servir.

Resultados con 46 archivos y 415 fragmentos (k = 6):

| Modo | recall `dev` | MRR `dev` | recall `test` | MRR `test` |
|---|---|---|---|---|
| `vector` (fase 1) | 0,55 | 0,37 | 0,50 | 0,33 |
| `text` (BM25) | 0,65 | 0,50 | 0,70 | 0,45 |
| `hybrid` (predeterminado con PostgreSQL) | 0,65 | 0,46 | **0,80** | **0,50** |

Todos los modos tardan unas centésimas de segundo por pregunta. `test` se midió una sola vez, al cerrar
la fase 2, y ya se ha visto: para la fase siguiente hacen falta preguntas nuevas.

El reranker (`--rerank`) es lo que más mejora. En `dev`, según cuántos resultados relee:

| `--pool` | recall@6 | MRR | Segundos añadidos (i5-13420H, sin GPU) |
|---|---|---|---|
| sin reranker | 0,65 | 0,46 | 0 |
| 8 (predeterminado) | 0,70 | 0,62 | 2,4 |
| 10 | 0,70 | 0,62 | 3,0 |
| 15 | 0,85 | 0,72 | 4,5 |
| 20 | 0,90 | 0,76 | 6,1 |

Con otros programas usando la CPU puede tardar varias veces más. No se midió en `test`.

En `dev`, 0,05 es una sola pregunta; en `test`, 0,1. La búsqueda híbrida supera a la fase 1 en los dos
conjuntos, pero su ventaja sobre `text` es de una pregunta en `test` y ninguna en `dev`: no es concluyente.

## Límites

- Comprueba que el fragmento citado existe, no que respalde lo que dice la respuesta.
- Con el índice en archivos, `index` lo recalcula todo cada vez.
- Guarda un solo proyecto a la vez: indexar otra carpeta sustituye a la anterior.
- Enmascara las contraseñas más evidentes (`-storepass`, `password = "..."`), pero no todas: revisa tu
  proyecto antes de usar una API externa.
