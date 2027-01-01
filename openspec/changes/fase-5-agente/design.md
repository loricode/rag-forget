## Context

Punto de partida en `dev` con `ministral-3:3b`: 19 de 24 correctas, 13 de 14 citas correctas, 0 invenciones y 14 s de LLM por pregunta. Fallan las frutas, los MP3, Java, las monedas de oro (el dato se entregó y no se usó) y la versión de Android (la búsqueda no lo encontró).

Pruebas previas, hechas con preguntas `dev`:

| Idea | Resultado | Coste |
|---|---|---|
| Revisar los mismos fragmentos con otro prompt | Saca el dato en 1 de 4 fallos | 20-38 s |
| Segundo intento con los 2 primeros fragmentos | Saca el dato en 4 de 4 fallos; 4 de 4 controles sin inventar | 4-11 s |
| El modelo reformula la búsqueda | Empeora las 2 probadas: del puesto 22 al 36, y del 4 a no aparecer | 2 s |
| El modelo decide qué herramienta usar | Acierta en 2 de 3 preguntas del proyecto; en la otra no busca e inventa | 2-51 s |

Son pocas preguntas y sirvieron para diseñar, así que no demuestran nada por sí solas: para eso están las preguntas nuevas. Además, las 4 respuestas del segundo intento dan el dato pero conservan un «No lo encuentro», que al usuario le resulta confuso.

## Goals / Non-Goals

**Goals:**

- Corregir los «No lo encuentro» cuando el dato está, sin inventar cuando no está.
- Aprender LangGraph: estado, nodos, decisiones y límites.

**Non-Goals:**

- Un agente autónomo de propósito general.
- Arreglar los fallos de búsqueda, que necesitan otra solución.

## Decisions

### 1. Un grafo con decisiones en el código

```
buscar -> responder -> ¿niega tener el dato? -- no --> comprobar citas -> fin
                               |
                               sí
                               v
                       segundo intento -> ¿aporta un dato con cita válida? -- sí --> comprobar citas -> fin
                                                       |
                                                       no --> «No lo encuentro» -> fin
```

La primera búsqueda se hace siempre. Quién sigue lo decide una función normal de Python, que se puede probar sin modelo. El modelo solo redacta.

### 2. Segundo intento

Recibe los 2 primeros fragmentos, con su número original para que las citas valgan, y una instrucción que le pide corregir lo que la pregunta dé por hecho. Se probarán dos redacciones como máximo para que dé el dato sin empezar negándolo.

Resultado de las dos redacciones en las 11 preguntas `dev` que la primera respuesta niega (4 fallos de lectura, 5 ausentes y 2 premisas falsas):

| Redacción | Datos recuperados | Invenciones | Tiempo |
|---|---|---|---|
| 1. Repetir la pregunta y pedir que corrija lo que dé por hecho | 0 de 4 | 0 | 4-18 s |
| 2. Pedir solo el dato más relacionado con la pregunta | 2 de 4 (frutas y Java) | 0 | 2-6 s |

Se usa la segunda. Como no responde exactamente a lo preguntado, el agente la presenta con «Lo más cercano en los documentos:», sin hacerla pasar por una respuesta directa.

Su respuesta solo sustituye a la primera si aporta algo: debe citar un fragmento entregado y no limitarse a decir que no lo encuentra. En caso de duda se mantiene la primera, porque inventar es peor que no responder.

### 3. Variante con herramientas

`agent-tools` añade un paso cuando el segundo intento tampoco encuentra nada: el modelo puede pedir **una** acción, `buscar` o `leer_archivo`, y se vuelve a responder con el resultado. Por las pruebas, no se espera que ayude mucho. Se mide porque las herramientas son la pieza central de un agente y conviene saberlo con datos.

`leer_archivo` lee del índice, no del disco. Así no puede salir del proyecto ni ver las contraseñas que se enmascaran al indexar. Ninguna herramienta escribe. Si un fragmento contiene instrucciones maliciosas, lo peor que puede provocar es una búsqueda o una lectura inútil.

### 4. Límites

Como máximo 2 respuestas del modelo en `agent` y 4 llamadas en `agent-tools`, más el reintento por respuesta vacía que ya existe. Con 60 segundos gastados no se empieza otro paso y se da la mejor respuesta disponible. El límite de pasos propio de LangGraph queda como red de seguridad.

### 5. LangGraph sobre las piezas de la fase 4

Se reutilizan la búsqueda propia, el cliente de Ollama, la comprobación de citas, el bloqueo de LangSmith y `--debug`. No se usa el agente prefabricado de LangChain, porque deja al modelo decidir si busca. El estado no se guarda en disco.

### 6. Evaluación

Un acierto es **claro** si no dice que no lo encuentra. Hoy las reglas aprueban «No lo encuentro […] usa raylib» en las premisas falsas; se seguirá contando igual para poder comparar, y se añade el número de claros.

Las 12 preguntas `test` nuevas serán 4 con respuesta, 4 ausentes y 4 con premisa falsa. Las ausentes pesan más que antes porque el riesgo del segundo intento es inventar.

### 7. Criterios

`agent` pasa a `test` si en `dev` cumple, frente a `native`:

1. Al menos 3 correctas más (22 de 24), y no baja el número de aciertos claros.
2. Ninguna invención y las 5 preguntas ausentes bien.
3. En las preguntas que aciertan las dos versiones, las citas no empeoran.
4. Como mucho 20 s de media y 60 s en la peor pregunta.

`agent-tools` se conserva si además acierta más que `agent`, sin invenciones.

La versión predeterminada cambia solo si en `test` la elegida acierta más que `native` y no inventa más. En el cambio de modelo la ventaja de `dev` no se repitió en `test`, y por eso ahora se exige en los dos conjuntos. Si no se cumple, el agente queda como opción y se documenta.

Cambiar la versión predeterminada obligaría a instalar LangGraph. Si el agente gana, se propondrá llevar el segundo intento al código propio, que es una función sencilla.

### 8. Resultados en `dev`

| | `native` | `agent` | `agent-tools` | Criterio |
|---|---|---|---|---|
| Correctas | 19 | 21 | 21 | 22 |
| Aciertos claros | 12 | 14 | 14 | no bajar |
| Citas correctas | 13 de 14 | 15 de 16 | 15 de 16 | no empeorar |
| Invenciones | 0 | 0 | 0 | 0 |
| Segundos del LLM, media / máximo | 14 / 25 | 16 / 36 | 21 / 44 | 20 / 60 |

- `agent` corrige las frutas y Java, revisadas a mano. Le falta una respuesta para el primer criterio y cumple los demás.
- `agent-tools` da las mismas 24 respuestas. Usó la herramienta en 9 preguntas: al repetir la petición, el modelo eligió siempre `buscar`, con casi las mismas palabras de la pregunta, y nunca `leer_archivo`. No cumple la condición para conservarla y se retira: el código y las pruebas quedan en el commit anterior (`b3f0eb2`).
- Ninguna pasa a `test`: las 12 preguntas nuevas no se gastan y `native` sigue siendo la versión predeterminada.

## Risks / Trade-offs

- [El segundo intento puede inventar] → Exigir una cita válida y más preguntas ausentes en `test`.
- [Una cita válida no garantiza que el fragmento diga eso] → Limitación ya conocida; se revisan a mano todas las respuestas cambiadas.
- [Detectar la negación con reglas puede fallar] → Se reutiliza la detección de la evaluación, que ya distingue variantes, con tests de las respuestas reales guardadas.
- [Diseñado con las preguntas `dev`] → La decisión final depende de las preguntas nuevas.
- [Un grafo para dos pasos es mucha herramienta] → Es una fase de aprendizaje; se compara con lo que ocuparía en Python normal.

## Migration Plan

No hay migración. Para retirarlo basta con desinstalar los paquetes y borrar el módulo.
