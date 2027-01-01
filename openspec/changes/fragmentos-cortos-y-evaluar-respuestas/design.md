## Context

Los fragmentos miden hasta 1200 caracteres y se entregan 6. Lo que se sabe hasta ahora:

| Prueba | Resultado |
|---|---|
| 6 fragmentos (unos 3800 tokens) | 98-136 s por respuesta |
| 3 fragmentos (unos 2200 tokens), una pregunta | 27 s, falla |
| 1 fragmento (unos 550 tokens), misma pregunta | 7 s, acierta |
| Fragmentos de 600 en la fase 1, solo vectores | una pregunta más de 10: no concluyente |

Son pruebas sueltas: sirven para plantear la hipótesis, no para confirmarla.

Línea base medida después con las 16 preguntas: 11 correctas, 1 fallo de búsqueda, 2 de lectura, 2 invenciones y 33 segundos por respuesta. Los 98-136 iniciales no se reprodujeron; la pregunta de control tardó lo mismo al empezar y al terminar.

## Goals / Non-Goals

**Goals:**

- Saber cuántas respuestas son correctas, no solo cuántos fragmentos se encuentran.
- Reducir el tiempo de respuesta sin acertar menos.

**Non-Goals:**

- Elegir el mejor LLM o ajustar el prompt. Se mantienen `gemma3:4b` y el prompt actual para que la única diferencia sea el troceado.

## Decisions

### 1. Medir las respuestas antes de cambiar el troceado

La línea base se obtiene con la configuración actual. Si se cambiara antes el troceado, no se sabría si hubo mejora.

### 2. Corrección con reglas, sin otro LLM como juez

Cada pregunta indica qué debe aparecer en la respuesta (alternativas aceptadas, por ejemplo `5` o `cinco`), qué no debe aparecer y qué texto debe contener algún fragmento citado. Es gratis, repetible y se puede probar con tests. Un LLM juez aceptaría mejor las paráfrasis, pero en este equipo duplicaría el tiempo y también se equivoca. A cambio, las preguntas deben tener una respuesta corta y comprobable.

Son 16 preguntas: 10 con respuesta, 4 cuya respuesta no está en los documentos y 2 con una premisa falsa, como «¿Unity o Unreal?».

Se cuentan por separado los tres tipos de fallo, porque se arreglan de forma distinta:

- **Búsqueda:** el fragmento correcto no llegó al LLM.
- **Lectura:** llegó y el LLM respondió mal o dijo que no estaba.
- **Invención:** respondió algo que debía reconocer como ausente.

### 3. Comparar a igual cantidad de texto

Seis fragmentos de 400 caracteres llevan un tercio del texto que seis de 1200: con el mismo `k`, la comparación favorecería a los grandes en aciertos y a los pequeños en tiempo. Se fija un presupuesto de caracteres y se añaden fragmentos por orden hasta agotarlo. Se probarán fragmentos de 400, 600, 800 y 1200 con presupuestos de 2400, 3600 y 7200.

La búsqueda se mide con todas las combinaciones, porque es rápida. Las respuestas, solo con la configuración actual y las dos mejores.

### 4. El reranker, a igual coste

Con fragmentos más cortos, el reranker tarda menos en cada uno y puede leer más. Se compara también a igual texto leído: 8 de 1200 equivalen a unos 16 de 600.

### 5. Condiciones para cambiar el valor predeterminado

Se decide con las preguntas `dev`. El nuevo tamaño y presupuesto se adoptan si se cumplen las tres:

1. No baja el número de respuestas correctas.
2. No aumentan las invenciones.
3. El tiempo medio de respuesta baja al menos un 30 %.

Con 16 preguntas, una diferencia de una o dos no demuestra que haya mejora; por eso se exige no empeorar y ganar claramente en tiempo, que sí se mide bien.

**Resultado:** se adopta 400 con un presupuesto de 2400. Frente a la base mantiene 11 respuestas correctas de 16, baja las invenciones de 2 a 1 y el tiempo de 33 a 13 segundos. La opción de 600 con 3600 se descarta: 9 correctas. En las preguntas `test`, la búsqueda pasa de 9 a 10 de 10.

El reranker relee 24 fragmentos por defecto, un texto equivalente a los 8 de antes. Las mediciones de respuestas se hicieron con 48, que es lo recomendado si se aceptan unos 5 segundos.

### 6. Resultados guardados pregunta a pregunta

A uno o dos minutos por respuesta, una evaluación puede durar media hora. Cada respuesta se guarda al terminar, junto con la configuración usada, y al repetir la orden se continúa donde se quedó. El archivo queda en `data/`, fuera del repositorio, porque contiene texto del corpus.

El tiempo se toma de las cifras que da Ollama (lectura y escritura por separado) y la pregunta se lanza sin reutilizar la lectura anterior, que en las pruebas hizo aparecer 0 segundos donde había más de 90.

## Risks / Trade-offs

- [Un fragmento corto puede perder contexto] → Se mantienen la ruta y el título; si los fallos de lectura vienen de ahí, se valorará añadir los fragmentos vecinos.
- [Las reglas pueden suspender una respuesta correcta escrita de otra forma] → Guardar el texto completo y revisar a mano cada fallo antes de dar el resultado por bueno.
- [Otra carga en el equipo falsea los tiempos] → Ya ocurrió con el reranker. Medir sin otros procesos pesados y repetir una pregunta al principio y al final para detectar diferencias.
- [Ajustar tanto que solo funcione con este corpus] → Preguntas de comprobación nuevas, medidas una sola vez.

## Migration Plan

El tamaño forma parte del identificador de cada archivo indexado, así que al cambiarlo la siguiente indexación lo recalcula todo en alrededor de un minuto. Para volver atrás basta con restaurar el valor anterior y reindexar.
