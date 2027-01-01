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

El reintento se adopta: arregla la única respuesta vacía y casi no cuesta, porque Ollama reutiliza la lectura (los dos intentos suman 14 segundos, la media de una respuesta normal). Las dos primeras filas salen de una sola ejecución, ya que se guarda también el primer intento.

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
