## Context

Resultados con las 16 preguntas actuales y `gemma3:4b`:

| Fragmento / presupuesto | Correctas | Citas correctas | Invenciones | Tiempo medio |
|---|---|---|---|---|
| 1200 / 7200 | 11 | 7 de 9 | 2 | 33 s |
| 600 / 3600 | 9 | 6 de 6 | 1 | 19 s |
| 400 / 2400 (actual) | 11 | 8 de 8 | 1 | 13 s |

En la configuración actual ningún fallo es de búsqueda, así que mejorarla más no cambiaría estos resultados.

Las instrucciones actuales pueden favorecer dos de los fallos: insisten en poner citas sin decir que la respuesta debe ser una frase, y piden decir «qué falta» después de «No lo encuentro». Es una hipótesis; las variantes la ponen a prueba.

## Resultados en `dev` (24 preguntas)

| Prompt | Correctas | Citas correctas | Invenciones | Vacías | Tiempo medio |
|---|---|---|---|---|---|
| Actual, sin reintento | 14 | 10 de 10 | 1 | 1 | 14 s |
| Actual, con reintento (base) | 15 | 11 de 11 | 1 | 0 | 14 s |
| 1. Frase primero | 17 | 10 de 13 | 1 | 0 | 14 s |
| 1 + 2. Premisas falsas | 15 | 10 de 12 | 2 | 0 | 14 s |
| 1 + 3. Responder o negar | 15 | 9 de 12 | 2 | 0 | 14 s |
| 1 + 4. El más relevante al final | 15 | 9 de 11 | 1 | 0 | 14 s |

El reintento se adopta: arregla la única respuesta vacía y casi no cuesta, porque Ollama reutiliza la lectura (los dos intentos suman 14 segundos, la media de una respuesta normal). Las dos primeras filas salen de una sola ejecución, ya que se guarda también el primer intento.

La variante 1 se conserva: acierta 2 más (Unity o Unreal, y Java) sin más invenciones y ya no necesita reintentos. Pero empeora las citas: al revisar las 3 señaladas, el fragmento citado no contiene el dato. Si no se recuperan, el prompt final no cumplirá el criterio 3.

La variante 2 se descarta: acierta 2 menos, añade una invención («Los jugadores 1 y 2 tienen 10 y 7 puntos» a la pregunta sobre reseñas) y no arregla ninguna premisa falsa.

La variante 3 se descarta: elimina las respuestas contradictorias, pero acierta 2 menos y añade una invención. Al prohibir la contradicción, el modelo se queda con «No lo encuentro», no con el dato.

La variante 4 se descarta: recupera dos citas y estropea otra, pero vuelve a fallar Java y Unity o Unreal.

**Decisión sobre el prompt:** se mantiene el actual con el reintento. La mejor variante (la 1) no cumple dos criterios: 17 correctas en lugar de 18, y citas de 11 de 11 a 10 de 13. Como quedan menos de 18, se pasa a comparar otro modelo (decisión 6).

«Espera a que caiga», a la pregunta del tiburón, es un consejo correcto que la regla suspende porque no aclara que no se le puede vencer. Aceptarlo sumaría 1 a las variantes 2 y 4, que se quedarían en 16: no cambia ninguna decisión.

### Otro modelo: `ministral-3:3b`

3,0 GB, licencia Apache 2.0. Mismas preguntas, fragmentos y prompt que la base:

| Modelo | Correctas | Citas correctas | Invenciones | Contradictorias | Tiempo medio |
|---|---|---|---|---|---|
| `gemma3:4b` | 15 | 11 de 11 | 1 | 1 | 14 s |
| `ministral-3:3b` | 19 | 13 de 14 | 0 | 2 | 14 s |

Cumple tres criterios, pero no el de las citas tal como está escrito: la proporción baja del 100 % al 93 %. El fallo es una respuesta sin cita (raylib, en «¿Unity o Unreal?»), no una cita equivocada, y `gemma3:4b` falla esa pregunta. En las 11 que aciertan los dos con cita, ambos citan bien las 11. El autor lo adopta como excepción a ese criterio.

Dos de sus aciertos (Unity o Unreal, y el tiburón) dicen «No lo encuentro» antes de dar el dato. Sin contarlos serían 17 frente a 15.

El resumen automático daba 20: aprobaba la pregunta de Java por mencionar «Java/C++» sin corregir la premisa. Se corrigió la regla y se volvieron a puntuar todas las evaluaciones; las de `gemma3:4b` no cambian.

### Comprobación con `test` (12 preguntas, una sola medición)

| Modelo | Correctas | Citas correctas | Invenciones | Tiempo medio |
|---|---|---|---|---|
| `gemma3:4b` | 8 | 6 de 6 | 0 | 13 s |
| `ministral-3:3b` | 8 | 6 de 6 | 0 | 14 s |

Empatan y fallan las mismas cuatro: la medusa (la búsqueda no encontró el fragmento) y las 3 premisas falsas, a las que contestan «No lo encuentro» con el dato delante. La ventaja de `dev` no se confirma. Se mantiene `ministral-3:3b` porque no es peor en `test`, es mejor en `dev` y tarda lo mismo. Las premisas falsas siguen sin resolverse.

### Detalle de la base

Fallos de la base: 1 de búsqueda, 7 de lectura (las 5 premisas falsas, entre ellos) y 1 invención. Al revisar las respuestas se corrigió una regla que daba por buena «Menos de 8 m/s», que no es la velocidad del jugador. Por tanto, adoptar un prompt exige al menos 18 correctas.

## Goals / Non-Goals

**Goals:**

- Más respuestas correctas sin más invenciones y sin perder lo ganado en tiempo.
- Saber qué cambio produce cada mejora.

**Non-Goals:**

- Cambiar el troceado, la búsqueda o el presupuesto: se quedan fijos en 400, híbrida con reranker de 48 y 2400.
- Ajustar el prompt para Claude. Las variantes se miden solo con el modelo local.

## Decisions

### 1. Ampliar las preguntas antes de tocar el prompt

| Grupo | Con respuesta | Ausentes | Premisa falsa | Total |
|---|---|---|---|---|
| `dev` | 14 | 5 | 5 | 24 |
| `test` | 7 | 2 | 3 | 12 |

Las premisas falsas suben de 2 a 5 en `dev` porque fallan y con 2 no se puede concluir nada. Las preguntas `test` no se usan para elegir. Al final se miden una vez, con la configuración inicial y con la elegida, para poder compararlas.

### 2. Identificar el prompt completo

La clave de los resultados se calculará sobre el prompt ya construido con una pregunta y unos fragmentos fijos de ejemplo, más el texto del reintento. Así, cualquier cambio de instrucciones, orden o formato crea un archivo nuevo sin tener que acordarse de subir una versión.

### 3. Un solo reintento, y solo si la respuesta está vacía

Una respuesta está vacía si al quitar las citas no quedan letras ni números. «5 [3]» no está vacía; «[5][1].» sí.

Con temperatura 0, repetir la misma petición daría previsiblemente el mismo resultado. El reintento añade al final una línea que pide contestar con una frase completa. Como el principio no cambia, Ollama puede reutilizar la lectura y costar poco; se comprobará midiéndolo. Si vuelve a estar vacía, se muestra un aviso con las fuentes citadas.

No se reintentan las respuestas contradictorias ni los «No lo encuentro»: insistir ahí puede empujar al modelo a inventar.

En la evaluación, el modelo se descarga de la memoria tras cada petición para no reutilizar lecturas entre preguntas. Deberá descargarse entre preguntas, pero no entre una respuesta y su reintento, para medir el coste real. El tiempo y los tokens de ambos intentos se suman.

### 4. Variantes del prompt, un cambio cada vez

Se parte de la base con reintento y se prueban en este orden:

1. **Frase primero:** contestar con una frase completa y poner la cita al final, con un ejemplo inventado que no sea del corpus.
2. **Premisas falsas:** si la pregunta supone algo que los fragmentos desmienten, decirlo y dar el dato correcto.
3. **Responder o negar, nunca ambas:** usar «No lo encuentro» solo si ningún fragmento responde, y no añadir nada más.
4. **Orden de los fragmentos:** el más relevante al final, junto a la pregunta.

Cada variante se compara con la mejor hasta ese momento. Se conserva si acierta más y no aumentan las invenciones; si no, se descarta antes de probar la siguiente. El ejemplo no usa datos del juego para no dar pistas de las respuestas.

### 5. Criterios para adoptar el resultado

El reintento se conserva si reduce las respuestas vacías, porque no modifica ninguna otra. El prompt final sustituye al actual si, en `dev` y frente a la base con reintento, se cumplen los cuatro:

1. Al menos 3 respuestas correctas más de 24.
2. No aumentan las invenciones.
3. No baja la proporción de citas correctas.
4. El tiempo medio no supera los 20 segundos.

Una o dos respuestas de diferencia pueden ser azar. Si no se cumplen, se mantiene el prompt actual y se anota el resultado igualmente.

### 6. Otro modelo, solo si el prompt no basta

Se pasa a este punto si con el mejor prompt quedan menos de 18 correctas de 24. Se elegirá un candidato del catálogo de Ollama con estas condiciones: licencia que permita usarlo en un proyecto público, español, unos 3 GB como mucho y que quepa en la RAM. Antes de descargarlo se consulta al autor, porque el disco está al 96 %.

Se compara con el mismo prompt y los mismos criterios, tomando como base `gemma3:4b` con su mejor prompt. Si no los cumple, se propone borrarlo.

Comparar con Claude daría una referencia de hasta dónde se puede llegar, pero cuesta dinero y envía fragmentos del corpus privado fuera del equipo. No se hará sin que el autor lo pida.

## Risks / Trade-offs

- [Ajustar el prompt a las preguntas `dev`] → Pocas variantes, decididas de antemano, y comprobación final con `test`.
- [Las reglas de corrección suspenden una respuesta válida] → Revisar a mano todos los fallos. Si se corrige una regla, se vuelven a puntuar las respuestas guardadas de todas las variantes.
- [Un prompt más largo tarda más] → El límite de 20 segundos incluye ese coste.
- [Insistir en que responda puede aumentar las invenciones] → Es motivo de descarte aunque suban los aciertos.
- [Un modelo de este tamaño puede no dar más de sí] → Cuatro variantes como máximo; después se decide si se prueba otro modelo.

## Migration Plan

No hay datos que migrar. Las evaluaciones anteriores quedan en `data/` como referencia. Para volver atrás basta con restaurar el prompt.
