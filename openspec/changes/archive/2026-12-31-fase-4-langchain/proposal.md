## Why

Ya hay un RAG propio, medido y entendido pieza a pieza. Rehacerlo con LangChain permite ver qué trabajo ahorra el framework, qué decisiones oculta y cuánto cuesta, con datos y no con opiniones. También prepara la fase 5: LangGraph usa las mismas piezas de LangChain.

No se espera que responda mejor. El modelo y los fragmentos son los mismos, y el punto débil actual (corregir premisas falsas) no depende del framework.

## What Changes

- Añadir una versión con LangChain del paso de responder, que reutiliza la búsqueda propia. Debe comportarse igual que la actual.
- Añadir una versión básica hecha solo con piezas de LangChain (su troceador y su almacén en memoria), como la de un tutorial, para ver la diferencia con lo construido en las fases 1 y 2.
- Permitir elegir la versión con `--pipeline` en `ask`, `eval` y `answers`. La propia sigue siendo la predeterminada.
- Medir las tres con las mismas preguntas y publicar la comparación: aciertos, tiempo, líneas de código y dependencias.
- Impedir que LangChain envíe datos a LangSmith, su servicio en la nube, aunque el equipo tenga activada esa opción.

Fuera de alcance: agentes, herramientas y memoria de conversación (fase 5); streaming y API (fase 6); cambiar el prompt o el modelo; usar `langchain-postgres`, que duplicaría el almacén propio y añade SQLAlchemy y otro controlador; Anthropic a través de LangChain.

## Capabilities

### New Capabilities

- `langchain-pipeline`: el mismo RAG construido con LangChain, comparable con el propio y sin enviar datos fuera.

### Modified Capabilities

Ninguna.

## Impact

- Código: un módulo nuevo en `core/ragforge/` y opciones en la línea de comandos. El RAG propio no cambia.
- Dependencias: opcionales, con `pip install -e "core[langchain]"`. Son 16 paquetes, con `langchain-core` 1.9, `langchain-ollama` 1.2 y `langchain-text-splitters` 1.2, todos con licencia MIT. El paquete `langchain` no hace falta hasta la fase 5.
- Datos: no hay que reindexar. Las evaluaciones guardadas del RAG propio se siguen reutilizando.
- Tiempo: unos 6 minutos de LLM por cada versión evaluada.
