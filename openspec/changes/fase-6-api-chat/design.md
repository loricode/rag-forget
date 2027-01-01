## Context

El RAG está en Python y funciona desde la terminal. Una respuesta cuesta unos 5 s de búsqueda con reranker y 14 s del modelo en un i5-13420H sin GPU, y el equipo tiene 16 GB de RAM para todo.

Prueba previa de preguntas de seguimiento: 7 parejas hechas con preguntas `dev`, 5 que continúan el tema y 2 que lo cambian. Se mira si el fragmento con el dato entra en los 2400 caracteres que recibe el modelo:

| Qué se busca | Dato entregado | Coste |
|---|---|---|
| Solo la pregunta nueva | 7 de 7 | 0 s |
| La anterior y la nueva unidas | 5 de 7 | 0 s |
| La nueva, reformulada por el modelo | 5 de 7 | 4-10 s |

Unir las preguntas estorba cuando se cambia de tema. Al reformular, el modelo se inventa el contexto: «¿Y con cuántas empieza cada uno?» pasó a ser una pregunta sobre cuánta fruta come una persona al día. Son pocos casos y solo miden la búsqueda, no la respuesta.

## Goals / Non-Goals

**Goals:**

- Preguntar y seguir la conversación desde el navegador, viendo la respuesta mientras se escribe.
- Conservar lo que distingue al proyecto: cada afirmación se comprueba en su fuente.
- Practicar una API en C# con pruebas, streaming, base de datos y un cliente en React.

**Non-Goals:**

- Un servicio para varias personas o accesible desde otros equipos.
- Reescribir el RAG en C#.

## Decisions

### 1. Tres piezas

```
navegador ──> API ASP.NET Core :5080 ──> servicio Python :8000 ──> Ollama :11434
 (React)        │  conversaciones            │  búsqueda y prompt
                └──────> PostgreSQL :5433 <──┘
                         esquema chat   índice
```

La API en C# es la única que habla con el navegador y la única que escribe en `chat`. El servicio de Python no guarda nada: recibe la pregunta y el turno anterior, y devuelve la respuesta. Así cada parte se prueba por separado.

Alternativas descartadas: llamar a `python -m ragforge ask` desde C#, que cargaría los modelos en cada pregunta; servir el chat directamente desde Python, más sencillo, pero sin practicar ASP.NET Core, que es un objetivo de la fase.

### 2. Respuesta progresiva con eventos del servidor (SSE)

| Evento | Contenido |
|---|---|
| `sources` | fragmentos numerados, en cuanto termina la búsqueda |
| `token` | un trozo de texto |
| `restart` | la respuesta estaba vacía y se repite: hay que borrar lo escrito |
| `done` | texto final, citas válidas, citas inventadas y tiempos |
| `error` | mensaje para el usuario |

Python los emite y C# los reenvía y guarda el resultado al recibir `done`. SSE basta porque los datos solo van del servidor al navegador; WebSocket o SignalR añadirían complejidad sin ventaja. El navegador lee la respuesta con `fetch`, ya que `EventSource` no permite enviar un POST.

Las citas se comprueban al final. Hasta entonces se muestran como texto, sin enlace.

### 3. Detener y limitar

Si el usuario detiene la respuesta o cierra la pestaña, la cancelación pasa de C# a Python y de ahí a Ollama, que deja de generar. El texto a medias se guarda marcado como interrumpido y no se usa como memoria.

Solo se genera una respuesta a la vez: dos irían a la mitad de velocidad y gastarían más RAM. Si llega otra pregunta mientras tanto, se responde «ocupado» (429) en lugar de dejarla esperando sin explicación.

### 4. Memoria

- **Búsqueda:** solo la pregunta nueva, por la prueba anterior.
- **Modelo:** recibe el último turno completo, pregunta y respuesta, recortado a 600 caracteres y sin los números de cita, que se refieren a otros fragmentos. Va después de los fragmentos y antes de la pregunta, marcado como contexto y no como fuente.
- Solo el último turno: el modelo es pequeño y cada carácter añade tiempo de lectura.

La memoria se activa si, en las conversaciones `dev`, acierta al menos 2 preguntas más que sin ella, sin inventar nada y sin empeorar las que cambian de tema. Después se mide una vez con las `test`. Si no cumple, el chat se entrega sin memoria, cada pregunta se trata por separado y la interfaz lo dice.

### 5. Datos

```
chat.conversations  id, title, created_at, updated_at
chat.messages       id, conversation_id, role, text, status, sources (jsonb), invalid, seconds, created_at
```

Los fragmentos se guardan con cada respuesta: si después se reindexa el proyecto, la fuente sigue mostrando lo que leyó el modelo. Al borrar una conversación se borran sus mensajes.

Entity Framework Core crea las tablas con migraciones en su propio esquema, sin tocar las del índice.

### 6. Seguridad

Los dos servicios escuchan solo en `127.0.0.1`. Eso no basta, porque una web abierta en el navegador puede enviar peticiones a `localhost`:

- Se rechazan los `Host` y los `Origin` desconocidos.
- Las peticiones que cambian algo exigen JSON, y no se habilita CORS.
- Las respuestas se muestran como texto o Markdown limitado, sin HTML: un archivo indexado podría contener código malicioso.
- Los errores internos van al registro del servidor; al navegador llega un mensaje sin rutas ni contraseñas.

### 7. Web

React con TypeScript y Vite, sin biblioteca de componentes ni gestor de estado: son dos pantallas. Al compilar, los archivos los sirve la propia API, así que en uso normal hay una sola dirección. En desarrollo, Vite redirige `/api` a la API.

### 8. Pruebas

Las rápidas no necesitan modelos, Docker ni red: Python con un LLM simulado, C# con un servicio de Python simulado y un almacén en memoria, y React con respuestas grabadas. Las de las tablas usan PostgreSQL y van aparte, como las actuales. Al final, una prueba completa con los modelos reales.

## Risks / Trade-offs

- [Tres lenguajes y tres procesos] → Una sola orden los arranca, comprueba sus requisitos y los detiene juntos.
- [RAM: embeddings, reranker y Ollama cargados a la vez] → Se mide con el chat abierto antes de dar la fase por buena. Si no cabe con holgura, el reranker se carga solo al usarlo.
- [El historial puede llevar al modelo a mezclar temas] → Casos con cambio de tema en la evaluación y memoria desactivable.
- [«¿Por qué?» o «explícalo mejor» no contienen palabras que buscar] → Limitación conocida: la búsqueda falla y se responde que no se encuentra. Se incluyen casos así para saber cuánto pesa.
- [El streaming cambia cómo se llama a Ollama] → La línea de comandos conserva la llamada actual; un test comprueba que ambas dan el mismo texto.
- [Disco con 23 GB libres] → Las dependencias se instalan tras preguntar al autor, mostrando antes cuánto ocupan.

## Migration Plan

Las tablas nuevas se crean al arrancar la API. Para volver atrás basta con borrar el esquema `chat`: el índice y la línea de comandos no dependen de él.
