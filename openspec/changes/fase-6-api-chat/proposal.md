## Why

rag-forge solo se usa desde la terminal: cada pregunta carga los modelos otra vez, la respuesta aparece de golpe tras unos 15 segundos y no se puede preguntar «¿y al tiburón?» después de «¿cómo se derrota al erizo?». Un chat web resuelve las tres cosas y completa el proyecto como portafolio.

## What Changes

- Un servicio en Python que mantiene los modelos cargados y responde por HTTP, solo para uso interno.
- Una API en ASP.NET Core: crea y guarda conversaciones, valida las peticiones y reenvía la respuesta según se escribe.
- Un chat en React: lista de conversaciones, respuesta progresiva, botón para detenerla y fuentes desplegables con archivo, líneas y texto.
- Memoria a petición: al marcar «Sigue el tema anterior», se busca también con la pregunta anterior y el modelo recibe el último turno. Desmarcada por defecto, porque al medirla empeoraba los cambios de tema.
- Un conjunto de conversaciones cortas para medir la memoria antes de activarla.
- Una orden que arranca todo y comprueba que Ollama y la base de datos responden.

La línea de comandos no cambia: sin historial, el prompt es el mismo que ahora.

Fuera de alcance: usuarios y contraseñas, acceso desde otros equipos, publicación en internet, indexar desde el navegador, varios proyectos a la vez y elegir en el chat LangChain o el agente. El motor en C++ sigue aplazado (fase 3).

## Capabilities

### New Capabilities

- `chat-api`: conversaciones guardadas, respuesta progresiva con fuentes, errores comprensibles y acceso limitado al propio equipo.
- `chat-web`: interfaz para preguntar, ver cómo se escribe la respuesta y comprobar sus fuentes.
- `conversation-memory`: qué parte de la conversación se usa al responder y cuál no.

### Modified Capabilities

- `answer-evaluation`: se añade la evaluación de preguntas de seguimiento.

## Impact

- Código nuevo: `core/ragforge/server.py`, `api/` (C#) y `web/` (React y TypeScript). Cambian `llm.py` y `rag.py` para admitir historial y respuesta progresiva.
- Base de datos: dos tablas nuevas en un esquema propio, `chat`, dentro del PostgreSQL actual. El índice no se toca. El chat necesita PostgreSQL; la línea de comandos sigue funcionando también con archivos.
- Dependencias: ninguna nueva en Python; Entity Framework Core con Npgsql; React, Vite y Vitest. El SDK de .NET 10 y Node 24 ya están instalados.
- Privacidad: preguntas, respuestas y fragmentos citados se guardan en la base de datos local. Se pueden borrar desde el chat.
