## 1. Medir la memoria

- [x] 1.1 Escribir `evals/conversaciones.json` con 12 parejas `dev` y 8 `test` (continúan el tema, lo cambian, sin respuesta y sin palabras que buscar), comprobadas contra el corpus
- [x] 1.2 El autor revisa y aprueba las 8 parejas `test`
- [x] 1.3 Ejercicio 10 del autor en `core/ejercicios/`: elegir y recortar el turno que recuerda el modelo (enunciado y tests preparados)
- [x] 1.4 Añadir el turno anterior al prompt, con un test que comprueba que sin historial el texto no cambia
- [x] 1.5 Evaluar `dev` con y sin memoria, revisar a mano las diferencias y aplicar los criterios del diseño; si cumple, medir `test` una vez

## 2. Servicio de Python

- [x] 2.1 Generar la respuesta por trozos con Ollama (con Anthropic, de una vez); un test comprueba que el texto final coincide con el de la llamada actual
- [x] 2.2 Crear el servicio con los eventos `sources`, `token`, `restart`, `done` y `error`, y el estado de sus dependencias, con tests sin modelos
- [x] 2.3 Cancelar la generación al cortarse la conexión y rechazar una segunda pregunta simultánea, con tests

## 3. API en ASP.NET Core

- [x] 3.1 Crear la solución `api/` con sus tests; `dotnet test` pasa sin Docker
- [x] 3.2 Guardar conversaciones y mensajes en el esquema `chat`, con migración y tests contra PostgreSQL que comprueban que el índice no cambia
- [x] 3.3 Crear, listar, abrir y borrar conversaciones, con validación y tests de error
- [x] 3.4 Reenviar la respuesta progresiva y guardarla, con tests de interrupción, fallo a mitad, respuesta vacía y ocupado
- [x] 3.5 Limitar el acceso al propio equipo, con tests de `Host` y `Origin` ajenos y de errores sin detalles internos

## 4. Chat en React

- [x] 4.1 Crear `web/` y el lector de eventos, con tests de eventos partidos entre dos trozos de red
- [x] 4.2 Conversación con respuesta progresiva, detener, repetir y la casilla «Sigue el tema anterior», con tests
- [x] 4.3 Citas que abren su fragmento, avisos y contenido sin HTML, con tests
- [x] 4.4 Lista de conversaciones, crear, abrir y borrar
- [x] 4.5 Revisar en el navegador el uso con teclado, a 360 píxeles de ancho y en modo claro y oscuro

## 5. Juntar y cerrar

- [x] 5.1 Una orden que comprueba los requisitos, arranca los servicios y los detiene juntos
- [x] 5.2 Prueba completa con los modelos reales: pregunta, seguimiento, detener, reiniciar y recuperar la conversación; anotar la RAM usada y los segundos hasta la primera palabra
- [x] 5.3 Con las parejas `test` aprobadas, medir la casilla una vez y quitarla si no ayuda; comprobar que `ask` y las respuestas `dev` de `native` no han cambiado
- [x] 5.4 Documentar el chat en el README, con una captura sin datos privados
- [x] 5.5 Pasar todos los tests de Python, C# y React, y `openspec validate --all --strict`
