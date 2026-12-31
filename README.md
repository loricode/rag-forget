# rag-forge

Un asistente que responde preguntas sobre tu código y tus documentos **citando archivo y líneas**.
Está hecho desde cero y por fases, para entender cada pieza antes de usar un framework.

| Fase | Qué se construye | Estado |
|---|---|---|
| 1 | RAG en Python puro | ✅ |
| 2 | PostgreSQL + pgvector, búsqueda híbrida, 20-30 preguntas de prueba | |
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

## Cómo funciona

```
index:  loader ─> chunker ─> embedder ─> index (data/)
ask:    pregunta ─> embedder ─> index.search ─> prompt ─> llm ─> comprobar citas
```

Lee los archivos de `core/ragforge/` en este orden:

1. `loader.py`: qué archivos entran. Lista blanca de extensiones y sin carpetas generadas.
2. `chunker.py`: cómo se parte el texto sin perder los números de línea.
3. `embedder.py`: de texto a vector.
4. `index.py`: guardar y buscar por similitud coseno.
5. `llm.py`: modelos intercambiables.
6. `rag.py`: el prompt y la comprobación de citas.
7. `evaluate.py`: recall@k y MRR.

## Practicar

Escribe tú las piezas clave en `core/ejercicios/ejercicios.py` y compruébalas:

```powershell
python -m pytest core/ejercicios   # falla hasta que los resuelvas
python -m pytest core/tests        # los tests del proyecto
```

Después, experimenta: cambia `MAX_CHARS` en `chunker.py` o quita los prefijos `query:` y `passage:`
de `embedder.py`, vuelve a indexar y mira qué pasa con `eval`.

## Evaluar

`evals/fase1.json` tiene preguntas sobre el juego Islas Borojó, el primer corpus. Cada una indica en
qué archivo está la respuesta y qué texto debe contener el fragmento. Si indexas otro proyecto,
escribe las tuyas y pásalas con `python -m ragforge eval mis_preguntas.json`.

Línea base con 46 archivos (solo búsqueda, sin LLM):

| `MAX_CHARS` | Fragmentos | recall@6 | MRR |
|---|---|---|---|
| 1200 (actual) | 415 | 0,60 | 0,42 |
| 600, solape 2 | 912 | 0,70 | 0,45 |

Con 10 preguntas, 0,1 es una sola pregunta: no basta para elegir. Por eso la fase 2 empieza por
ampliar las pruebas. Es el número que hay que superar.

## Límites de esta fase

- Solo busca por significado: los nombres exactos (`WATER_Y`) pueden escaparse. Se arregla con la
  búsqueda híbrida de la fase 2.
- Comprueba que el fragmento citado existe, no que respalde lo que dice la respuesta.
- `index` lo recalcula todo cada vez.
- Enmascara las contraseñas más evidentes (`-storepass`, `password = "..."`), pero no todas: revisa tu
  proyecto antes de usar una API externa.
